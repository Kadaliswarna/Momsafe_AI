"""AI Food & Nutrition module: personalized Indian pregnancy meal guidance, food & water logging, and medicine reminders."""
from datetime import date, datetime, time, timedelta
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import gemini, knowledge
from ..database import get_db
from ..models import (AuditLog, DoctorProfile, FoodLog, HealthMetric, MedicineReminder, Notification,
                      NutritionPlan, PatientProfile, RecordConsent, Reminder, Role, User, VerificationStatus)
from ..pregnancy import pregnancy_status
from ..security import audit, require_roles

router = APIRouter(prefix="/api/nutrition", tags=["nutrition"])
PatientUser = Depends(require_roles(Role.patient))
DoctorUser = Depends(require_roles(Role.doctor))

DISCLAIMER = ("General wellness guidance only — not a replacement for professional dietary or medical advice. "
              "Always follow your obstetrician or registered dietitian's recommendations.")
NUTRITION_REFS = [r for r in knowledge.REFS if r["id"] in (3, 4, 6, 9)]
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

ALLERGEN_ALIASES = {
    "milk": ["milk", "dairy", "curd", "yogurt", "yoghurt", "paneer", "ghee", "butter", "cheese", "cream", "whey", "lassi", "buttermilk", "raita"],
    "dairy": ["milk", "dairy", "curd", "yogurt", "yoghurt", "paneer", "ghee", "butter", "cheese", "cream", "whey", "lassi", "buttermilk", "raita"],
    "peanut": ["peanut", "peanuts", "groundnut", "groundnuts"],
    "peanuts": ["peanut", "peanuts", "groundnut", "groundnuts"],
    "carrot": ["carrot", "carrots", "gajar"],
    "carrots": ["carrot", "carrots", "gajar"],
    "egg": ["egg", "eggs", "omelette", "omelet", "bhurji"],
    "eggs": ["egg", "eggs", "omelette", "omelet", "bhurji"],
    "soy": ["soy", "soya", "tofu", "edamame", "soybean"],
    "wheat": ["wheat", "roti", "chapati", "paratha", "phulka", "bread", "atta", "suji", "rava", "maida", "dalia"],
    "gluten": ["gluten", "wheat", "roti", "chapati", "paratha", "phulka", "bread", "atta", "suji", "rava", "maida", "dalia", "barley"],
    "fish": ["fish", "salmon", "rohu", "tuna", "pomfret", "mackerel", "sardine"],
    "shellfish": ["shellfish", "prawn", "prawns", "shrimp", "crab", "lobster"],
    "sesame": ["sesame", "til", "tahini"],
    "nuts": ["nut", "nuts", "almond", "almonds", "cashew", "cashews", "walnut", "walnuts", "pistachio", "pistachios", "hazelnut"],
    "tree nuts": ["almond", "almonds", "cashew", "cashews", "walnut", "walnuts", "pistachio", "pistachios", "hazelnut"],
}
VEGAN_EXCLUSIONS = ["milk", "dairy", "curd", "yogurt", "yoghurt", "paneer", "ghee", "butter", "cheese", "cream", "lassi", "buttermilk",
                    "raita", "egg", "eggs", "omelette", "chicken", "fish", "mutton", "meat", "prawn", "prawns", "honey"]

