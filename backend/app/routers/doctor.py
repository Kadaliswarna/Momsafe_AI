from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import schemas
from ..database import get_db
from ..models import (Appointment, Consultation, DoctorAvailability, DoctorProfile, ExercisePlan, ExtractedRecord,
                      HealthAlert, MedicalReport, NutritionPlan, PatientProfile, RecordConsent, Role, User,
                      VerificationStatus)
from ..pregnancy import pregnancy_status
from ..security import audit, current_user, require_roles
from .wearables import compute_wearable_metrics

router = APIRouter(prefix="/api", tags=["doctor"])
DoctorUser = Depends(require_roles(Role.doctor))


def _doc(user: User) -> DoctorProfile:
    if not user.doctor_profile:
        raise HTTPException(404, "Doctor profile not found")
    return user.doctor_profile


def _out(d: DoctorProfile) -> schemas.DoctorOut:
    return schemas.DoctorOut(id=d.id, full_name=d.user.full_name, specialization=d.specialization, qualifications=d.qualifications,
                             experience_years=d.experience_years, hospital=d.hospital, city=d.city, bio=d.bio,
                             consultation_fee=d.consultation_fee, verification_status=d.verification_status.value)


@router.get("/doctors", response_model=list[schemas.DoctorOut])
def search_doctors(q: str | None = None, specialization: str | None = None, city: str | None = None,
                   mode: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Search approved doctors by name, specialization, location, and consultation mode."""
    stmt = select(DoctorProfile).join(User).where(DoctorProfile.verification_status == VerificationStatus.approved, User.is_active.is_(True))
    if q:
        stmt = stmt.where(or_(User.full_name.ilike(f"%{q}%"), DoctorProfile.specialization.ilike(f"%{q}%"),
                              DoctorProfile.hospital.ilike(f"%{q}%")))
    if specialization:
        stmt = stmt.where(DoctorProfile.specialization.ilike(f"%{specialization}%"))
    if city:
        stmt = stmt.where(DoctorProfile.city.ilike(f"%{city}%"))
    if mode in ("online", "offline"):
        avail_doc_ids = select(DoctorAvailability.doctor_id).where(
            DoctorAvailability.is_active.is_(True),
            DoctorAvailability.mode.in_([mode, "both"]),
        )
        stmt = stmt.where(DoctorProfile.id.in_(avail_doc_ids))
    return [_out(d) for d in db.scalars(stmt.order_by(User.full_name)).all()]


@router.get("/doctor/profile", response_model=schemas.DoctorOut)
def my_profile(user: User = DoctorUser):
    return _out(_doc(user))


@router.put("/doctor/profile", response_model=schemas.DoctorOut)
def update_profile(data: schemas.DoctorProfileUpdate, user: User = DoctorUser, db: Session = Depends(get_db)):
    d = _doc(user)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(d, k, v)
    db.commit()
    db.refresh(d)
    return _out(d)


@router.get("/doctor/dashboard")
def dashboard(user: User = DoctorUser, db: Session = Depends(get_db)):
    d = _doc(user)
    count = lambda *c: db.scalar(select(func.count(Appointment.id)).where(Appointment.doctor_id == d.id, *c))
    return {"verification_status": d.verification_status.value, "verification_note": d.verification_note,
            "pending_requests": count(Appointment.status == "pending"), "upcoming": count(Appointment.status == "accepted"),
            "total_consultations": count(Appointment.status == "completed"),
            "patients_with_access": db.scalar(select(func.count(RecordConsent.id)).where(RecordConsent.doctor_id == d.id, RecordConsent.granted.is_(True)))}


@router.get("/doctor/patients")
def my_patients(user: User = DoctorUser, db: Session = Depends(get_db)):
    """Patients who have a booking or shared records with this doctor. Medical details need consent."""
    d = _doc(user)
    if d.verification_status != VerificationStatus.approved:
        raise HTTPException(403, "Your account is awaiting admin verification")
    appt_ids = {r for r in db.scalars(select(Appointment.patient_id).where(Appointment.doctor_id == d.id))}
    consent_ids = {r for r in db.scalars(select(RecordConsent.patient_id).where(RecordConsent.doctor_id == d.id, RecordConsent.granted.is_(True)))}
    ids = appt_ids | consent_ids
    out = []
    for p in (db.scalars(select(PatientProfile).where(PatientProfile.id.in_(ids))).all() if ids else []):
        c = db.scalar(select(RecordConsent).where(RecordConsent.patient_id == p.id, RecordConsent.doctor_id == d.id, RecordConsent.granted.is_(True)))
        out.append({"patient_id": p.id, "name": p.user.full_name, "city": p.city, "consent": bool(c),
                    "pregnancy": pregnancy_status(p) if c else None})
    return out


@router.get("/doctor/patients/{patient_id}")
def patient_detail(patient_id: int, user: User = DoctorUser, db: Session = Depends(get_db)):
    d = _doc(user)
    if d.verification_status != VerificationStatus.approved:
        raise HTTPException(403, "Your account is awaiting admin verification")
    consent = db.scalar(select(RecordConsent).where(RecordConsent.patient_id == patient_id, RecordConsent.doctor_id == d.id, RecordConsent.granted.is_(True)))
    if not consent:
        raise HTTPException(403, "The patient has not shared their records with you")
    p = db.get(PatientProfile, patient_id)
    if not p:
        raise HTTPException(404, "Patient not found")
    audit(db, user, "view_patient_record", "patient_profile", patient_id)
    db.commit()

    reports = db.scalars(
        select(MedicalReport).where(MedicalReport.patient_id == p.id, MedicalReport.shared_with_doctors.is_(True))
        .order_by(MedicalReport.id.desc()).limit(20)
    ).all()
    report_list = []
    for rep in reports:
        recs = db.scalars(select(ExtractedRecord).where(ExtractedRecord.report_id == rep.id)).all()
        report_list.append({
            "id": rep.id,
            "title": rep.title,
            "report_date": rep.report_date,
            "file_type": rep.file_type,
            "has_file": bool(rep.file_path),
            "ai_summary": rep.ai_summary,
            "comparison_note": rep.comparison_note,
            "values": [{"test_name": x.test_name, "value": x.value, "unit": x.unit, "reference_range": x.reference_range, "flagged": x.flagged} for x in recs],
        })

    alerts = db.scalars(
        select(HealthAlert).where(HealthAlert.patient_id == p.id).order_by(HealthAlert.id.desc()).limit(20)
    ).all()

    appts = db.scalars(
        select(Appointment).where(Appointment.patient_id == p.id, Appointment.doctor_id == d.id)
        .order_by(Appointment.scheduled_at.desc()).limit(20)
    ).all()
    consultations = [
        {
            "appointment_id": a.id,
            "scheduled_at": a.scheduled_at,
            "mode": a.mode,
            "status": a.status.value,
            "reason": a.reason,
            "notes": a.consultation.notes if a.consultation else None,
            "follow_up_instructions": a.consultation.follow_up_instructions if a.consultation else None,
            "follow_up_date": a.consultation.follow_up_date if a.consultation else None,
        }
        for a in appts
    ]

    np = db.scalars(select(NutritionPlan).where(NutritionPlan.patient_id == p.id).order_by(NutritionPlan.id.desc()).limit(1)).first()
    ep = db.scalars(select(ExercisePlan).where(ExercisePlan.patient_id == p.id).order_by(ExercisePlan.id.desc()).limit(1)).first()

    return {
        "patient_id": p.id,
        "name": p.user.full_name,
        "city": p.city,
        "blood_group": p.blood_group,
        "diet_preference": p.diet_preference,
        "allergies": p.allergies,
        "medical_history": p.medical_history,
        "pregnancy": pregnancy_status(p),
        "reports": report_list,
        "wearables": compute_wearable_metrics(db, p.id, days=14),
        "alerts": [{"id": a.id, "severity": a.severity, "message": a.message, "acknowledged": a.acknowledged, "created_at": a.created_at} for a in alerts],
        "consultations": consultations,
        "nutrition_plan": {"restrictions": np.restrictions, "water_goal_ml": np.water_goal_ml, "reviewed_by_clinician": np.reviewed_by_clinician} if np else None,
        "exercise_plan": {"daily_minutes_goal": ep.daily_minutes_goal, "restrictions": ep.restrictions, "approved_activities": ep.approved_activities, "approved_by_doctor": ep.approved_by_doctor} if ep else None,
    }


# ---- clinician review of AI/rule-generated alerts (only for patients who consented) ----
@router.get("/doctor/alerts")
def alerts(user: User = DoctorUser, db: Session = Depends(get_db)):
    from ..models import AIAssessment, AlertReview, HealthAlert
    d = _doc(user)
    if d.verification_status != VerificationStatus.approved:
        raise HTTPException(403, "Your account is awaiting admin verification")
    pids = list(db.scalars(select(RecordConsent.patient_id).where(RecordConsent.doctor_id == d.id, RecordConsent.granted.is_(True))))
    rows = db.scalars(select(HealthAlert).where(HealthAlert.patient_id.in_(pids)).order_by(HealthAlert.id.desc()).limit(100)).all() if pids else []
    out = []
    for a in rows:
        ai = db.scalar(select(AIAssessment).where(AIAssessment.alert_id == a.id))
        rv = db.scalar(select(AlertReview).where(AlertReview.alert_id == a.id).order_by(AlertReview.id.desc()))
        p = db.get(PatientProfile, a.patient_id)
        out.append({"id": a.id, "patient_id": a.patient_id, "patient_name": p.user.full_name, "severity": a.severity, "message": a.message,
                    "created_at": a.created_at, "ai_note": (ai.content or {}).get("clinician_note") if ai else None,
                    "review": {"status": rv.status, "note": rv.note} if rv else None})
    audit(db, user, "view_alerts", "health_alert")
    db.commit()
    return out


@router.post("/doctor/alerts/{alert_id}/review")
def review_alert(alert_id: int, status: str, note: str | None = None, user: User = DoctorUser, db: Session = Depends(get_db)):
    from ..models import AlertReview, HealthAlert, Notification
    if status not in ("confirmed", "dismissed", "needs_followup"):
        raise HTTPException(422, "status must be confirmed, dismissed or needs_followup")
    d = _doc(user)
    a = db.get(HealthAlert, alert_id)
    consent = a and db.scalar(select(RecordConsent).where(RecordConsent.patient_id == a.patient_id, RecordConsent.doctor_id == d.id, RecordConsent.granted.is_(True)))
    if not a or not consent:
        raise HTTPException(404, "Alert not found")
    db.add(AlertReview(alert_id=a.id, doctor_id=d.id, status=status, note=(note or "")[:1000] or None))
    a.acknowledged = True
    p = db.get(PatientProfile, a.patient_id)
    db.add(Notification(user_id=p.user_id, title="Your doctor reviewed a health alert", body=f"Outcome: {status.replace('_', ' ')}" + (f". Note: {note[:300]}" if note else "")))
    audit(db, user, "review_alert", "health_alert", a.id)
    db.commit()
    return {"id": a.id, "status": status}
