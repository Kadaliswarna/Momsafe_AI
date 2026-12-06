from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import schemas
from ..database import get_db
from ..models import (Appointment, ApptStatus, Complaint, Consultation, DoctorProfile, EducationalContent,
                      ExerciseLog, HealthAlert, HealthMetric, MedicalReport, Notification, PatientProfile,
                      RecordConsent, Reminder, Role, User, VerificationStatus)
from ..pregnancy import MILESTONES, compute_due_date, pregnancy_status
from ..security import audit, current_user, require_roles

router = APIRouter(prefix="/api/patient", tags=["patient"])
PatientUser = Depends(require_roles(Role.patient))

PRENATAL_TESTS = [
    {"week": 8, "title": "First prenatal check & dating ultrasound", "window": "Weeks 8–12", "note": "Confirms gestational age, baseline blood pressure, hemoglobin, blood group & urine screening."},
    {"week": 12, "title": "NT / First-trimester screening", "window": "Weeks 11–13", "note": "Optional nuchal translucency scan & blood work as advised by your doctor."},
    {"week": 20, "title": "Mid-trimester anatomy (TIFFA) scan", "window": "Weeks 18–22", "note": "Detailed ultrasound checking baby's growth, placenta position, and anatomy."},
    {"week": 24, "title": "Gestational diabetes (OGTT) screening", "window": "Weeks 24–28", "note": "Oral glucose tolerance test and repeat hemoglobin / iron check."},
    {"week": 28, "title": "Tdap vaccination & third-trimester labs", "window": "Weeks 27–32", "note": "Recommended Tdap booster (if due) and growth check."},
    {"week": 36, "title": "Weekly check-ups & birth plan review", "window": "Weeks 36–40", "note": "Regular blood pressure, baby position, and hospital readiness review."},
]


def _profile(user: User) -> PatientProfile:
    if not user.patient_profile:
        raise HTTPException(404, "Patient profile not found")
    return user.patient_profile


@router.get("/profile", response_model=schemas.PatientProfileOut)
def get_profile(user: User = PatientUser):
    return _profile(user)


@router.put("/profile", response_model=schemas.PatientProfileOut)
def update_profile(data: schemas.PatientProfileIn, user: User = PatientUser, db: Session = Depends(get_db)):
    p = _profile(user)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    if p.last_menstrual_period:
        p.expected_due_date = compute_due_date(p.last_menstrual_period)
    db.commit()
    db.refresh(p)
    return p


@router.get("/pregnancy", response_model=schemas.PregnancyStatus)
def pregnancy(user: User = PatientUser):
    return pregnancy_status(_profile(user))


@router.get("/dashboard")
def dashboard(user: User = PatientUser, db: Session = Depends(get_db)):
    p = _profile(user)
    upcoming = db.scalars(select(Appointment).where(Appointment.patient_id == p.id, Appointment.status.in_([ApptStatus.pending, ApptStatus.accepted]))
                          .order_by(Appointment.scheduled_at).limit(5)).all()
    today_start = datetime.combine(date.today(), time.min)
    today_water = db.scalar(select(func.sum(HealthMetric.value)).where(
        HealthMetric.patient_id == p.id, HealthMetric.metric_type == "water_ml", HealthMetric.recorded_at >= today_start
    )) or 0
    today_steps = db.scalar(select(func.sum(HealthMetric.value)).where(
        HealthMetric.patient_id == p.id, HealthMetric.metric_type == "steps", HealthMetric.recorded_at >= today_start
    )) or 0
    today_ex = db.scalar(select(func.sum(ExerciseLog.duration_minutes)).where(
        ExerciseLog.patient_id == p.id, ExerciseLog.logged_at >= today_start
    )) or 0
    unread_notif = db.scalar(select(func.count(Notification.id)).where(
        Notification.user_id == user.id, Notification.is_read.is_(False)
    )) or 0
    return {
        "pregnancy": pregnancy_status(p),
        "upcoming_appointments": [
            {
                "id": a.id,
                "doctor_name": a.doctor.user.full_name if a.doctor and a.doctor.user else "Doctor",
                "specialization": a.doctor.specialization if a.doctor else None,
                "scheduled_at": a.scheduled_at,
                "mode": a.mode,
                "status": a.status.value,
            }
            for a in upcoming
        ],
        "report_count": db.scalar(select(func.count(MedicalReport.id)).where(MedicalReport.patient_id == p.id)),
        "open_alerts": db.scalar(select(func.count(HealthAlert.id)).where(HealthAlert.patient_id == p.id, HealthAlert.acknowledged.is_(False))),
        "today_water_ml": int(today_water),
        "today_steps": int(today_steps),
        "today_exercise_minutes": int(today_ex),
        "unread_notifications": unread_notif,
        "profile_complete": all([p.date_of_birth, p.blood_group, p.city, p.emergency_contact_phone]),
    }


