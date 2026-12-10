"""
The database: which tables exist and how to connect.

Four tables:
    users           who can sign in
    login_sessions  one row per signed-in browser (the token it holds)
    rooms           a practice call: title, format, topic, public/private, size, status
    room_members    who is in which room, their role, and when they last checked in
"""

import re
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from src.config import DATABASE_URL


def utc_now() -> datetime:
    """Current time in UTC, stored without a timezone so SQLite and PostgreSQL agree."""
    return datetime.now(UTC).replace(tzinfo=None)


def make_engine():
    if not DATABASE_URL:
        data_dir = Path(__file__).resolve().parent.parent / "data"  # the project's data/ folder
        data_dir.mkdir(exist_ok=True)
        url = f"sqlite:///{(data_dir / 'speakcircle.db').as_posix()}"
    else:
        # Neon gives "postgresql://..."; SQLAlchemy needs to be told to use the psycopg driver
        url = re.sub(r"^postgres(ql)?://", "postgresql+psycopg://", DATABASE_URL)

    if url.startswith("sqlite"):
        # FastAPI may use the connection from different threads
        return create_engine(url, connect_args={"check_same_thread": False})

    # pool_pre_ping: Neon sleeps idle connections, so test each one before using it
    return create_engine(url, pool_pre_ping=True, pool_recycle=300)


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200), default="")  # empty for Google-only accounts
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class LoginSession(Base):
    __tablename__ = "login_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class Room(Base):
    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(12), unique=True, index=True)  # what people type to join
    title: Mapped[str] = mapped_column(String(80))
    format: Mapped[str] = mapped_column(String(20), default="open")  # see src/formats.py
    topic: Mapped[str] = mapped_column(Text)
    talking_points: Mapped[str] = mapped_column(Text, default="[]")  # JSON list of short questions
    plan: Mapped[str] = mapped_column(Text, default="{}")  # JSON role-card content: {"for", "against", "tips"}
    topic_mode: Mapped[str] = mapped_column(String(10))  # "ai" (we suggest) or "host" (host leads)
    visibility: Mapped[str] = mapped_column(String(10))  # "public" or "private"
    max_people: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="waiting")  # waiting -> live -> ended
    host_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class RoomMember(Base):
    __tablename__ = "room_members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(20), default="")  # "for", "candidate", "speaker:2"... set at start
    joined_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    left_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # None = still in the room


def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    """FastAPI dependency: opens a database session for one request, then closes it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
