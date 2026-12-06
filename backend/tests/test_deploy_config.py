import os

os.environ["DATABASE_URL"] = "sqlite:///./test_deploy.db"

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import Base, engine, normalize_database_url
from app.main import _validate_production_settings, app


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(engine)


def test_normalize_postgres_urls():
    assert normalize_database_url("postgres://u:p@h:5432/db") == "postgresql+psycopg2://u:p@h:5432/db"
    assert normalize_database_url("postgresql://u:p@h:5432/db") == "postgresql+psycopg2://u:p@h:5432/db"
    assert normalize_database_url("sqlite:///./local.db") == "sqlite:///./local.db"


def test_health_and_root_endpoints(client):
    r_root = client.get("/")
    assert r_root.status_code == 200 and r_root.json()["status"] == "ok"

    r_health = client.get("/api/health")
    assert r_health.status_code == 200 and r_health.json() == {"status": "ok", "database": "connected"}


def test_production_guard_blocks_default_secrets(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "jwt_secret", "change-me-in-production")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        _validate_production_settings()

    monkeypatch.setattr(settings, "jwt_secret", "a-very-long-unique-random-secret-key")
    monkeypatch.setattr(settings, "admin_password", "Admin@12345")
    with pytest.raises(RuntimeError, match="ADMIN_PASSWORD"):
        _validate_production_settings()

    monkeypatch.setattr(settings, "admin_password", "StrongUniquePass#2026")
    _validate_production_settings()
