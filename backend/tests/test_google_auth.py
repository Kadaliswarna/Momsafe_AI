import os

os.environ["DATABASE_URL"] = "sqlite:///./test_google.db"

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import Base, engine
from app.main import app
from app.routers import auth as auth_router


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(engine)


def test_google_auth_unconfigured_and_provisioned(client, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "")
    r = client.get("/api/auth/providers")
    assert r.status_code == 200
    assert r.json() == {"google": {"enabled": False, "client_id": ""}}

    r = client.post("/api/auth/google", json={"access_token": "tok", "role": "patient"})
    assert r.status_code == 503

    monkeypatch.setattr(settings, "google_client_id", "test-client.apps.googleusercontent.com")
    r = client.get("/api/auth/providers")
    assert r.status_code == 200
    assert r.json() == {"google": {"enabled": True, "client_id": "test-client.apps.googleusercontent.com"}}

    async def fake_verify(_data):
        return ("google.mom@example.com", "Ananya Sharma")

    monkeypatch.setattr(auth_router, "_verify_google_profile", fake_verify)

    # Admin auto-creation via Google OAuth must be blocked
    r_adm = client.post("/api/auth/google", json={"access_token": "tok", "role": "admin"})
    assert r_adm.status_code == 403

    # First-time patient Google sign-in creates account and returns token
    r_pat = client.post("/api/auth/google", json={"access_token": "tok", "role": "patient"})
    assert r_pat.status_code == 200, r_pat.text
    data = r_pat.json()
    assert data["user"]["email"] == "google.mom@example.com"
    assert data["user"]["role"] == "patient"
    assert data["access_token"]

    # Subsequent login returns existing user
    r_pat2 = client.post("/api/auth/google", json={"access_token": "tok", "role": "patient"})
    assert r_pat2.status_code == 200
    assert r_pat2.json()["user"]["id"] == data["user"]["id"]
