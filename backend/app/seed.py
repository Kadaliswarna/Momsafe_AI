"""Bootstrap admin + clearly flagged DEMO data (users.is_demo = true). Run: python -m app.seed"""
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .database import SessionLocal, engine
from .migrate import ensure_schema
from .models import (Appointment, ApptStatus, DoctorAvailability, DoctorProfile, EducationalContent, MedicalReport,
                     PatientProfile, RecordConsent, Role, User, VerificationStatus)
from .pregnancy import compute_due_date
from .routers.ai import DEMO_REPORT_TITLE, create_demo_sample_report
from .security import hash_password


def ensure_admin(db: Session):
    if not db.scalar(select(User).where(User.email == settings.admin_email)):
        db.add(User(email=settings.admin_email, password_hash=hash_password(settings.admin_password), full_name="Platform Admin", role=Role.admin))
        db.commit()


def _ensure_patient(db: Session, email: str, full_name: str, city: str, blood_group: str,
                    weeks_pregnant: int | None, diet: str, delivery_days_ago: int | None = None):
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        lmp = date.today() - timedelta(weeks=weeks_pregnant) if weeks_pregnant else None
        delivery = date.today() - timedelta(days=delivery_days_ago) if delivery_days_ago is not None else None
        user = User(email=email, password_hash=hash_password("Demo@12345"), full_name=full_name, role=Role.patient, is_demo=True)
        user.patient_profile = PatientProfile(
            city=city,
            blood_group=blood_group,
            last_menstrual_period=lmp,
            expected_due_date=compute_due_date(lmp) if lmp else None,
            delivery_date=delivery,
            diet_preference=diet,
        )
        db.add(user)
        db.flush()
    return user


def _ensure_doctor(db: Session, email: str, full_name: str, spec: str, quals: str, lic: str,
                   exp: int, city: str, hospital: str, fee: int, status: VerificationStatus):
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        user = User(email=email, password_hash=hash_password("Demo@12345"), full_name=full_name, role=Role.doctor, is_demo=True)
        user.doctor_profile = DoctorProfile(
            specialization=spec,
            qualifications=quals,
            license_number=lic,
            experience_years=exp,
            city=city,
            hospital=hospital,
            consultation_fee=fee,
            verification_status=status,
        )
        db.add(user)
        db.flush()
    doc = user.doctor_profile
    if doc and status == VerificationStatus.approved and not db.scalar(select(DoctorAvailability).where(DoctorAvailability.doctor_id == doc.id)):
        for wd in range(0, 6):  # Mon-Sat
            db.add(DoctorAvailability(doctor_id=doc.id, weekday=wd, start_time=time(9, 0), end_time=time(13, 0), slot_minutes=30, mode="both"))
            db.add(DoctorAvailability(doctor_id=doc.id, weekday=wd, start_time=time(16, 0), end_time=time(19, 0), slot_minutes=30, mode="online"))
    return doc


def seed_demo(db: Session):
    # Demo customers (patients)
    p0 = _ensure_patient(db, "demo.patient@momsafe.demo", "Demo Patient (sample data)", "Hyderabad", "O+", 18, "veg")
    p1 = _ensure_patient(db, "customer1@momsafe.demo", "Priya Nair (Demo Customer)", "Hyderabad", "O+", 24, "veg")
    p2 = _ensure_patient(db, "customer2@momsafe.demo", "Meera Patel (Demo Customer)", "Bengaluru", "A+", 34, "non-veg")
    _ensure_patient(db, "customer3@momsafe.demo", "Lakshmi Devi (Demo Postpartum)", "Visakhapatnam", "B+", None, "veg", delivery_days_ago=18)

    # Demo doctors
    d_main = _ensure_doctor(db, "demo.doctor@momsafe.demo", "Dr. Demo Sharma (sample)", "Obstetrics & Gynaecology",
                            "MBBS, MD (demo)", "DEMO-0000", 10, "Hyderabad", "Demo Hospital", 600, VerificationStatus.approved)
    _ensure_doctor(db, "demo.doctor2@momsafe.demo", "Dr. Demo Reddy (sample)", "Obstetrics & Gynaecology",
                   "MBBS, MD (demo)", "DEMO-0001", 8, "Visakhapatnam", "Demo Hospital", 500, VerificationStatus.pending)
    _ensure_doctor(db, "doctor1@momsafe.demo", "Dr. Kavitha Rao (Demo)", "Obstetrics & Gynaecology",
                   "MBBS, MD (OBG)", "DEMO-1001", 12, "Bengaluru", "Apollo Cradle Demo", 700, VerificationStatus.approved)
    _ensure_doctor(db, "doctor2@momsafe.demo", "Dr. Arjun Verma (Demo)", "Maternal-Fetal Medicine",
                   "MBBS, DM (Maternal Health)", "DEMO-1002", 15, "Hyderabad", "Rainbow Care Demo", 850, VerificationStatus.approved)
    _ensure_doctor(db, "doctor3@momsafe.demo", "Dr. Sneha Iyer (Demo)", "Lactation & Postpartum Care",
                   "MBBS, DGO", "DEMO-1003", 9, "Visakhapatnam", "Motherhood Clinic Demo", 550, VerificationStatus.approved)

    if not db.scalar(select(EducationalContent)):
        db.add(EducationalContent(title="Eating well in the second trimester", category="nutrition",
                                  body="General educational content (demo). Always follow your doctor's dietary advice."))
        db.add(EducationalContent(title="Gentle movement during pregnancy", category="exercise",
                                  body="Walking and guided breathing can support mood and circulation when cleared by your doctor."))
        db.add(EducationalContent(title="Postpartum recovery & breastfeeding basics", category="postpartum",
                                  body="Rest, hydration, and regular postnatal check-ups help support recovery after delivery."))

    # Sample appointments & consents for demo doctor dashboard if none exist yet
    if d_main and not db.scalar(select(Appointment).where(Appointment.doctor_id == d_main.id)):
        next_day = date.today() + timedelta(days=1)
        while next_day.weekday() == 6:  # skip Sunday
            next_day += timedelta(days=1)
        slot1 = datetime.combine(next_day, time(10, 0))
        slot2 = datetime.combine(next_day, time(11, 0))
        if p1.patient_profile:
            db.add(Appointment(patient_id=p1.patient_profile.id, doctor_id=d_main.id, scheduled_at=slot1,
                               mode="online", status=ApptStatus.pending, reason="24-week routine prenatal review", duration_minutes=30))
        if p2.patient_profile:
            db.add(Appointment(patient_id=p2.patient_profile.id, doctor_id=d_main.id, scheduled_at=slot2,
                               mode="offline", status=ApptStatus.accepted, reason="Third trimester check-up", duration_minutes=30))
            db.add(RecordConsent(patient_id=p2.patient_profile.id, doctor_id=d_main.id, granted=True))

    # Sample medical report for demo patients
    for pat_user in (p0, p1):
        if pat_user.patient_profile and not db.scalar(
            select(MedicalReport.id).where(
                MedicalReport.patient_id == pat_user.patient_profile.id,
                MedicalReport.title == DEMO_REPORT_TITLE,
            )
        ):
            create_demo_sample_report(db, pat_user.patient_profile.id)

    db.commit()


if __name__ == "__main__":
    ensure_schema(engine)
    with SessionLocal() as db:
        ensure_admin(db)
        seed_demo(db)
    print("Seeded admin + demo data")
