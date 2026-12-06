"""Exercise & Wellness module: safe trimester-aware activities, restriction filtering, tracking, and doctor goals."""
from datetime import date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import knowledge
from ..database import get_db
from ..models import (DoctorProfile, ExerciseLog, ExercisePlan, HealthAlert, Notification, PatientProfile,
                      RecordConsent, Reminder, Role, User, VerificationStatus)
from ..pregnancy import pregnancy_status
from ..security import audit, require_roles

router = APIRouter(prefix="/api/exercise", tags=["exercise"])
PatientUser = Depends(require_roles(Role.patient))
DoctorUser = Depends(require_roles(Role.doctor))

DISCLAIMER = ("Stop immediately and contact your doctor if you notice dizziness, chest pain, vaginal bleeding, "
              "shortness of breath before exertion, regular painful contractions, or fluid leaking.")
EXERCISE_REFS = [r for r in knowledge.REFS if r["id"] in (4, 10)]

# Curated pregnancy-safe activity library with structured steps and safety tags
SAFE_LIBRARY = [
    {
        "id": "brisk_walk",
        "category": "walking",
        "title": "Comfortable Pace Walking",
        "duration_minutes": 20,
        "intensity": "light",
        "trimesters": [1, 2, 3],
        "contraindications": ["bed rest", "placenta previa", "bleeding", "no walking", "preterm"],
        "benefits": "Supports circulation, healthy blood sugar, mood, and stamina without joint strain.",
        "steps": [
            "Wear supportive, cushioned walking shoes and carry water.",
            "Start with 3 minutes of slow warm-up steps.",
            "Walk at a conversational pace (you should be able to talk comfortably) for 15 minutes.",
            "Cool down with 2 minutes of gentle pacing and calf stretches.",
        ],
        "guide_type": "walking",
    },
    {
        "id": "cat_cow_yoga",
        "category": "prenatal_yoga",
        "title": "Prenatal Cat-Cow & Pelvic Tilts",
        "duration_minutes": 12,
        "intensity": "light",
        "trimesters": [1, 2, 3],
        "contraindications": ["bed rest", "no yoga", "wrist pain", "bleeding", "preterm"],
        "benefits": "Relieves lower back tension and gently improves spinal mobility.",
        "steps": [
            "Kneel on a cushioned mat with hands under shoulders and knees under hips.",
            "Inhale gently, letting the belly soften slightly while lifting your gaze forward.",
            "Exhale slowly, rounding your upper back and tucking the tailbone comfortably.",
            "Repeat slowly for 8-10 breaths; stop if any abdominal tightness occurs.",
        ],
        "guide_type": "yoga",
    },
    {
        "id": "butterfly_stretch",
        "category": "stretching",
        "title": "Seated Butterfly & Side-Body Stretch",
        "duration_minutes": 10,
        "intensity": "light",
        "trimesters": [1, 2, 3],
        "contraindications": ["bed rest", "pelvic pain", "symphysis", "no stretching", "bleeding"],
        "benefits": "Eases hip tightness and upper back stiffness from posture changes.",
        "steps": [
            "Sit tall on a folded cushion with soles of your feet gently together or legs comfortably crossed.",
            "Rest hands on knees without pushing down; take 5 slow breaths.",
            "Raise one arm overhead and lean gently to the side for 3 breaths; switch sides.",
        ],
        "guide_type": "stretching",
    },
    {
        "id": "neck_shoulder_release",
        "category": "stretching",
        "title": "Gentle Neck & Shoulder Rolls",
        "duration_minutes": 8,
        "intensity": "light",
        "trimesters": [1, 2, 3],
        "contraindications": ["severe dizziness"],
        "benefits": "Reduces shoulder and upper back fatigue safely even during restricted activity.",
        "steps": [
            "Sit upright with feet flat on the floor.",
            "Slowly roll shoulders up, back, and down 6 times.",
            "Gently tilt right ear toward right shoulder for 3 slow breaths, then switch sides.",
        ],
        "guide_type": "stretching",
    },
    {
        "id": "diaphragmatic_breathing",
        "category": "breathing",
        "title": "4-6 Calming Belly Breathing",
        "duration_minutes": 10,
        "intensity": "light",
        "trimesters": [1, 2, 3],
        "contraindications": [],
        "benefits": "Calms the nervous system, lowers stress, and supports labor breathing preparation.",
        "steps": [
            "Sit comfortably or lie on your left side with pillow support.",
            "Place one hand on your chest and one on your belly.",
            "Inhale gently through your nose for 4 counts, then exhale slowly through pursed lips for 6 counts.",
            "Repeat for 8-10 minutes without holding your breath.",
        ],
        "guide_type": "breathing",
    },
    {
        "id": "progressive_relaxation",
        "category": "relaxation",
        "title": "Left-Side Guided Body Relaxation",
        "duration_minutes": 15,
        "intensity": "light",
        "trimesters": [1, 2, 3],
        "contraindications": [],
        "benefits": "Improves sleep readiness, lowers tension, and supports restful recovery.",
        "steps": [
            "Lie comfortably on your left side with a pillow between your knees and under your bump.",
            "Close your eyes and soften your jaw, shoulders, hands, and feet one by one.",
            "Focus on slow, steady breaths for 10-15 minutes.",
        ],
        "guide_type": "relaxation",
    },
]


