"""
Shared test setup.

Every test runs against a throwaway SQLite file, with no Gemini key (so topics come from the
built-in library and no test ever calls the internet), and starts from empty tables.
"""

import os
import tempfile
from pathlib import Path

# Must happen before the app is imported: src/config.py reads these once, at import time
_TEST_DIR = tempfile.mkdtemp(prefix="speakcircle-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TEST_DIR, 'test.db').as_posix()}"
os.environ["GOOGLE_API_KEY"] = ""
os.environ["GOOGLE_CLIENT_ID"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import app  # noqa: E402
from src.database import Base, engine  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def make_user(client):
    """make_user("Ama") -> auth headers for a new signed-in user."""

    def _make(name: str) -> dict:
        response = client.post(
            "/api/auth/signup",
            json={"name": name, "email": f"{name.lower()}@example.com", "password": "practice123"},
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['token']}"}

    return _make


@pytest.fixture
def make_room(client):
    """make_room(host_headers, **overrides) -> the created room as JSON."""

    def _make(host: dict, **overrides) -> dict:
        body = {"title": "Practice call", "visibility": "public", "max_people": 4, "topic_mode": "ai"}
        body.update(overrides)
        response = client.post("/api/rooms", headers=host, json=body)
        assert response.status_code == 200, response.text
        return response.json()

    return _make
