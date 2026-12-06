"""Postpartum Care module: post-delivery recovery tracking, breastfeeding education, hydration, appointments & wellness check-ins."""
from datetime import date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import knowledge
from ..database import get_db
from ..models import (Appointment, EducationalContent, HealthAlert, Notification, PatientProfile,
                      PostpartumRecord, RecordConsent, Reminder, Role, User)
from ..security import audit, require_roles

router = APIRouter(prefix="/api/postpartum", tags=["postpartum"])
PatientUser = Depends(require_roles(Role.patient))

POSTPARTUM_REFS = [r for r in knowledge.REFS if r["id"] in (7, 8)]

BREASTFEEDING_CARDS = [
    {
        "title": "Early initiation & responsive feeding",
        "summary": "WHO recommends starting breastfeeding within the first hour after birth and feeding on demand (typically 8-12 times in 24 hours in early weeks).",
    },
    {
        "title": "Latch & comfort cues",
        "summary": "Your baby's mouth should cover a large part of the lower areola, with chin touching the breast and audible swallows without sharp nipple pain.",
    },
    {
        "title": "Hydration & energy needs",
        "summary": "Keep a full glass of water nearby during every feed (~2.8-3.0 L fluids daily) and add protein, iron, and calcium-rich Indian meals such as dal, ragi, milk/curd, greens, and nuts.",
    },
    {
        "title": "When to reach a lactation counsellor or doctor",
        "summary": "Seek help early for cracked nipples, painful engorgement, breast redness with fever, fewer than 6 wet diapers after day 4, or persistent sadness.",
    },
]

POSTPARTUM_NUTRITION = [
    "Warm, easy-to-digest iron and protein meals: moong dal khichdi with ghee, ragi porridge, methi/palak dal, paneer or eggs/chicken.",
    "Include calcium sources (curd, milk, sesame/til, ragi) to support maternal bone health during recovery and lactation.",
    "Drink a glass of water, buttermilk, or warm ajwain/jeera water around each feeding session.",
]


class PostpartumCheckinIn(BaseModel):
    recorded_on: date | None = None
    mood_score: int = Field(ge=1, le=5)
    pain_level: int = Field(ge=1, le=5)
    sleep_hours: float = Field(ge=0, le=24)
    bleeding_level: Literal["none", "light", "moderate", "heavy"] = "light"
    feeding_sessions: int | None = Field(default=None, ge=0, le=30)
    hydration_ml: int | None = Field(default=None, ge=0, le=8000)
    activity_minutes: int | None = Field(default=None, ge=0, le=300)
    energy_level: int | None = Field(default=None, ge=1, le=5)
    breastfeeding_notes: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=1000)


class DeliveryDateIn(BaseModel):
    delivery_date: date


@router.post("/delivery-date")
def set_delivery_date(data: DeliveryDateIn, user: User = PatientUser, db: Session = Depends(get_db)):
    p: PatientProfile = user.patient_profile
    p.delivery_date = data.delivery_date
    db.commit()
    return {"delivery_date": p.delivery_date, "postpartum_days": max(0, (date.today() - p.delivery_date).days)}