@router.get("/tracker")
def pregnancy_tracker(user: User = PatientUser, db: Session = Depends(get_db)):
    p = _profile(user)
    st = pregnancy_status(p)
    cur_week = st.week if st.week is not None else -1

    milestones = [
        {
            "week": w,
            "title": label,
            "estimated_date": (p.last_menstrual_period + timedelta(weeks=w)).isoformat() if p.last_menstrual_period else None,
            "status": "completed" if cur_week > w else ("current" if cur_week == w else "upcoming"),
        }
        for w, label in MILESTONES
    ]

    test_reminders = [
        {
            **t,
            "estimated_date": (p.last_menstrual_period + timedelta(weeks=t["week"])).isoformat() if p.last_menstrual_period else None,
            "status": "completed" if cur_week > t["week"] + 2 else ("due_soon" if cur_week >= t["week"] - 2 else "upcoming"),
        }
        for t in PRENATAL_TESTS
    ]

    appts = db.scalars(select(Appointment).where(Appointment.patient_id == p.id).order_by(Appointment.scheduled_at.asc())).all()
    reports = db.scalars(select(MedicalReport).where(MedicalReport.patient_id == p.id).order_by(MedicalReport.report_date.desc(), MedicalReport.id.desc())).all()
    reminders = db.scalars(select(Reminder).where(Reminder.user_id == user.id).order_by(Reminder.remind_at.asc())).all()

    follow_ups = []
    for a in appts:
        if a.consultation and (a.consultation.follow_up_instructions or a.consultation.follow_up_date):
            follow_ups.append({
                "appointment_id": a.id,
                "doctor_name": a.doctor.user.full_name if a.doctor and a.doctor.user else "Doctor",
                "instructions": a.consultation.follow_up_instructions,
                "follow_up_date": a.consultation.follow_up_date,
                "visit_date": a.scheduled_at,
            })

    return {
        "pregnancy": st,
        "last_menstrual_period": p.last_menstrual_period,
        "expected_due_date": p.expected_due_date,
        "delivery_date": p.delivery_date,
        "milestones": milestones,
        "test_reminders": test_reminders,
        "appointments": [
            {
                "id": a.id,
                "doctor_name": a.doctor.user.full_name if a.doctor and a.doctor.user else "Doctor",
                "specialization": a.doctor.specialization if a.doctor else None,
                "scheduled_at": a.scheduled_at,
                "mode": a.mode,
                "status": a.status.value,
                "reason": a.reason,
            }
            for a in appts
        ],
        "reports": [
            {
                "id": r.id,
                "title": r.title,
                "report_date": r.report_date,
                "created_at": r.created_at,
                "file_type": r.file_type,
                "shared_with_doctors": r.shared_with_doctors,
            }
            for r in reports
        ],
        "follow_ups": follow_ups,
        "reminders": [
            {"id": r.id, "kind": r.kind, "message": r.message, "remind_at": r.remind_at, "completed": r.completed}
            for r in reminders
        ],
    }