SAFE_MEAL_POOL = {
    "breakfast": [
        {"name": "Moong Dal Chilla + Mint Chutney", "items": ["Split yellow moong dal", "Spinach", "Fresh mint", "Coriander", "Ginger"], "benefits": "Plant protein, iron and folate.", "approx_calories": 350, "tags": ["veg", "vegan", "non-veg"]},
        {"name": "Oats Poha with Green Peas", "items": ["Rolled oats", "Flattened rice", "Green peas", "Curry leaves", "Lemon juice"], "benefits": "Gentle fiber, B-vitamins and steady morning energy.", "approx_calories": 320, "tags": ["veg", "vegan", "non-veg"]},
        {"name": "Ragi Idli + Coconut Chutney", "items": ["Finger millet (ragi)", "Urad dal", "Fresh coconut", "Roasted chana dal"], "benefits": "Rich in plant-based calcium and iron.", "approx_calories": 340, "tags": ["veg", "vegan", "non-veg"]},
        {"name": "Vegetable Besan Cheela", "items": ["Gram flour (besan)", "Tomatoes", "Spinach", "Turmeric", "Cumin"], "benefits": "Protein and iron without dairy or nuts.", "approx_calories": 330, "tags": ["veg", "vegan", "non-veg"]},
    ],
    "lunch": [
        {"name": "Palak Tofu + Jowar Bhakri + Cucumber Salad", "items": ["Spinach", "Tofu", "Jowar (sorghum) flatbread", "Cucumber", "Tomatoes"], "benefits": "High in iron, folate, calcium and fiber.", "approx_calories": 460, "tags": ["veg", "vegan", "non-veg"]},
        {"name": "Brown Rice + Masoor Dal + Bhindi Sabzi", "items": ["Brown rice", "Red lentils (masoor)", "Okra (bhindi)", "Lemon", "Cumin"], "benefits": "Balanced plant protein and complex carbs.", "approx_calories": 480, "tags": ["veg", "vegan", "non-veg"]},
        {"name": "Rajma Chawal + Kachumber Salad", "items": ["Kidney beans (rajma)", "Steamed rice", "Cucumber", "Onion", "Tomato"], "benefits": "Iron, folate and slow-release energy.", "approx_calories": 490, "tags": ["veg", "vegan", "non-veg"]},
        {"name": "Grilled Chicken + Quinoa + Steamed Broccoli", "items": ["Chicken breast", "Quinoa", "Broccoli", "Olive oil", "Lemon"], "benefits": "Lean protein, iron and vitamin C.", "approx_calories": 500, "tags": ["non-veg"]},
    ],
    "dinner": [
        {"name": "Moong Dal Khichdi + Lauki Sabzi", "items": ["Yellow moong dal", "Rice", "Bottle gourd (lauki)", "Turmeric", "Cumin"], "benefits": "Light, easy-to-digest evening nourishment.", "approx_calories": 400, "tags": ["veg", "vegan", "non-veg"]},
        {"name": "Millet Khichdi + Steamed Greens", "items": ["Foxtail millet", "Toor dal", "Spinach", "Fenugreek leaves", "Ginger"], "benefits": "Rich in iron, magnesium and gentle fiber.", "approx_calories": 390, "tags": ["veg", "vegan", "non-veg"]},
        {"name": "Chana Dal + Bajra Roti + Zucchini", "items": ["Split Bengal gram", "Pearl millet (bajra) flour", "Zucchini", "Coriander"], "benefits": "Iron-rich dinner supporting hemoglobin.", "approx_calories": 420, "tags": ["veg", "vegan", "non-veg"]},
        {"name": "Clear Chicken & Spinach Soup + Millet Toast", "items": ["Chicken broth", "Spinach", "Sweet potato", "Millet bread", "Black pepper"], "benefits": "Warm protein and hydration before rest.", "approx_calories": 380, "tags": ["non-veg"]},
    ],
}

DEMO_MEDICINE_REMINDERS = [
    ("Folic Acid", "400 mcg", "08:00"),
    ("Iron Supplement", "1 tablet", "14:00"),
    ("Calcium + Vitamin D", "1 tablet", "20:00"),
]


def _parse_allergies(raw: str | list[str] | None) -> list[str]:
    if not raw:
        return []
    parts = raw if isinstance(raw, list) else re.split(r"[,;\n]+", raw)
    out: list[str] = []
    seen: set[str] = set()
    for part in parts:
        cleaned = str(part).strip()
        if not cleaned or cleaned.lower() in ("none", "none reported", "nil", "na"):
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            out.append(cleaned)
    return out


def _forbidden_terms(allergies: list[str], diet: str) -> list[str]:
    terms: set[str] = set()
    for a in allergies:
        low = a.lower().strip()
        terms.add(low)
        if low.endswith("s") and len(low) > 3:
            terms.add(low[:-1])
        for alias in ALLERGEN_ALIASES.get(low, []):
            terms.add(alias)
    if diet == "vegan":
        terms.update(VEGAN_EXCLUSIONS)
    return sorted(terms)


def _contains_forbidden(text: str, terms: list[str]) -> bool:
    low = text.lower()
    for t in terms:
        if re.search(rf"\b{re.escape(t)}\b", low):
            return True
    return False