@router.get("/overview")
def postpartum_overview(user: User = PatientUser, db: Session = Depends(get_db)):
    p: PatientProfile = user.patient_profile
    today = date.today()
    days_since = (today - p.delivery_date).days if p.delivery_date else None
    weeks_since = max(0, days_since // 7) if days_since is not None else None

    records = db.scalars(
        select(PostpartumRecord).where(PostpartumRecord.patient_id == p.id)
        .order_by(PostpartumRecord.recorded_on.desc(), PostpartumRecord.id.desc()).limit(30)
    ).all()

    appts = db.scalars(
        select(Appointment).where(Appointment.patient_id == p.id).order_by(Appointment.scheduled_at.desc()).limit(10)
    ).all()
    reminders = db.scalars(
        select(Reminder).where(Reminder.user_id == user.id, Reminder.kind.in_(["postpartum", "follow_up", "hydration"]))
        .order_by(Reminder.remind_at.asc()).limit(15)
    ).all()
    edu = db.scalars(
        select(EducationalContent).where(EducationalContent.published.is_(True), EducationalContent.category == "postpartum")
        .order_by(EducationalContent.id.desc()).limit(10)
    ).all()

    def _avg(vals):
        clean = [v for v in vals if v is not None]
        return round(sum(clean) / len(clean), 1) if clean else None

    milestones = []
    if p.delivery_date:
        for d_off, label in [(1, "First 24-hour postnatal check"), (3, "Day 3 recovery & feeding check"),
                             (10, "Days 7-14 postnatal check-up"), (42, "6-week comprehensive postpartum visit")]:
            target = p.delivery_date + timedelta(days=d_off)
            milestones.append({"label": label, "target_date": target.isoformat(), "completed": today >= target})

    return {
        "delivery_date": p.delivery_date,
        "postpartum_days": max(0, days_since) if days_since is not None else None,
        "postpartum_weeks": weeks_since,
        "summary": {
            "total_checkins": len(records),
            "avg_mood": _avg([r.mood_score for r in records[:7]]),
            "avg_pain": _avg([r.pain_level for r in records[:7]]),
            "avg_sleep_hours": _avg([r.sleep_hours for r in records[:7]]),
            "avg_hydration_ml": _avg([r.hydration_ml for r in records[:7]]),
        },
        "checkins": [
            {
                "id": r.id,
                "recorded_on": r.recorded_on,
                "mood_score": r.mood_score,
                "pain_level": r.pain_level,
                "sleep_hours": r.sleep_hours,
                "bleeding_level": r.bleeding_level,
                "feeding_sessions": r.feeding_sessions,
                "hydration_ml": r.hydration_ml,
                "activity_minutes": r.activity_minutes,
                "energy_level": r.energy_level,
                "breastfeeding_notes": r.breastfeeding_notes,
                "notes": r.notes,
            }
            for r in records
        ],
        "milestones": milestones,
        "nutrition_guidance": POSTPARTUM_NUTRITION,
        "breastfeeding_education": BREASTFEEDING_CARDS,
        "articles": [{"id": c.id, "title": c.title, "body": c.body} for c in edu],
        "appointments": [
            {
                "id": a.id,
                "doctor_name": a.doctor.user.full_name if a.doctor and a.doctor.user else "Doctor",
                "scheduled_at": a.scheduled_at,
                "mode": a.mode,
                "status": a.status.value,
                "reason": a.reason,
            }
            for a in appts
        ],
        "reminders": [{"id": r.id, "kind": r.kind, "message": r.message, "remind_at": r.remind_at, "completed": r.completed} for r in reminders],
        "references": [{"id": r["id"], "title": r["title"], "url": r["url"]} for r in POSTPARTUM_REFS],
        "red_flag_notice": "Seek urgent medical care for heavy bleeding soaking a pad in an hour, fever, severe headache, painful swollen leg, breathing trouble, or persistent thoughts of self-harm.",
    }


@router.post("/checkins", status_code=201)
def create_checkin(data: PostpartumCheckinIn, user: User = PatientUser, db: Session = Depends(get_db)):
    p: PatientProfile = user.patient_profile
    rec = PostpartumRecord(
        patient_id=p.id,
        recorded_on=data.recorded_on or date.today(),
        mood_score=data.mood_score,
        pain_level=data.pain_level,
        sleep_hours=data.sleep_hours,
        bleeding_level=data.bleeding_level,
        feeding_sessions=data.feeding_sessions,
        hydration_ml=data.hydration_ml,
        activity_minutes=data.activity_minutes,
        energy_level=data.energy_level,
        breastfeeding_notes=data.breastfeeding_notes,
        notes=data.notes,
    )
    db.add(rec)
    db.flush()

    alert_msg = None
    severity = None
    if data.bleeding_level == "heavy":
        severity = "emergency"
        alert_msg = "Heavy postpartum bleeding reported during wellness check-in."
    elif data.mood_score == 1 or data.pain_level >= 5:
        severity = "urgent"
        alert_msg = "Postpartum check-in flagged severe pain or very low mood requiring clinician check-in."

    if alert_msg and severity:
        alert = HealthAlert(patient_id=p.id, severity=severity, message=alert_msg, rule_id="postpartum_checkin")
        db.add(alert)
        db.add(Notification(user_id=user.id, title="Postpartum wellness alert", body=alert_msg))
        for c in db.scalars(select(RecordConsent).where(RecordConsent.patient_id == p.id, RecordConsent.granted.is_(True))):
            db.add(Notification(user_id=c.doctor.user_id, title=f"Postpartum {severity} alert for {user.full_name}", body=alert_msg))

    audit(db, user, "postpartum_checkin", "postpartum_record", rec.id)
    db.commit()
    db.refresh(rec)
    return {"id": rec.id, "recorded_on": rec.recorded_on, "alert_created": bool(alert_msg)}
