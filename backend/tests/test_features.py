import json
import os
os.environ["DATABASE_URL"] = "sqlite:///./test_features.db"
os.environ["GEMINI_API_KEY"] = "test-key-not-real"
from datetime import date, datetime, time, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app import gemini
from app.database import Base, engine
from app.main import app


class FakeGemini:
    def __init__(self):
        self.calls = []
        self.replies = []

    def __call__(self, url, json=None, headers=None, timeout=None):
        self.calls.append({"url": url, "json": json, "headers": headers})
        text = self.replies.pop(0) if self.replies else "{}"
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


@pytest.fixture()
def fake(monkeypatch):
    f = FakeGemini()
    monkeypatch.setattr(gemini.httpx, "post", f)
    return f


@pytest.fixture(scope="module")
def c():
    Base.metadata.drop_all(engine)
    with TestClient(app) as client:
        yield client
    Base.metadata.drop_all(engine)


def H(t):
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture(scope="module")
def env(c):
    p1 = c.post("/api/auth/register/patient", json={"email": "p1@m.com", "password": "password1", "full_name": "Meera", "last_menstrual_period": (date.today() - timedelta(weeks=20)).isoformat()}).json()["access_token"]
    p2 = c.post("/api/auth/register/patient", json={"email": "p2@m.com", "password": "password1", "full_name": "Kavya"}).json()["access_token"]
    d1 = c.post("/api/auth/register/doctor", json={"email": "d1@m.com", "password": "password1", "full_name": "Dr Rao", "specialization": "OBGYN", "qualifications": "MD", "license_number": "DOC1", "city": "Hyderabad"}).json()["access_token"]
    at = c.post("/api/auth/login", json={"email": "admin@momsafe.demo", "password": "Admin@12345"}).json()["access_token"]
    for d in c.get("/api/admin/doctors", headers=H(at)).json():
        c.put(f"/api/admin/doctors/{d['id']}/verify", json={"approve": True}, headers=H(at))
    doc_id = c.get("/api/doctors", headers=H(p1)).json()[0]["id"]
    return dict(p1=p1, p2=p2, d1=d1, at=at, doc_id=doc_id)


def test_appointments_availability_booking_double_booking_and_consultation(c, env):
    tomorrow = date.today() + timedelta(days=1)
    r = c.post("/api/doctor/availability", json={"weekday": tomorrow.weekday(), "start_time": "09:00:00", "end_time": "11:00:00", "slot_minutes": 30, "mode": "both"}, headers=H(env["d1"]))
    assert r.status_code == 201, r.text

    slots = c.get(f"/api/doctors/{env['doc_id']}/slots?target_date={tomorrow.isoformat()}", headers=H(env["p1"])).json()["dates"][0]["slots"]
    assert len(slots) == 4
    s0 = slots[0]["scheduled_at"]
    s1 = slots[1]["scheduled_at"]

    # Book slot 0 with consent
    b1 = c.post("/api/appointments", json={"doctor_id": env["doc_id"], "scheduled_at": s0, "mode": "online", "reason": "20-week scan review", "grant_consent": True}, headers=H(env["p1"]))
    assert b1.status_code == 201, b1.text
    appt_id = b1.json()["id"]

    # Double booking slot 0 must fail with 409
    b_dup = c.post("/api/appointments", json={"doctor_id": env["doc_id"], "scheduled_at": s0, "mode": "online"}, headers=H(env["p2"]))
    assert b_dup.status_code == 409

    # Another patient cannot cancel p1's appointment
    assert c.put(f"/api/appointments/{appt_id}/cancel", headers=H(env["p2"])).status_code == 404

    # Reschedule to slot 1
    rs = c.put(f"/api/appointments/{appt_id}/reschedule", json={"scheduled_at": s1, "mode": "offline"}, headers=H(env["p1"]))
    assert rs.status_code == 200 and rs.json()["mode"] == "offline"

    # Doctor accepts & completes with follow-up instructions
    assert c.put(f"/api/doctor/appointments/{appt_id}/respond", json={"status": "accepted"}, headers=H(env["d1"])).status_code == 200
    comp = c.post(f"/api/doctor/appointments/{appt_id}/complete", json={"notes": "BP 116/74, healthy growth", "follow_up_instructions": "Repeat CBC in 4 weeks", "follow_up_date": (tomorrow + timedelta(days=28)).isoformat()}, headers=H(env["d1"]))
    assert comp.status_code == 200 and comp.json()["status"] == "completed"


def test_nutrition_and_doctor_restrictions(c, env, fake):
    fake.replies = [json.dumps({
        "breakfast": {"items": ["2 ragi idli with sambar"], "benefits": "Calcium & iron", "approx_calories": 320},
        "morning_snack": {"items": ["Roasted makhana"], "benefits": "Light protein", "approx_calories": 150},
        "lunch": {"items": ["Brown rice, palak dal, curd"], "benefits": "Folate & probiotics", "approx_calories": 520},
        "evening_snack": {"items": ["Fruit bowl"], "benefits": "Vitamins", "approx_calories": 140},
        "dinner": {"items": ["2 phulka, lauki sabzi, paneer"], "benefits": "Protein", "approx_calories": 480},
        "hydration_tip": "Drink 2.5L water daily",
        "foods_to_avoid": ["Peanuts"],
        "key_nutrients": ["Iron", "Folate"],
        "citations": [4, 9],
    })]
    gen = c.post("/api/nutrition/plan/generate", json={"diet_preference": "veg", "allergies": "peanuts", "language": "en"}, headers=H(env["p1"]))
    assert gen.status_code == 200, gen.text
    assert "not a replacement" in gen.json()["disclaimer"]

    assert c.post("/api/nutrition/logs", json={"meal_type": "breakfast", "description": "Ragi dosa", "calories": 300, "protein_g": 10}, headers=H(env["p1"])).status_code == 201
    assert c.post("/api/nutrition/water", json={"water_ml": 250}, headers=H(env["p1"])).status_code == 201

    p1_id = c.get("/api/doctor/patients", headers=H(env["d1"])).json()[0]["patient_id"]
    assert c.put(f"/api/nutrition/doctor/{p1_id}", json={"restrictions": "Limit refined sugar", "water_goal_ml": 3000}, headers=H(env["d1"])).status_code == 200
    ov = c.get("/api/nutrition/overview", headers=H(env["p1"])).json()
    assert ov["plan"]["restrictions"] == "Limit refined sugar" and ov["today"]["water_ml"] >= 250