@router.get("/reminders")
def list_reminders(user: User = PatientUser, db: Session = Depends(get_db)):
    rows = db.scalars(select(Reminder).where(Reminder.user_id == user.id).order_by(Reminder.remind_at.asc())).all()
    return [{"id": r.id, "kind": r.kind, "message": r.message, "remind_at": r.remind_at, "completed": r.completed} for r in rows]


@router.post("/reminders", status_code=201)
def create_reminder(data: schemas.ReminderIn, user: User = PatientUser, db: Session = Depends(get_db)):
    rem = Reminder(user_id=user.id, kind=data.kind, message=data.message, remind_at=data.remind_at.replace(tzinfo=None))
    db.add(rem)
    db.commit()
    db.refresh(rem)
    return {"id": rem.id, "kind": rem.kind, "message": rem.message, "remind_at": rem.remind_at, "completed": rem.completed}


@router.patch("/reminders/{reminder_id}")
def toggle_reminder(reminder_id: int, completed: bool = True, user: User = PatientUser, db: Session = Depends(get_db)):
    rem = db.get(Reminder, reminder_id)
    if not rem or rem.user_id != user.id:
        raise HTTPException(404, "Reminder not found")
    rem.completed = completed
    db.commit()
    return {"id": rem.id, "completed": rem.completed}


@router.delete("/reminders/{reminder_id}", status_code=204)
def delete_reminder(reminder_id: int, user: User = PatientUser, db: Session = Depends(get_db)):
    rem = db.get(Reminder, reminder_id)
    if not rem or rem.user_id != user.id:
        raise HTTPException(404, "Reminder not found")
    db.delete(rem)
    db.commit()


@router.post("/feedback", status_code=201)
def submit_feedback(data: schemas.FeedbackIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = Complaint(user_id=user.id, category=data.category, subject=data.subject, message=data.message)
    db.add(c)
    audit(db, user, "submit_feedback", "complaint")
    db.commit()
    db.refresh(c)
    return {"id": c.id, "category": c.category, "subject": c.subject, "status": c.status, "created_at": c.created_at}


@router.get("/feedback")
def my_feedback(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Complaint).where(Complaint.user_id == user.id).order_by(Complaint.id.desc())).all()
    return [
        {"id": c.id, "category": c.category, "subject": c.subject, "message": c.message,
         "status": c.status, "admin_note": c.admin_note, "created_at": c.created_at}
        for c in rows
    ]


@router.get("/content", response_model=list[schemas.ContentOut])
def content(user: User = PatientUser, db: Session = Depends(get_db)):
    return db.scalars(select(EducationalContent).where(EducationalContent.published.is_(True)).order_by(EducationalContent.id.desc())).all()


@router.get("/consents")
def list_consents(user: User = PatientUser, db: Session = Depends(get_db)):
    p = _profile(user)
    rows = db.execute(select(RecordConsent, User.full_name).join(DoctorProfile, DoctorProfile.id == RecordConsent.doctor_id)
                      .join(User, User.id == DoctorProfile.user_id).where(RecordConsent.patient_id == p.id)).all()
    return [{"doctor_id": c.doctor_id, "doctor_name": n, "granted": c.granted} for c, n in rows]


@router.put("/consents/{doctor_id}")
def set_consent(doctor_id: int, granted: bool, user: User = PatientUser, db: Session = Depends(get_db)):
    p = _profile(user)
    doc = db.get(DoctorProfile, doctor_id)
    if not doc or doc.verification_status != VerificationStatus.approved:
        raise HTTPException(404, "Doctor not found")
    c = db.scalar(select(RecordConsent).where(RecordConsent.patient_id == p.id, RecordConsent.doctor_id == doctor_id))
    if c:
        c.granted = granted
    else:
        db.add(RecordConsent(patient_id=p.id, doctor_id=doctor_id, granted=granted))
    audit(db, user, "consent_granted" if granted else "consent_revoked", "doctor_profile", doctor_id)
    db.commit()
    return {"doctor_id": doctor_id, "granted": granted}