class ExerciseLogIn(BaseModel):
    activity_type: Literal["walking", "prenatal_yoga", "stretching", "breathing", "relaxation"]
    title: str = Field(min_length=2, max_length=150)
    duration_minutes: int = Field(ge=1, le=240)
    intensity: Literal["light", "moderate"] = "light"
    notes: str | None = Field(default=None, max_length=500)


class ExerciseReminderIn(BaseModel):
    remind_at: datetime
    message: str = Field(default="Time for your gentle prenatal wellness routine", max_length=255)


class DoctorExerciseIn(BaseModel):
    daily_minutes_goal: int = Field(default=20, ge=0, le=120)
    restrictions: str | None = Field(default=None, max_length=1500)
    approved_activities: list[str] | None = None


def _filter_activities(plan: ExercisePlan | None, p: PatientProfile, has_urgent_alert: bool) -> tuple[list[dict], list[str]]:
    trimester = pregnancy_status(p).trimester or 2
    restr_text = ((plan.restrictions if plan else "") or "").lower()
    hist_text = (p.medical_history or "").lower()
    combined = f"{restr_text} {hist_text}"
    approved = set(plan.approved_activities or []) if (plan and plan.approved_activities) else None

    warnings: list[str] = []
    if has_urgent_alert:
        warnings.append("You have an unacknowledged urgent/emergency health alert — pause physical exertion and check with your doctor before exercising.")
    if restr_text:
        warnings.append(f"Doctor restrictions active: {plan.restrictions}")

    bed_rest = any(k in combined for k in ("bed rest", "pelvic rest", "complete rest", "no exercise"))
    safe: list[dict] = []
    for item in SAFE_LIBRARY:
        if trimester not in item["trimesters"]:
            continue
        if approved is not None and item["category"] not in approved and item["id"] not in approved:
            continue
        if bed_rest and item["category"] not in ("breathing", "relaxation"):
            continue
        if has_urgent_alert and item["category"] not in ("breathing", "relaxation"):
            continue
        if any(c in combined for c in item["contraindications"]):
            continue
        if f"no {item['category']}" in combined:
            continue
        safe.append(item)
    return safe, warnings


@router.get("/overview")
def exercise_overview(user: User = PatientUser, db: Session = Depends(get_db)):
    p: PatientProfile = user.patient_profile
    st = pregnancy_status(p)
    plan = db.scalars(
        select(ExercisePlan).where(ExercisePlan.patient_id == p.id).order_by(ExercisePlan.id.desc()).limit(1)
    ).first()
    open_urgent = bool(db.scalar(
        select(HealthAlert.id).where(
            HealthAlert.patient_id == p.id,
            HealthAlert.acknowledged.is_(False),
            HealthAlert.severity.in_(["urgent", "emergency"]),
        )
    ))
    recommendations, safety_notes = _filter_activities(plan, p, open_urgent)

    today = date.today()
    week_start = datetime.combine(today - timedelta(days=6), time.min)
    logs = db.scalars(
        select(ExerciseLog).where(ExerciseLog.patient_id == p.id).order_by(ExerciseLog.logged_at.desc()).limit(40)
    ).all()
    today_start = datetime.combine(today, time.min)
    today_minutes = sum(l.duration_minutes for l in logs if l.logged_at.replace(tzinfo=None) >= today_start)

    by_day = {(today - timedelta(days=i)): {"date": (today - timedelta(days=i)).isoformat(), "minutes": 0, "sessions": 0}
              for i in range(6, -1, -1)}
    for l in logs:
        if l.logged_at.replace(tzinfo=None) >= week_start:
            d = l.logged_at.date()
            if d in by_day:
                by_day[d]["minutes"] += l.duration_minutes
                by_day[d]["sessions"] += 1

    reminders = db.scalars(
        select(Reminder).where(Reminder.user_id == user.id, Reminder.kind == "exercise").order_by(Reminder.remind_at.desc()).limit(10)
    ).all()

    goal = plan.daily_minutes_goal if plan else (10 if open_urgent else 20)
    return {
        "pregnancy_stage": st.stage,
        "trimester": st.trimester,
        "daily_minutes_goal": goal,
        "today_minutes": today_minutes,
        "restrictions": plan.restrictions if plan else None,
        "approved_activities": plan.approved_activities if plan else None,
        "approved_by_doctor": plan.approved_by_doctor if plan else False,
        "safety_notes": safety_notes,
        "recommendations": recommendations,
        "logs": [
            {
                "id": l.id,
                "activity_type": l.activity_type,
                "title": l.title,
                "duration_minutes": l.duration_minutes,
                "intensity": l.intensity,
                "notes": l.notes,
                "logged_at": l.logged_at,
            }
            for l in logs
        ],
        "weekly_progress": list(by_day.values()),
        "reminders": [{"id": r.id, "message": r.message, "remind_at": r.remind_at, "completed": r.completed} for r in reminders],
        "references": [{"id": r["id"], "title": r["title"], "url": r["url"]} for r in EXERCISE_REFS],
        "disclaimer": DISCLAIMER,
    }


