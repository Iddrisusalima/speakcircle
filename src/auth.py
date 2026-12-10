"""
Sign-in: email + password, or Continue with Google.

How staying signed in works:
    1. You sign in -> the server makes a long random token and saves it in login_sessions.
    2. The browser keeps the token and sends it with every request:
           Authorization: Bearer <token>
    3. The server looks the token up to know who you are (require_user below).
"""

import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from pydantic import BaseModel
from sqlalchemy.orm import Session

from src.config import GOOGLE_CLIENT_ID, SESSION_DAYS
from src.database import LoginSession, User, get_db, utc_now

router = APIRouter(prefix="/api/auth", tags=["auth"])

PASSWORD_ROUNDS = 200_000
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------
# Passwords: we never store the password itself, only a salted hash
# ---------------------------------------------------------------


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)  # different for every user, so equal passwords get different hashes
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PASSWORD_ROUNDS)
    return f"pbkdf2${PASSWORD_ROUNDS}${salt}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, rounds, salt, expected = stored.split("$")
    except ValueError:
        return False  # Google-only accounts have no password
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(rounds))
    return hmac.compare_digest(digest.hex(), expected)  # constant-time comparison


# ---------------------------------------------------------------
# Login sessions (tokens)
# ---------------------------------------------------------------


def create_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(token=token, user_id=user.id, expires_at=utc_now() + timedelta(days=SESSION_DAYS)))
    db.commit()
    return token


def read_token(request: Request) -> str | None:
    header = request.headers.get("Authorization", "")
    return header[7:] if header.startswith("Bearer ") else None


def require_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Dependency for any route that needs a signed-in user. Answers 401 otherwise."""
    token = read_token(request)
    session = db.query(LoginSession).filter(LoginSession.token == token).first() if token else None

    if not session or session.expires_at < utc_now():
        raise HTTPException(status_code=401, detail="Please sign in first.")

    user = db.get(User, session.user_id)
    if not user:
        raise HTTPException(status_code=401, detail="Please sign in first.")
    return user


def user_json(user: User) -> dict:
    return {"id": user.id, "name": user.name, "email": user.email}


def signed_in(db: Session, user: User) -> dict:
    return {"token": create_session(db, user), "user": user_json(user)}


# ---------------------------------------------------------------
# Routes
# ---------------------------------------------------------------


class SignupBody(BaseModel):
    name: str
    email: str
    password: str


class LoginBody(BaseModel):
    email: str
    password: str


class GoogleBody(BaseModel):
    credential: str  # the signed token Google's button gives the page


@router.get("/config")
def auth_config():
    """Tells the page whether to show the Google button."""
    return {"google_client_id": GOOGLE_CLIENT_ID or None}


@router.post("/signup")
def signup(body: SignupBody, db: Session = Depends(get_db)):
    name = body.name.strip()
    email = body.email.strip().lower()

    if not 1 <= len(name) <= 80:
        raise HTTPException(400, "Please enter your name.")
    if not EMAIL_PATTERN.match(email):
        raise HTTPException(400, "Please enter a valid email.")
    if len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters.")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "An account with this email already exists. Try signing in.")

    user = User(name=name, email=email, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    return signed_in(db, user)


@router.post("/login")
def login(body: LoginBody, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.strip().lower()).first()

    # Same message for "no such email" and "wrong password", so nobody can probe which emails exist
    if not user or not check_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password.")
    return signed_in(db, user)


@router.post("/google")
def google_login(body: GoogleBody, db: Session = Depends(get_db)):
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(400, "Google sign-in isn't set up yet.")

    try:
        # Checks Google's signature, that the token was made for OUR app, and that it hasn't expired
        info = google_id_token.verify_oauth2_token(body.credential, google_requests.Request(), GOOGLE_CLIENT_ID)
    except ValueError as error:
        raise HTTPException(401, "Google sign-in didn't work. Please try again.") from error

    if not info.get("email_verified"):
        raise HTTPException(401, "Your Google email isn't verified yet.")

    email = info["email"].lower()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(name=info.get("name") or email.split("@")[0], email=email, password_hash="")
        db.add(user)
        db.commit()
    return signed_in(db, user)


@router.get("/me")
def me(user: User = Depends(require_user)):
    return {"user": user_json(user)}


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    token = read_token(request)
    if token:
        db.query(LoginSession).filter(LoginSession.token == token).delete()
        db.commit()
    return {"ok": True}
