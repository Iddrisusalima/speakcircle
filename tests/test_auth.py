"""Sign-up, sign-in, tokens and password storage."""

from src.database import SessionLocal, User

ACCOUNT = {"name": "Ama", "email": "Ama@Example.com", "password": "practice123"}


def signup(client, **changes):
    return client.post("/api/auth/signup", json={**ACCOUNT, **changes})


def test_signup_returns_a_token_and_lowercases_the_email(client):
    response = signup(client)
    assert response.status_code == 200
    assert response.json()["token"]
    assert response.json()["user"]["email"] == "ama@example.com"


def test_password_is_stored_as_a_salted_hash(client):
    signup(client)
    stored = SessionLocal().query(User).one().password_hash
    assert "practice123" not in stored
    assert stored.startswith("pbkdf2$")


def test_same_email_cannot_sign_up_twice(client):
    signup(client)
    assert signup(client, email="ama@example.com").status_code == 409


def test_short_password_is_refused(client):
    assert signup(client, password="short").status_code == 400


def test_login_with_the_right_password(client):
    signup(client)
    response = client.post("/api/auth/login", json={"email": "AMA@example.com", "password": "practice123"})
    assert response.status_code == 200


def test_wrong_password_and_unknown_email_give_the_same_answer(client):
    signup(client)
    wrong_password = client.post("/api/auth/login", json={"email": "ama@example.com", "password": "nope12345"})
    unknown_email = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "nope12345"})
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_token_works_until_logout(client):
    headers = {"Authorization": f"Bearer {signup(client).json()['token']}"}
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    client.post("/api/auth/logout", headers=headers)
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_protected_routes_need_a_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/rooms/public").status_code == 401


def test_google_sign_in_explains_when_it_is_not_set_up(client):
    response = client.post("/api/auth/google", json={"credential": "anything"})
    assert response.status_code == 400
