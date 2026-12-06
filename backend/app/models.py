"""All MomSafe tables. Portable types so Postgres (prod) and SQLite (tests) both work."""
import enum
from datetime import date, datetime, time

from sqlalchemy import (JSON, Boolean, Date, DateTime, Enum, Float, ForeignKey, Index, Integer,
                        String, Text, Time, UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class Role(str, enum.Enum):
    patient = "patient"
    doctor = "doctor"
    admin = "admin"


class VerificationStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class ApptStatus(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    rejected = "rejected"
    cancelled = "cancelled"
    completed = "completed"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(150))
    phone: Mapped[str | None] = mapped_column(String(30))
    role: Mapped[Role] = mapped_column(Enum(Role), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)  # demo data flag
    preferred_language: Mapped[str] = mapped_column(String(5), default="en")

    patient_profile = relationship("PatientProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    doctor_profile = relationship("DoctorProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")


class PatientProfile(Base, TimestampMixin):
    __tablename__ = "patient_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    blood_group: Mapped[str | None] = mapped_column(String(5))
    city: Mapped[str | None] = mapped_column(String(100))
    last_menstrual_period: Mapped[date | None] = mapped_column(Date)
    expected_due_date: Mapped[date | None] = mapped_column(Date)
    delivery_date: Mapped[date | None] = mapped_column(Date)  # set => postpartum
    diet_preference: Mapped[str | None] = mapped_column(String(20))  # veg / non-veg
    allergies: Mapped[str | None] = mapped_column(Text)
    medical_history: Mapped[str | None] = mapped_column(Text)
    emergency_contact_name: Mapped[str | None] = mapped_column(String(150))
    emergency_contact_phone: Mapped[str | None] = mapped_column(String(30))
    user = relationship("User", back_populates="patient_profile")


class DoctorProfile(Base, TimestampMixin):
    __tablename__ = "doctor_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    specialization: Mapped[str] = mapped_column(String(120), index=True)
    qualifications: Mapped[str] = mapped_column(String(255))
    license_number: Mapped[str] = mapped_column(String(80))
    experience_years: Mapped[int] = mapped_column(Integer, default=0)
    hospital: Mapped[str | None] = mapped_column(String(150))
    city: Mapped[str | None] = mapped_column(String(100), index=True)
    bio: Mapped[str | None] = mapped_column(Text)
    consultation_fee: Mapped[float] = mapped_column(Float, default=0)
    verification_status: Mapped[VerificationStatus] = mapped_column(Enum(VerificationStatus), default=VerificationStatus.pending, index=True)
    verification_note: Mapped[str | None] = mapped_column(Text)
    user = relationship("User", back_populates="doctor_profile")


class DoctorAvailability(Base, TimestampMixin):
    __tablename__ = "doctor_availability"
    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctor_profiles.id", ondelete="CASCADE"), index=True)
    weekday: Mapped[int] = mapped_column(Integer)  # 0=Mon
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    slot_minutes: Mapped[int] = mapped_column(Integer, default=30)
    mode: Mapped[str] = mapped_column(String(10), default="both")  # online/offline/both
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    doctor = relationship("DoctorProfile")


class Appointment(Base, TimestampMixin):
    __tablename__ = "appointments"
    __table_args__ = (UniqueConstraint("doctor_id", "scheduled_at", name="uq_doctor_slot"),
                      Index("ix_appt_patient", "patient_id", "scheduled_at"))
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"))
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctor_profiles.id", ondelete="CASCADE"), index=True)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    mode: Mapped[str] = mapped_column(String(10), default="online")
    status: Mapped[ApptStatus] = mapped_column(Enum(ApptStatus), default=ApptStatus.pending, index=True)
    reason: Mapped[str | None] = mapped_column(Text)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=30)
    cancellation_reason: Mapped[str | None] = mapped_column(Text)
    cancelled_by: Mapped[str | None] = mapped_column(String(20))
    follow_up_of_id: Mapped[int | None] = mapped_column(ForeignKey("appointments.id", ondelete="SET NULL"))
    patient = relationship("PatientProfile")
    doctor = relationship("DoctorProfile")
    consultation = relationship("Consultation", back_populates="appointment", uselist=False, cascade="all, delete-orphan")


class MedicalReport(Base, TimestampMixin):
    __tablename__ = "medical_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    file_path: Mapped[str | None] = mapped_column(String(500))
    file_type: Mapped[str | None] = mapped_column(String(20))
    file_size: Mapped[int | None] = mapped_column(Integer)
    mime_type: Mapped[str | None] = mapped_column(String(80))
    report_date: Mapped[date | None] = mapped_column(Date)
    language: Mapped[str] = mapped_column(String(5), default="en")
    ocr_text: Mapped[str | None] = mapped_column(Text)
    ai_summary: Mapped[str | None] = mapped_column(Text)
    terminology: Mapped[list | None] = mapped_column(JSON)
    comparison_note: Mapped[str | None] = mapped_column(Text)
    shared_with_doctors: Mapped[bool] = mapped_column(Boolean, default=False)
    records = relationship("ExtractedRecord", cascade="all, delete-orphan")


class ExtractedRecord(Base, TimestampMixin):
    __tablename__ = "extracted_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("medical_reports.id", ondelete="CASCADE"), index=True)
    test_name: Mapped[str] = mapped_column(String(150))
    value: Mapped[str] = mapped_column(String(80))
    unit: Mapped[str | None] = mapped_column(String(30))
    reference_range: Mapped[str | None] = mapped_column(String(80))
    flagged: Mapped[bool] = mapped_column(Boolean, default=False)


class HealthMetric(Base, TimestampMixin):
    __tablename__ = "health_metrics"
    __table_args__ = (Index("ix_metric_patient_type_time", "patient_id", "metric_type", "recorded_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"))
    metric_type: Mapped[str] = mapped_column(String(40))  # bp_systolic, weight, steps, ...
    value: Mapped[float] = mapped_column(Float)
    unit: Mapped[str | None] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(20), default="manual")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str | None] = mapped_column(String(255))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WearableConnection(Base, TimestampMixin):
    __tablename__ = "wearable_connections"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(30))  # health_connect, healthkit, fitbit
    device_name: Mapped[str | None] = mapped_column(String(120))
    consent_given: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="disconnected")
    is_demo_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    permissions: Mapped[list | None] = mapped_column(JSON)
    companion_token: Mapped[str | None] = mapped_column(String(120))
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NutritionPlan(Base, TimestampMixin):
    __tablename__ = "nutrition_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True)
    created_by_doctor_id: Mapped[int | None] = mapped_column(ForeignKey("doctor_profiles.id", ondelete="SET NULL"))
    plan: Mapped[dict | None] = mapped_column(JSON)
    restrictions: Mapped[str | None] = mapped_column(Text)
    trimester: Mapped[int | None] = mapped_column(Integer)
    diet_preference: Mapped[str | None] = mapped_column(String(20))
    water_goal_ml: Mapped[int] = mapped_column(Integer, default=2500)
    language: Mapped[str] = mapped_column(String(5), default="en")
    reviewed_by_clinician: Mapped[bool] = mapped_column(Boolean, default=False)