def _sanitize_meal_plan(ai_plan: dict, allergies: list[str], diet: str) -> dict:
    terms = _forbidden_terms(allergies, diet)
    cleaned: dict = {}
    for slot in ("breakfast", "lunch", "dinner"):
        raw_meal = ai_plan.get(slot)
        meal = dict(raw_meal) if isinstance(raw_meal, dict) else {}
        items = [str(x).strip() for x in (meal.get("items") or []) if str(x).strip()]
        name = str(meal.get("name") or "").strip() or (items[0] if items else "")
        benefits = str(meal.get("benefits") or "").strip()
        blob = " ".join([name, *items, benefits])
        if not name or not items or _contains_forbidden(blob, terms):
            replacement = next(
                (
                    m for m in SAFE_MEAL_POOL[slot]
                    if diet in m["tags"] and not _contains_forbidden(" ".join([m["name"], *m["items"]]), terms)
                ),
                None,
            )
            if replacement:
                meal = {
                    "name": replacement["name"],
                    "items": list(replacement["items"]),
                    "benefits": replacement["benefits"],
                    "approx_calories": replacement["approx_calories"],
                }
            else:
                safe_items = [it for it in items if not _contains_forbidden(it, terms)] or ["Fresh seasonal fruits & grains"]
                meal = {
                    "name": name if not _contains_forbidden(name, terms) else f"Allergen-Free {slot.title()} Bowl",
                    "items": safe_items,
                    "benefits": benefits if not _contains_forbidden(benefits, terms) else "Balanced allergen-free meal.",
                    "approx_calories": int(meal.get("approx_calories") or 380),
                }
        else:
            meal["name"] = name
            meal["items"] = items
            meal["approx_calories"] = int(meal.get("approx_calories") or 380)
        cleaned[slot] = meal

    for k in ("morning_snack", "evening_snack"):
        if isinstance(ai_plan.get(k), dict):
            sub = dict(ai_plan[k])
            sub_items = [str(x).strip() for x in (sub.get("items") or []) if str(x).strip()]
            if sub_items and not _contains_forbidden(" ".join([str(sub.get("name", "")), *sub_items]), terms):
                cleaned[k] = sub

    existing_avoid = [str(x).strip() for x in (ai_plan.get("foods_to_avoid") or []) if str(x).strip()]
    merged_avoid: list[str] = []
    seen_avoid: set[str] = set()
    for x in [*allergies, *existing_avoid]:
        if x.lower() not in seen_avoid:
            seen_avoid.add(x.lower())
            merged_avoid.append(x)

    cleaned["hydration_tip"] = str(ai_plan.get("hydration_tip") or "Drink 8–10 glasses of water daily alongside fresh home-cooked meals.")
    cleaned["foods_to_avoid"] = merged_avoid
    cleaned["key_nutrients"] = [str(x) for x in (ai_plan.get("key_nutrients") or ["Iron", "Folate", "Calcium", "Protein"])][:8]
    cleaned["citations"] = ai_plan.get("citations") or [3, 4, 9]
    if ai_plan.get("doctor_guidance"):
        cleaned["doctor_guidance"] = ai_plan["doctor_guidance"]
    return cleaned


def _med_out(r: MedicineReminder) -> dict:
    return {
        "id": r.id,
        "medicine_name": r.medicine_name,
        "dosage": r.dosage,
        "reminder_time": r.reminder_time,
        "enabled": r.enabled,
        "is_demo": r.is_demo,
    }


def _ensure_demo_medicine_reminders(db: Session, user_id: int, patient_id: int) -> list[MedicineReminder]:
    rows = db.scalars(
        select(MedicineReminder).where(MedicineReminder.patient_id == patient_id).order_by(MedicineReminder.reminder_time.asc(), MedicineReminder.id.asc())
    ).all()
    if rows:
        return rows
    touched = db.scalar(
        select(AuditLog.id).where(AuditLog.actor_id == user_id, AuditLog.resource == "medicine_reminder").limit(1)
    )
    if touched:
        return []
    for name, dosage, rtime in DEMO_MEDICINE_REMINDERS:
        db.add(MedicineReminder(patient_id=patient_id, medicine_name=name, dosage=dosage, reminder_time=rtime, enabled=True, is_demo=True))
    db.commit()
    return db.scalars(
        select(MedicineReminder).where(MedicineReminder.patient_id == patient_id).order_by(MedicineReminder.reminder_time.asc(), MedicineReminder.id.asc())
    ).all()


class NutritionGenerateIn(BaseModel):
    diet_preference: Literal["veg", "non-veg", "vegan"] | None = None
    allergies: str | list[str] | None = None
    cuisine_focus: str = Field(default="Indian balanced home-style", max_length=120)
    language: Literal["en", "te", "hi"] = "en"