def test_exercise_safety_restriction_filtering(c, env):
    p1_id = c.get("/api/doctor/patients", headers=H(env["d1"])).json()[0]["patient_id"]
    assert c.put(f"/api/exercise/doctor/{p1_id}", json={"daily_minutes_goal": 10, "restrictions": "Strict bed rest advised"}, headers=H(env["d1"])).status_code == 200
    ov = c.get("/api/exercise/overview", headers=H(env["p1"])).json()
    cats = {r["category"] for r in ov["recommendations"]}
    assert "walking" not in cats and "prenatal_yoga" not in cats
    assert "breathing" in cats
    # Logging restricted walking must be blocked
    assert c.post("/api/exercise/logs", json={"activity_type": "walking", "title": "Walk", "duration_minutes": 15}, headers=H(env["p1"])).status_code == 400
    # Logging breathing succeeds
    assert c.post("/api/exercise/logs", json={"activity_type": "breathing", "title": "4-6 Breathing", "duration_minutes": 10}, headers=H(env["p1"])).status_code == 201


def test_wearables_companion_and_demo_mode(c, env):
    conn = c.post("/api/wearables/connect", json={"provider": "health_connect", "consent_given": True, "permissions": ["steps", "heart_rate", "sleep"]}, headers=H(env["p1"]))
    assert conn.status_code == 200
    tok = conn.json()["companion_token"]
    assert tok.startswith("msw_")

    sync = c.post("/api/wearables/sync", headers={"X-Companion-Token": tok}, json={
        "provider": "health_connect",
        "samples": [{"steps": 6200, "heart_rate": 78, "sleep_hours": 7.5}],
    })
    assert sync.status_code == 200 and sync.json()["is_demo"] is False

    demo = c.post("/api/wearables/demo-sync", json={"provider": "healthkit", "days": 7}, headers=H(env["p1"]))
    assert demo.status_code == 200 and demo.json()["is_demo"] is True

    m = c.get("/api/wearables/metrics?days=14", headers=H(env["p1"])).json()
    assert m["has_demo_data"] is True and m["has_real_data"] is True and len(m["weekly"]) == 7


def test_report_upload_download_share_and_tracker_and_postpartum(c, env, fake):
    fake.replies = [json.dumps({
        "extracted_text": "Hemoglobin 11.5 g/dL (11.0-14.0). Fasting sugar 86 mg/dL.",
        "detected_date": "2026-11-15",
        "summary": "Your hemoglobin and fasting blood sugar are within expected ranges.",
        "values": [{"test_name": "Hemoglobin", "value": "11.5", "unit": "g/dL", "reference_range": "11.0-14.0", "flagged": False}],
        "terminology": [{"term": "Hemoglobin", "explanation": "Protein in red blood cells that carries oxygen."}],
        "attention": [],
        "comparison": None,
    })]
    # Reject invalid extension
    bad = c.post("/api/ai/reports/upload", headers=H(env["p1"]), data={"title": "Bad", "ai_consent": "true"}, files={"file": ("note.exe", b"mz", "application/octet-stream")})
    assert bad.status_code == 400

    # Valid PNG upload
    png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    up = c.post("/api/ai/reports/upload", headers=H(env["p1"]), data={"title": "Lab PNG", "language": "en", "ai_consent": "true", "shared_with_doctors": "true"}, files={"file": ("lab.png", png, "image/png")})
    assert up.status_code == 201, up.text
    rid = up.json()["id"]
    assert up.json()["terminology"][0]["term"] == "Hemoglobin"

    assert c.get(f"/api/ai/reports/{rid}/download", headers=H(env["p1"])).status_code == 200
    assert c.get(f"/api/ai/reports/{rid}/download", headers=H(env["d1"])).status_code == 200
    assert c.get(f"/api/ai/reports/{rid}/download", headers=H(env["p2"])).status_code == 404

    # Tracker & Postpartum
    tr = c.get("/api/patient/tracker", headers=H(env["p1"])).json()
    assert tr["pregnancy"]["week"] == 20 and len(tr["milestones"]) > 0 and len(tr["reports"]) >= 1

    pp = c.post("/api/postpartum/checkins", json={"mood_score": 4, "pain_level": 2, "sleep_hours": 6.5, "bleeding_level": "heavy", "hydration_ml": 2500}, headers=H(env["p1"]))
    assert pp.status_code == 201 and pp.json()["alert_created"] is True

    # Feedback & Admin monitoring
    fb = c.post("/api/patient/feedback", json={"category": "feedback", "subject": "Great app", "message": "Very helpful tracker!"}, headers=H(env["p1"]))
    assert fb.status_code == 201
    fid = fb.json()["id"]
    assert c.put(f"/api/admin/complaints/{fid}/resolve", json={"admin_note": "Thank you!"}, headers=H(env["at"])).status_code == 200
    assert c.get("/api/admin/appointments", headers=H(env["at"])).json()