class FoodLog(Base, TimestampMixin):
    __tablename__ = "food_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True)
    meal_type: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(String(255))
    calories: Mapped[float | None] = mapped_column(Float)
    protein_g: Mapped[float | None] = mapped_column(Float)
    water_ml: Mapped[int | None] = mapped_column(Integer)
    logged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ExercisePlan(Base, TimestampMixin):
    __tablename__ = "exercise_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True)
    created_by_doctor_id: Mapped[int | None] = mapped_column(ForeignKey("doctor_profiles.id", ondelete="SET NULL"))
    daily_minutes_goal: Mapped[int] = mapped_column(Integer, default=20)
    restrictions: Mapped[str | None] = mapped_column(Text)
    approved_activities: Mapped[list | None] = mapped_column(JSON)
    trimester: Mapped[int | None] = mapped_column(Integer)
    plan: Mapped[dict | None] = mapped_column(JSON)
    approved_by_doctor: Mapped[bool] = mapped_column(Boolean, default=False)


class ExerciseLog(Base, TimestampMixin):
    __tablename__ = "exercise_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True)
    activity_type: Mapped[str] = mapped_column(String(40))  # walking, prenatal_yoga, stretching, breathing, relaxation
    title: Mapped[str] = mapped_column(String(150))
    duration_minutes: Mapped[int] = mapped_column(Integer, default=15)
    intensity: Mapped[str] = mapped_column(String(20), default="light")
    notes: Mapped[str | None] = mapped_column(Text)
    logged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Symptom(Base, TimestampMixin):
    __tablename__ = "symptoms"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    severity: Mapped[int] = mapped_column(Integer, default=1)  # 1-5
    notes: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class HealthAlert(Base, TimestampMixin):
    __tablename__ = "health_alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True)
    severity: Mapped[str] = mapped_column(String(10), default="info")
    message: Mapped[str] = mapped_column(Text)
    rule_id: Mapped[str | None] = mapped_column(String(60))
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)