class MedicineReminderIn(BaseModel):
    medicine_name: str = Field(min_length=2, max_length=120)
    dosage: str | None = Field(default=None, max_length=80)
    reminder_time: str
    enabled: bool = True

    @field_validator("medicine_name")
    @classmethod
    def _clean_name(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 2:
            raise ValueError("Medicine name must be at least 2 characters")
        return s

    @field_validator("dosage")
    @classmethod
    def _clean_dosage(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        return s or None

    @field_validator("reminder_time")
    @classmethod
    def _check_time(cls, v: str) -> str:
        s = v.strip()
        if not TIME_RE.match(s):
            raise ValueError("Reminder time must be in HH:MM format (e.g. 08:00 or 20:00)")
        return s


class MedicineToggleIn(BaseModel):
    enabled: bool


class FoodLogIn(BaseModel):
    meal_type: Literal["breakfast", "lunch", "dinner", "snack"]
    description: str = Field(min_length=2, max_length=255)
    calories: float | None = Field(default=None, ge=0, le=5000)
    protein_g: float | None = Field(default=None, ge=0, le=500)
    water_ml: int | None = Field(default=None, ge=0, le=5000)


class WaterLogIn(BaseModel):
    water_ml: int = Field(ge=50, le=3000)


class WaterReminderIn(BaseModel):
    remind_at: datetime
    message: str = Field(default="Time to drink a glass of water (250 ml)", max_length=255)


class DoctorNutritionIn(BaseModel):
    restrictions: str | None = Field(default=None, max_length=1500)
    water_goal_ml: int = Field(default=2500, ge=1000, le=5000)
    notes: str | None = Field(default=None, max_length=1500)


def _weekly_summary(db: Session, patient_id: int) -> list[dict]:
    today = date.today()
    start_dt = datetime.combine(today - timedelta(days=6), time.min)
    foods = db.scalars(
        select(FoodLog).where(FoodLog.patient_id == patient_id, FoodLog.logged_at >= start_dt)
    ).all()
    waters = db.scalars(
        select(HealthMetric).where(
            HealthMetric.patient_id == patient_id,
            HealthMetric.metric_type == "water_ml",
            HealthMetric.recorded_at >= start_dt,
        )
    ).all()

    by_day: dict[date, dict] = {
        (today - timedelta(days=i)): {"date": (today - timedelta(days=i)).isoformat(), "calories": 0.0, "protein_g": 0.0, "water_ml": 0, "meals": 0}
        for i in range(6, -1, -1)
    }
    for f in foods:
        d = f.logged_at.date()
        if d in by_day:
            by_day[d]["calories"] += float(f.calories or 0)
            by_day[d]["protein_g"] += float(f.protein_g or 0)
            by_day[d]["water_ml"] += int(f.water_ml or 0)
            by_day[d]["meals"] += 1
    for w in waters:
        d = w.recorded_at.date()
        if d in by_day:
            by_day[d]["water_ml"] += int(w.value or 0)
    return list(by_day.values())


@router.get("/overview")
def nutrition_overview(user: User = PatientUser, db: Session = Depends(get_db)):
    p: PatientProfile = user.patient_profile
    st = pregnancy_status(p)
    plan = db.scalars(
        select(NutritionPlan).where(NutritionPlan.patient_id == p.id).order_by(NutritionPlan.id.desc()).limit(1)
    ).first()
    today_start = datetime.combine(date.today(), time.min)
    logs = db.scalars(
        select(FoodLog).where(FoodLog.patient_id == p.id).order_by(FoodLog.logged_at.desc()).limit(30)
    ).all()
    today_foods = [l for l in logs if l.logged_at.replace(tzinfo=None) >= today_start]
    water_metrics = db.scalars(
        select(HealthMetric).where(
            HealthMetric.patient_id == p.id,
            HealthMetric.metric_type == "water_ml",
            HealthMetric.recorded_at >= today_start,
        )
    ).all()
    today_water = sum(int(m.value) for m in water_metrics) + sum(int(l.water_ml or 0) for l in today_foods)
    reminders = db.scalars(
        select(Reminder).where(Reminder.user_id == user.id, Reminder.kind == "hydration").order_by(Reminder.remind_at.desc()).limit(10)
    ).all()

    med_reminders = _ensure_demo_medicine_reminders(db, user.id, p.id)

    return {
        "pregnancy_stage": st.stage,
        "trimester": st.trimester,
        "week": st.week,
        "diet_preference": p.diet_preference or "veg",
        "allergies": p.allergies,
        "allergies_list": _parse_allergies(p.allergies),
        "plan": {
            "id": plan.id,
            "meals": plan.plan,
            "restrictions": plan.restrictions,
            "water_goal_ml": plan.water_goal_ml,
            "reviewed_by_clinician": plan.reviewed_by_clinician,
            "updated_at": plan.updated_at,
        } if plan else None,
        "today": {
            "calories": round(sum(float(l.calories or 0) for l in today_foods), 1),
            "protein_g": round(sum(float(l.protein_g or 0) for l in today_foods), 1),
            "meals_logged": len(today_foods),
            "water_ml": today_water,
            "water_goal_ml": plan.water_goal_ml if plan else 2500,
        },
        "logs": [
            {
                "id": l.id,
                "meal_type": l.meal_type,
                "description": l.description,
                "calories": l.calories,
                "protein_g": l.protein_g,
                "water_ml": l.water_ml,
                "logged_at": l.logged_at,
            }
            for l in logs
        ],
        "weekly_summary": _weekly_summary(db, p.id),
        "water_reminders": [
            {"id": r.id, "message": r.message, "remind_at": r.remind_at, "completed": r.completed}
            for r in reminders
        ],
        "medicine_reminders": [_med_out(r) for r in med_reminders],
        "references": [{"id": r["id"], "title": r["title"], "url": r["url"]} for r in NUTRITION_REFS],
        "disclaimer": DISCLAIMER,
    }


@router.post("/plan/generate")
def generate_nutrition_plan(data: NutritionGenerateIn, user: User = PatientUser, db: Session = Depends(get_db)):
    p: PatientProfile = user.patient_profile
    if data.diet_preference:
        p.diet_preference = data.diet_preference
    allergy_list = _parse_allergies(data.allergies) if data.allergies is not None else _parse_allergies(p.allergies)
    if data.allergies is not None:
        p.allergies = ", ".join(allergy_list)

    st = pregnancy_status(p)
    latest = db.scalars(
        select(NutritionPlan).where(NutritionPlan.patient_id == p.id).order_by(NutritionPlan.id.desc()).limit(1)
    ).first()
    doctor_restrictions = latest.restrictions if latest else None
    water_goal = latest.water_goal_ml if latest else 2500
    diet = data.diet_preference or p.diet_preference or "veg"
    diet_label = {"veg": "Vegetarian (no meat, poultry, fish, or eggs)", "non-veg": "Non-Vegetarian", "vegan": "Strict Vegan (100% plant-based; NO dairy, milk, curd, paneer, ghee, cheese, eggs, meat, fish, or honey)"}[diet]
    allergies_str = ", ".join(allergy_list) if allergy_list else "none reported"

    lang_name = {"en": "English", "te": "Telugu (తెలుగు)", "hi": "Hindi (हिन्दी)"}[data.language]
    refs_txt = "\n".join(f"[{r['id']}] {r['title']}: {r['text']}" for r in NUTRITION_REFS)
    system = ("You are MomSafe AI's maternal nutrition assistant. Provide safe, balanced general wellness meal ideas "
              "aligned with WHO and ACOG pregnancy nutrition guidance. Never diagnose, never prescribe supplements or medicines, "
              "strictly obey the diet preference (especially Vegan/Vegetarian), strictly exclude every listed allergen and its derivatives, "
              "and follow all clinician dietary restrictions.")
    prompt = (
        f"Create a 1-day healthy {data.cuisine_focus} pregnancy meal plan in {lang_name}. Respond with JSON only:\n"
        '{"breakfast": {"name": str, "items": [str], "benefits": str, "approx_calories": int}, '
        '"lunch": {"name": str, "items": [str], "benefits": str, "approx_calories": int}, '
        '"dinner": {"name": str, "items": [str], "benefits": str, "approx_calories": int}, '
        '"hydration_tip": str, "foods_to_avoid": [str], "key_nutrients": [str], "citations": [int]}\n'
        f"Patient profile: stage={st.stage}, trimester={st.trimester or 'general'}, week={st.week}, diet={diet_label}.\n"
        f"Food allergies to STRICTLY EXCLUDE from every dish and ingredient: {allergies_str}.\n"
        f"Doctor-reported dietary restrictions: {doctor_restrictions or 'none'}.\n"
        f"Medical history context: {p.medical_history or 'none'}.\n"
        f"Validated references:\n{refs_txt}"
    )

    try:
        raw_plan = gemini.generate_json(prompt, system)
    except gemini.GeminiNotConfigured as e:
        raise HTTPException(503, str(e))
    except gemini.GeminiError as e:
        raise HTTPException(502, str(e))

    ai_plan = _sanitize_meal_plan(raw_plan, allergy_list, diet)
    np = NutritionPlan(
        patient_id=p.id,
        created_by_doctor_id=latest.created_by_doctor_id if latest else None,
        plan=ai_plan,
        restrictions=doctor_restrictions,
        trimester=st.trimester,
        diet_preference=diet,
        water_goal_ml=water_goal,
        language=data.language,
        reviewed_by_clinician=latest.reviewed_by_clinician if latest else False,
    )
    db.add(np)
    audit(db, user, "generate_nutrition_plan", "nutrition_plan")
    db.commit()
    db.refresh(np)
    return {
        "id": np.id,
        "diet_preference": diet,
        "allergies_list": allergy_list,
        "meals": np.plan,
        "restrictions": np.restrictions,
        "water_goal_ml": np.water_goal_ml,
        "references": [{"id": r["id"], "title": r["title"], "url": r["url"]} for r in NUTRITION_REFS],
        "disclaimer": DISCLAIMER,
    }


@router.post("/logs", status_code=201)
def log_food(data: FoodLogIn, user: User = PatientUser, db: Session = Depends(get_db)):
    p = user.patient_profile
    row = FoodLog(
        patient_id=p.id,
        meal_type=data.meal_type,
        description=data.description,
        calories=data.calories,
        protein_g=data.protein_g,
        water_ml=data.water_ml,
        logged_at=datetime.now(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "meal_type": row.meal_type,
        "description": row.description,
        "calories": row.calories,
        "protein_g": row.protein_g,
        "water_ml": row.water_ml,
        "logged_at": row.logged_at,
    }


@router.delete("/logs/{log_id}", status_code=204)
def delete_food_log(log_id: int, user: User = PatientUser, db: Session = Depends(get_db)):
    row = db.get(FoodLog, log_id)
    if not row or row.patient_id != user.patient_profile.id:
        raise HTTPException(404, "Food log not found")
    db.delete(row)
    db.commit()


@router.post("/water", status_code=201)
def log_water(data: WaterLogIn, user: User = PatientUser, db: Session = Depends(get_db)):
    m = HealthMetric(patient_id=user.patient_profile.id, metric_type="water_ml", value=float(data.water_ml), unit="ml", source="manual", recorded_at=datetime.now())
    db.add(m)
    db.commit()
    return {"id": m.id, "water_ml": data.water_ml, "recorded_at": m.recorded_at}


@router.post("/water-reminder", status_code=201)
def add_water_reminder(data: WaterReminderIn, user: User = PatientUser, db: Session = Depends(get_db)):
    rem = Reminder(user_id=user.id, kind="hydration", message=data.message, remind_at=data.remind_at.replace(tzinfo=None))
    db.add(rem)
    db.commit()
    db.refresh(rem)
    return {"id": rem.id, "message": rem.message, "remind_at": rem.remind_at}


@router.put("/doctor/{patient_id}")
def doctor_set_nutrition(patient_id: int, data: DoctorNutritionIn, user: User = DoctorUser, db: Session = Depends(get_db)):
    d: DoctorProfile = user.doctor_profile
    if d.verification_status != VerificationStatus.approved:
        raise HTTPException(403, "Your account is awaiting admin verification")
    consent = db.scalar(select(RecordConsent).where(
        RecordConsent.patient_id == patient_id,
        RecordConsent.doctor_id == d.id,
        RecordConsent.granted.is_(True),
    ))
    if not consent:
        raise HTTPException(403, "The patient has not shared their records with you")
    p = db.get(PatientProfile, patient_id)
    if not p:
        raise HTTPException(404, "Patient not found")
    latest = db.scalars(select(NutritionPlan).where(NutritionPlan.patient_id == p.id).order_by(NutritionPlan.id.desc()).limit(1)).first()
    plan_payload = dict(latest.plan) if latest and latest.plan else {}
    if data.notes:
        plan_payload["doctor_guidance"] = data.notes

    np = NutritionPlan(
        patient_id=p.id,
        created_by_doctor_id=d.id,
        plan=plan_payload or None,
        restrictions=data.restrictions,
        trimester=pregnancy_status(p).trimester,
        diet_preference=p.diet_preference,
        water_goal_ml=data.water_goal_ml,
        reviewed_by_clinician=True,
    )
    db.add(np)
    db.add(Notification(user_id=p.user_id, title="Doctor updated your nutrition guidance",
                        body=data.restrictions or data.notes or "Review your updated nutrition plan."))
    audit(db, user, "update_patient_nutrition", "patient_profile", p.id)
    db.commit()
    return {"patient_id": p.id, "restrictions": np.restrictions, "water_goal_ml": np.water_goal_ml, "reviewed_by_clinician": True}


# ---------- Medicine Reminders ----------
def _check_duplicate_med(db: Session, patient_id: int, name: str, reminder_time: str, exclude_id: int | None = None):
    stmt = select(MedicineReminder).where(
        MedicineReminder.patient_id == patient_id,
        func.lower(MedicineReminder.medicine_name) == name.strip().lower(),
        MedicineReminder.reminder_time == reminder_time.strip(),
    )
    if exclude_id is not None:
        stmt = stmt.where(MedicineReminder.id != exclude_id)
    if db.scalar(stmt):
        raise HTTPException(409, "A reminder for this medicine at this time already exists.")


@router.get("/medicine-reminders")
def list_medicine_reminders(user: User = PatientUser, db: Session = Depends(get_db)):
    rows = _ensure_demo_medicine_reminders(db, user.id, user.patient_profile.id)
    return [_med_out(r) for r in rows]


@router.post("/medicine-reminders", status_code=201)
def create_medicine_reminder(data: MedicineReminderIn, user: User = PatientUser, db: Session = Depends(get_db)):
    p = user.patient_profile
    _check_duplicate_med(db, p.id, data.medicine_name, data.reminder_time)
    row = MedicineReminder(
        patient_id=p.id,
        medicine_name=data.medicine_name,
        dosage=data.dosage,
        reminder_time=data.reminder_time,
        enabled=data.enabled,
        is_demo=False,
    )
    db.add(row)
    db.flush()
    audit(db, user, "create_medicine_reminder", "medicine_reminder", row.id)
    db.commit()
    db.refresh(row)
    return _med_out(row)


@router.put("/medicine-reminders/{reminder_id}")
def update_medicine_reminder(reminder_id: int, data: MedicineReminderIn, user: User = PatientUser, db: Session = Depends(get_db)):
    p = user.patient_profile
    row = db.get(MedicineReminder, reminder_id)
    if not row or row.patient_id != p.id:
        raise HTTPException(404, "Medicine reminder not found")
    _check_duplicate_med(db, p.id, data.medicine_name, data.reminder_time, exclude_id=row.id)
    row.medicine_name = data.medicine_name
    row.dosage = data.dosage
    row.reminder_time = data.reminder_time
    row.enabled = data.enabled
    row.is_demo = False
    audit(db, user, "update_medicine_reminder", "medicine_reminder", row.id)
    db.commit()
    db.refresh(row)
    return _med_out(row)


@router.patch("/medicine-reminders/{reminder_id}/toggle")
def toggle_medicine_reminder(reminder_id: int, data: MedicineToggleIn, user: User = PatientUser, db: Session = Depends(get_db)):
    p = user.patient_profile
    row = db.get(MedicineReminder, reminder_id)
    if not row or row.patient_id != p.id:
        raise HTTPException(404, "Medicine reminder not found")
    row.enabled = data.enabled
    audit(db, user, "toggle_medicine_reminder", "medicine_reminder", row.id)
    db.commit()
    db.refresh(row)
    return _med_out(row)


@router.delete("/medicine-reminders/{reminder_id}", status_code=204)
def delete_medicine_reminder(reminder_id: int, user: User = PatientUser, db: Session = Depends(get_db)):
    p = user.patient_profile
    row = db.get(MedicineReminder, reminder_id)
    if not row or row.patient_id != p.id:
        raise HTTPException(404, "Medicine reminder not found")
    db.delete(row)
    audit(db, user, "delete_medicine_reminder", "medicine_reminder", reminder_id)
    db.commit()
