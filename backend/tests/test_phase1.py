from datetime import datetime
import os
os.environ["DATABASE_URL"] = "sqlite:///./test.db"
import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import DoctorProfile, PatientProfile, RecordConsent, Appointment
from app.seed import ensure_admin


@pytest.fixture(scope="module")
def c():
    Base.metadata.drop_all(engine)
    with TestClient(app) as client:
        yield client
    Base.metadata.drop_all(engine)


def auth(tok): return {"Authorization": f"Bearer {tok}"}


def test_flow(c):
    # patient register / login / validation
    r = c.post("/api/auth/register/patient", json={"email": "a@x.com", "password": "password1", "full_name": "Asha", "last_menstrual_period": "2026-08-01"})
    assert r.status_code == 201, r.text
    ptok = r.json()["access_token"]
    assert c.post("/api/auth/register/patient", json={"email": "a@x.com", "password": "password1", "full_name": "Asha"}).status_code == 409
    assert c.post("/api/auth/register/patient", json={"email": "b@x.com", "password": "short", "full_name": "B"}).status_code == 422
    assert c.post("/api/auth/login", json={"email": "a@x.com", "password": "wrong"}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "a@x.com", "password": "password1"}).status_code == 200
    assert c.get("/api/patient/profile").status_code == 401

    preg = c.get("/api/patient/pregnancy", headers=auth(ptok)).json()
    assert preg["stage"] == "pregnant" and preg["trimester"] in (1, 2, 3)
    assert c.put("/api/patient/profile", json={"city": "Vizag", "blood_group": "B+"}, headers=auth(ptok)).json()["city"] == "Vizag"
    assert c.get("/api/patient/dashboard", headers=auth(ptok)).status_code == 200

    # doctor register; unapproved doctor hidden + blocked
    r = c.post("/api/auth/register/doctor", json={"email": "d@x.com", "password": "password1", "full_name": "Dr D", "specialization": "OBGYN",
                                                  "qualifications": "MBBS", "license_number": "L1", "city": "Vizag"})
    assert r.status_code == 201
    dtok = r.json()["access_token"]
    assert c.get("/api/doctors", headers=auth(ptok)).json() == []
    assert c.get("/api/doctor/patients", headers=auth(dtok)).status_code == 403

    # RBAC
    assert c.get("/api/admin/dashboard", headers=auth(ptok)).status_code == 403
    assert c.get("/api/patient/profile", headers=auth(dtok)).status_code == 403

    # admin approves
    at = c.post("/api/auth/login", json={"email": "admin@momsafe.demo", "password": "Admin@12345"}).json()["access_token"]
    pend = c.get("/api/admin/doctors?status=pending", headers=auth(at)).json()
    assert len(pend) == 1
    assert c.put(f"/api/admin/doctors/{pend[0]['id']}/verify", json={"approve": True, "note": "ok"}, headers=auth(at)).status_code == 200
    docs = c.get("/api/doctors?city=viz", headers=auth(ptok)).json()
    assert len(docs) == 1
    did = docs[0]["id"]
    assert c.get("/api/doctor/dashboard", headers=auth(dtok)).json()["verification_status"] == "approved"
    assert any("approved" in n["title"] for n in c.get("/api/notifications", headers=auth(dtok)).json())

    # consent gating on patient records
    with SessionLocal() as db:
        pid = db.query(PatientProfile).first().id
        db.add(Appointment(patient_id=pid, doctor_id=did, scheduled_at=datetime(2030, 1, 1, 10, 0))); db.commit()
    assert c.get(f"/api/doctor/patients/{pid}", headers=auth(dtok)).status_code == 403
    assert c.put(f"/api/patient/consents/{did}?granted=true", headers=auth(ptok)).status_code == 200
    assert c.get(f"/api/doctor/patients/{pid}", headers=auth(dtok)).json()["blood_group"] == "B+"
    assert c.put(f"/api/patient/consents/{did}?granted=false", headers=auth(ptok)).status_code == 200
    assert c.get(f"/api/doctor/patients/{pid}", headers=auth(dtok)).status_code == 403
    logs = c.get("/api/admin/audit-logs", headers=auth(at)).json()
    assert any(l["action"] == "view_patient_record" for l in logs)

    # admin content + deactivate
    assert c.post("/api/admin/content", json={"title": "Hydration", "body": "Drink water"}, headers=auth(at)).status_code == 201
    assert len(c.get("/api/patient/content", headers=auth(ptok)).json()) == 1
    uid = c.get("/api/auth/me", headers=auth(ptok)).json()["id"]
    assert c.put(f"/api/admin/users/{uid}/active", json={"is_active": False}, headers=auth(at)).status_code == 200
    assert c.get("/api/auth/me", headers=auth(ptok)).status_code == 401
    assert c.post("/api/auth/login", json={"email": "a@x.com", "password": "password1"}).status_code == 403