class Consultation(Base, TimestampMixin):
    __tablename__ = "consultations"
    id: Mapped[int] = mapped_column(primary_key=True)
    appointment_id: Mapped[int] = mapped_column(ForeignKey("appointments.id", ondelete="CASCADE"), unique=True)
    notes: Mapped[str | None] = mapped_column(Text)
    follow_up_instructions: Mapped[str | None] = mapped_column(Text)
    follow_up_date: Mapped[date | None] = mapped_column(Date)
    appointment = relationship("Appointment", back_populates="consultation")


class Reminder(Base, TimestampMixin):
    __tablename__ = "reminders"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    message: Mapped[str] = mapped_column(String(255))
    remind_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent: Mapped[bool] = mapped_column(Boolean, default=False)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)


class Notification(Base, TimestampMixin):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(150))
    body: Mapped[str | None] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)


class PostpartumRecord(Base, TimestampMixin):
    __tablename__ = "postpartum_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True)
    mood_score: Mapped[int | None] = mapped_column(Integer)
    pain_level: Mapped[int | None] = mapped_column(Integer)
    sleep_hours: Mapped[float | None] = mapped_column(Float)
    bleeding_level: Mapped[str | None] = mapped_column(String(20))
    feeding_sessions: Mapped[int | None] = mapped_column(Integer)
    hydration_ml: Mapped[int | None] = mapped_column(Integer)
    activity_minutes: Mapped[int | None] = mapped_column(Integer)
    energy_level: Mapped[int | None] = mapped_column(Integer)
    breastfeeding_notes: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_on: Mapped[date] = mapped_column(Date, default=date.today)


# ---- supporting tables (security, consent, admin) ----
class RecordConsent(Base, TimestampMixin):
    __tablename__ = "record_consents"
    __table_args__ = (UniqueConstraint("patient_id", "doctor_id", name="uq_consent"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"))
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctor_profiles.id", ondelete="CASCADE"))
    granted: Mapped[bool] = mapped_column(Boolean, default=True)
    doctor = relationship("DoctorProfile")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(80))
    resource: Mapped[str] = mapped_column(String(80))
    resource_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class EducationalContent(Base, TimestampMixin):
    __tablename__ = "educational_content"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(50), default="general")
    published: Mapped[bool] = mapped_column(Boolean, default=True)


class Complaint(Base, TimestampMixin):
    __tablename__ = "complaints"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    category: Mapped[str] = mapped_column(String(30), default="feedback")
    subject: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open")
    admin_note: Mapped[str | None] = mapped_column(Text)
    user = relationship("User")


class AIAssessment(Base, TimestampMixin):
    """Gemini's secondary assessment attached to a rule-triggered alert (advisory only)."""
    __tablename__ = "ai_assessments"
    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("health_alerts.id", ondelete="CASCADE"), unique=True)
    content: Mapped[dict | None] = mapped_column(JSON)
    model: Mapped[str | None] = mapped_column(String(60))


class AlertReview(Base, TimestampMixin):
    """A clinician's review of a health alert."""
    __tablename__ = "alert_reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("health_alerts.id", ondelete="CASCADE"), index=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctor_profiles.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20))  # confirmed / dismissed / needs_followup
    note: Mapped[str | None] = mapped_column(Text)


class MedicineReminder(Base, TimestampMixin):
    """Patient-configured medicine/supplement schedule reminders."""
    __tablename__ = "medicine_reminders"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True)
    medicine_name: Mapped[str] = mapped_column(String(120))
    dosage: Mapped[str | None] = mapped_column(String(80))
    reminder_time: Mapped[str] = mapped_column(String(5))  # HH:MM 24-hour format
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
