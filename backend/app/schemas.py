from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterPatient(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=2, max_length=150)
    phone: str | None = None
    last_menstrual_period: date | None = None


class RegisterDoctor(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=2, max_length=150)
    phone: str | None = None
    specialization: str
    qualifications: str
    license_number: str
    experience_years: int = Field(ge=0, le=70, default=0)
    hospital: str | None = None
    city: str | None = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class GoogleAuthIn(BaseModel):
    access_token: str | None = None
    id_token: str | None = None
    role: Literal["patient", "doctor", "admin"] = "patient"


class UserOut(ORM):
    id: int
    email: EmailStr
    full_name: str
    phone: str | None
    role: str
    preferred_language: str
    is_demo: bool


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class PatientProfileIn(BaseModel):
    date_of_birth: date | None = None
    blood_group: str | None = None
    city: str | None = None
    last_menstrual_period: date | None = None
    delivery_date: date | None = None
    diet_preference: Literal["veg", "non-veg"] | None = None
    allergies: str | None = None
    medical_history: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None


class PatientProfileOut(ORM, PatientProfileIn):
    id: int
    expected_due_date: date | None = None


class PregnancyStatus(BaseModel):
    stage: Literal["unknown", "pregnant", "postpartum"]
    week: int | None = None
    trimester: int | None = None
    days_to_due: int | None = None
    progress_pct: int | None = None
    postpartum_weeks: int | None = None
    milestone: str | None = None


class DoctorProfileUpdate(BaseModel):
    specialization: str | None = None
    qualifications: str | None = None
    hospital: str | None = None
    city: str | None = None
    bio: str | None = None
    consultation_fee: float | None = Field(default=None, ge=0)


class DoctorOut(ORM):
    id: int
    full_name: str
    specialization: str
    qualifications: str
    experience_years: int
    hospital: str | None
    city: str | None
    bio: str | None
    consultation_fee: float
    verification_status: str


class NotificationOut(ORM):
    id: int
    title: str
    body: str | None
    is_read: bool
    created_at: datetime


class VerifyDoctorIn(BaseModel):
    approve: bool
    note: str | None = None


class ContentIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    body: str
    category: str = "general"
    published: bool = True


class ContentOut(ORM, ContentIn):
    id: int


class ActiveIn(BaseModel):
    is_active: bool


class AvailabilityIn(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time
    slot_minutes: int = Field(default=30, ge=15, le=120)
    mode: Literal["online", "offline", "both"] = "both"
    is_active: bool = True


class AvailabilityOut(ORM, AvailabilityIn):
    id: int
    doctor_id: int


class AppointmentBookIn(BaseModel):
    doctor_id: int
    scheduled_at: datetime
    mode: Literal["online", "offline"] = "online"
    reason: str | None = Field(default=None, max_length=1000)
    grant_consent: bool = False


class AppointmentRescheduleIn(BaseModel):
    scheduled_at: datetime
    mode: Literal["online", "offline"] | None = None


class AppointmentCancelIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class DoctorRespondIn(BaseModel):
    status: Literal["accepted", "rejected"]
    note: str | None = Field(default=None, max_length=500)


class ConsultationCompleteIn(BaseModel):
    notes: str = Field(min_length=2, max_length=4000)
    follow_up_instructions: str | None = Field(default=None, max_length=2000)
    follow_up_date: date | None = None
    follow_up_scheduled_at: datetime | None = None
    follow_up_mode: Literal["online", "offline"] = "online"


class ReminderIn(BaseModel):
    kind: str = Field(default="general", max_length=30)
    message: str = Field(min_length=2, max_length=255)
    remind_at: datetime


class FeedbackIn(BaseModel):
    category: Literal["feedback", "complaint", "bug"] = "feedback"
    subject: str = Field(min_length=2, max_length=200)
    message: str = Field(min_length=5, max_length=2000)


class ResolveComplaintIn(BaseModel):
    admin_note: str | None = Field(default=None, max_length=1000)