@router.post("/logs", status_code=201)
def log_exercise(data: ExerciseLogIn, user: User = PatientUser, db: Session = Depends(get_db)):
    p = user.patient_profile
    plan = db.scalars(select(ExercisePlan).where(ExercisePlan.patient_id == p.id).order_by(ExercisePlan.id.desc()).limit(1)).first()
    open_urgent = bool(db.scalar(select(HealthAlert.id).where(
        HealthAlert.patient_id == p.id, HealthAlert.acknowledged.is_(False), HealthAlert.severity.in_(["urgent", "emergency"])
    )))
    allowed, _ = _filter_activities(plan, p, open_urgent)
    allowed_cats = {a["category"] for a in allowed}
    if data.activity_type not in allowed_cats:
        raise HTTPException(400, f"{data.activity_type.replace('_', ' ').title()} is currently restricted by your care settings or active health alerts.")

    row = ExerciseLog(
        patient_id=p.id,
        activity_type=data.activity_type,
        title=data.title,
        duration_minutes=data.duration_minutes,
        intensity=data.intensity,
        notes=data.notes,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "activity_type": row.activity_type,
        "title": row.title,
        "duration_minutes": row.duration_minutes,
        "intensity": row.intensity,
        "notes": row.notes,
        "logged_at": row.logged_at,
    }


@router.delete("/logs/{log_id}", status_code=204)
def delete_exercise_log(log_id: int, user: User = PatientUser, db: Session = Depends(get_db)):
    row = db.get(ExerciseLog, log_id)
    if not row or row.patient_id != user.patient_profile.id:
        raise HTTPException(404, "Exercise log not found")
    db.delete(row)
    db.commit()


@router.post("/reminders", status_code=201)
def add_exercise_reminder(data: ExerciseReminderIn, user: User = PatientUser, db: Session = Depends(get_db)):
    rem = Reminder(user_id=user.id, kind="exercise", message=data.message, remind_at=data.remind_at.replace(tzinfo=None))
    db.add(rem)
    db.commit()
    db.refresh(rem)
    return {"id": rem.id, "message": rem.message, "remind_at": rem.remind_at}


@router.put("/doctor/{patient_id}")
def doctor_set_exercise(patient_id: int, data: DoctorExerciseIn, user: User = DoctorUser, db: Session = Depends(get_db)):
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

    ep = ExercisePlan(
        patient_id=p.id,
        created_by_doctor_id=d.id,
        daily_minutes_goal=data.daily_minutes_goal,
        restrictions=data.restrictions,
        approved_activities=data.approved_activities,
        trimester=pregnancy_status(p).trimester,
        approved_by_doctor=True,
    )
    db.add(ep)
    db.add(Notification(
        user_id=p.user_id,
        title="Doctor updated your exercise & activity plan",
        body=f"Daily goal: {data.daily_minutes_goal} mins." + (f" Restrictions: {data.restrictions}" if data.restrictions else ""),
    ))
    audit(db, user, "update_patient_exercise", "patient_profile", p.id)
    db.commit()
    return {
        "patient_id": p.id,
        "daily_minutes_goal": ep.daily_minutes_goal,
        "restrictions": ep.restrictions,
        "approved_activities": ep.approved_activities,
        "approved_by_doctor": True,
    }
