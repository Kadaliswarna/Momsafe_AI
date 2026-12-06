import json
import os

os.environ["DATABASE_URL"] = "sqlite:///./test_nutrition_meds.db"
os.environ["GEMINI_API_KEY"] = "test-key-not-real"

import httpx
import pytest
from fastapi.testclient import TestClient

from app import gemini
from app.database import Base, engine
from app.main import app


class FakeGemini:
    def __init__(self):
        self.replies = []

    def __call__(self, url, json=None, headers=None, timeout=None):
        text = self.replies.pop(0) if self.replies else "{}"
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(engine)


def test_vegan_allergy_exclusion_and_medicine_reminders(client, monkeypatch):
    fake = FakeGemini()
    monkeypatch.setattr(gemini.httpx, "post", fake)

    reg = client.post(
        "/api/auth/register/patient",
        json={"email": "nut.mom@example.com", "password": "password1", "full_name": "Kavya"},
    )
    assert reg.status_code == 201, reg.text
    h = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Initial overview auto-populates 3 sample medicine reminders
    ov = client.get("/api/nutrition/overview", headers=h)
    assert ov.status_code == 200
    meds = ov.json()["medicine_reminders"]
    assert [m["medicine_name"] for m in meds] == ["Folic Acid", "Iron Supplement", "Calcium + Vitamin D"]

    # Even if Gemini leaks an allergen ("Peanut" / "Milk"), sanitizer strips/replaces it
    fake.replies = [
        json.dumps(
            {
                "breakfast": {"name": "Peanut Butter Toast + Milk", "items": ["Peanut butter", "Whole wheat bread", "Milk"], "benefits": "Energy", "approx_calories": 350},
                "lunch": {"name": "Palak Tofu + Jowar Bhakri", "items": ["Spinach", "Tofu", "Jowar flour"], "benefits": "Iron", "approx_calories": 460},
                "dinner": {"name": "Carrot Halwa + Curd", "items": ["Carrot", "Curd"], "benefits": "Sweet", "approx_calories": 410},
                "hydration_tip": "Drink water",
                "foods_to_avoid": [],
                "key_nutrients": ["Iron", "Folate"],
            }
        )
    ]
    gen = client.post(
        "/api/nutrition/plan/generate",
        json={"diet_preference": "vegan", "allergies": ["Carrot", "Peanut"]},
        headers=h,
    )
    assert gen.status_code == 200, gen.text
    meals = gen.json()["meals"]
    for slot in ("breakfast", "lunch", "dinner"):
        blob = " ".join([meals[slot]["name"], *meals[slot]["items"]]).lower()
        assert "peanut" not in blob
        assert "carrot" not in blob
        assert "milk" not in blob
        assert "curd" not in blob
    assert "Carrot" in meals["foods_to_avoid"] and "Peanut" in meals["foods_to_avoid"]

    # Medicine reminder create, duplicate prevention, edit, toggle, delete
    c1 = client.post(
        "/api/nutrition/medicine-reminders",
        json={"medicine_name": "Vitamin B12", "dosage": "500 mcg", "reminder_time": "09:30", "enabled": True},
        headers=h,
    )
    assert c1.status_code == 201, c1.text
    mid = c1.json()["id"]

    # Duplicate blocked with 409
    dup = client.post(
        "/api/nutrition/medicine-reminders",
        json={"medicine_name": "vitamin b12", "dosage": "500 mcg", "reminder_time": "09:30", "enabled": True},
        headers=h,
    )
    assert dup.status_code == 409

    # Edit
    upd = client.put(
        f"/api/nutrition/medicine-reminders/{mid}",
        json={"medicine_name": "Vitamin B12", "dosage": "1000 mcg", "reminder_time": "10:00", "enabled": True},
        headers=h,
    )
    assert upd.status_code == 200 and upd.json()["dosage"] == "1000 mcg"

    # Toggle
    tog = client.patch(f"/api/nutrition/medicine-reminders/{mid}/toggle", json={"enabled": False}, headers=h)
    assert tog.status_code == 200 and tog.json()["enabled"] is False

    # Delete all reminders and ensure deleted demo entries stay deleted
    for m in client.get("/api/nutrition/medicine-reminders", headers=h).json():
        assert client.delete(f"/api/nutrition/medicine-reminders/{m['id']}", headers=h).status_code == 204
    assert client.get("/api/nutrition/medicine-reminders", headers=h).json() == []
