from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import schemas
from ..database import get_db
from ..models import (Appointment, ApptStatus, AuditLog, Complaint, DoctorProfile, EducationalContent, HealthAlert,
                      MedicalReport, Notification, Role, User, VerificationStatus, WearableConnection)
from ..security import audit, require_roles

router = APIRouter(prefix="/api/admin", tags=["admin"])
AdminUser = Depends(require_roles(Role.admin))


@router.get("/dashboard")
def dashboard(user: User = AdminUser, db: Session = Depends(get_db)):
    n = lambda stmt: db.scalar(stmt) or 0
    appt_by_status = {
        s.value: n(select(func.count(Appointment.id)).where(Appointment.status == s))
        for s in ApptStatus
    }
    return {
        "patients": n(select(func.count(User.id)).where(User.role == Role.patient)),
        "doctors": n(select(func.count(User.id)).where(User.role == Role.doctor)),
        "approved_doctors": n(select(func.count(DoctorProfile.id)).where(DoctorProfile.verification_status == VerificationStatus.approved)),
        "pending_doctors": n(select(func.count(DoctorProfile.id)).where(DoctorProfile.verification_status == VerificationStatus.pending)),
        "appointments": n(select(func.count(Appointment.id))),
        "appointments_by_status": appt_by_status,
        "reports_count": n(select(func.count(MedicalReport.id))),
        "open_alerts": n(select(func.count(HealthAlert.id)).where(HealthAlert.acknowledged.is_(False))),
        "wearables_connected": n(select(func.count(WearableConnection.id)).where(WearableConnection.status == "connected")),
        "open_complaints": n(select(func.count(Complaint.id)).where(Complaint.status == "open")),
    }


@router.get("/users")
def users(role: Role | None = None, user: User = AdminUser, db: Session = Depends(get_db)):
    stmt = select(User).order_by(User.id.desc())
    if role:
        stmt = stmt.where(User.role == role)
    return [{"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role.value, "is_active": u.is_active, "is_demo": u.is_demo,
             "created_at": u.created_at} for u in db.scalars(stmt).all()]


@router.put("/users/{user_id}/active")
def set_active(user_id: int, data: schemas.ActiveIn, admin: User = AdminUser, db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == admin.id:
        raise HTTPException(400, "You cannot deactivate your own account")
    u.is_active = data.is_active
    audit(db, admin, "activate_user" if data.is_active else "deactivate_user", "user", u.id)
    db.commit()
    return {"id": u.id, "is_active": u.is_active}


@router.get("/doctors")
def doctors(status: VerificationStatus | None = None, user: User = AdminUser, db: Session = Depends(get_db)):
    stmt = select(DoctorProfile).order_by(DoctorProfile.id.desc())
    if status:
        stmt = stmt.where(DoctorProfile.verification_status == status)
    return [{"id": d.id, "full_name": d.user.full_name, "email": d.user.email, "specialization": d.specialization,
             "qualifications": d.qualifications, "license_number": d.license_number, "experience_years": d.experience_years,
             "hospital": d.hospital, "city": d.city, "verification_status": d.verification_status.value,
             "verification_note": d.verification_note} for d in db.scalars(stmt).all()]


@router.put("/doctors/{doctor_id}/verify")
def verify(doctor_id: int, data: schemas.VerifyDoctorIn, admin: User = AdminUser, db: Session = Depends(get_db)):
    d = db.get(DoctorProfile, doctor_id)
    if not d:
        raise HTTPException(404, "Doctor not found")
    d.verification_status = VerificationStatus.approved if data.approve else VerificationStatus.rejected
    d.verification_note = data.note
    db.add(Notification(user_id=d.user_id, title="Verification " + ("approved" if data.approve else "rejected"),
                        body=data.note or ("You can now receive bookings." if data.approve else "Please contact support.")))
    audit(db, admin, "verify_doctor" if data.approve else "reject_doctor", "doctor_profile", d.id)
    db.commit()
    return {"id": d.id, "verification_status": d.verification_status.value}


@router.get("/appointments")
def appointments(status_filter: ApptStatus | None = None, user: User = AdminUser, db: Session = Depends(get_db)):
    stmt = select(Appointment).order_by(Appointment.scheduled_at.desc()).limit(200)
    if status_filter:
        stmt = stmt.where(Appointment.status == status_filter)
    rows = db.scalars(stmt).all()
    return [
        {
            "id": a.id,
            "patient_id": a.patient_id,
            "patient_name": a.patient.user.full_name if a.patient and a.patient.user else f"Patient #{a.patient_id}",
            "doctor_id": a.doctor_id,
            "doctor_name": a.doctor.user.full_name if a.doctor and a.doctor.user else f"Doctor #{a.doctor_id}",
            "specialization": a.doctor.specialization if a.doctor else None,
            "scheduled_at": a.scheduled_at,
            "mode": a.mode,
            "status": a.status.value,
            "reason": a.reason,
        }
        for a in rows
    ]


@router.get("/audit-logs")
def audit_logs(user: User = AdminUser, db: Session = Depends(get_db)):
    return [{"id": l.id, "actor_id": l.actor_id, "action": l.action, "resource": l.resource, "resource_id": l.resource_id,
             "created_at": l.created_at} for l in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(100)).all()]


@router.get("/content", response_model=list[schemas.ContentOut])
def list_content(user: User = AdminUser, db: Session = Depends(get_db)):
    return db.scalars(select(EducationalContent).order_by(EducationalContent.id.desc())).all()


@router.post("/content", response_model=schemas.ContentOut, status_code=201)
def create_content(data: schemas.ContentIn, admin: User = AdminUser, db: Session = Depends(get_db)):
    c = EducationalContent(**data.model_dump())
    db.add(c)
    audit(db, admin, "create_content", "educational_content")
    db.commit()
    db.refresh(c)
    return c


@router.put("/content/{content_id}", response_model=schemas.ContentOut)
def update_content(content_id: int, data: schemas.ContentIn, admin: User = AdminUser, db: Session = Depends(get_db)):
    c = db.get(EducationalContent, content_id)
    if not c:
        raise HTTPException(404, "Content not found")
    for k, v in data.model_dump().items():
        setattr(c, k, v)
    audit(db, admin, "update_content", "educational_content", c.id)
    db.commit()
    db.refresh(c)
    return c


@router.delete("/content/{content_id}", status_code=204)
def delete_content(content_id: int, admin: User = AdminUser, db: Session = Depends(get_db)):
    c = db.get(EducationalContent, content_id)
    if not c:
        raise HTTPException(404, "Content not found")
    db.delete(c)
    audit(db, admin, "delete_content", "educational_content", content_id)
    db.commit()


@router.get("/complaints")
def complaints(user: User = AdminUser, db: Session = Depends(get_db)):
    return [
        {
            "id": c.id,
            "user_id": c.user_id,
            "user_name": c.user.full_name if c.user else f"User #{c.user_id}",
            "user_role": c.user.role.value if c.user else None,
            "category": c.category,
            "subject": c.subject,
            "message": c.message,
            "status": c.status,
            "admin_note": c.admin_note,
            "created_at": c.created_at,
        }
        for c in db.scalars(select(Complaint).order_by(Complaint.id.desc())).all()
    ]


@router.put("/complaints/{complaint_id}/resolve")
def resolve(complaint_id: int, data: schemas.ResolveComplaintIn | None = None, admin: User = AdminUser, db: Session = Depends(get_db)):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(404, "Complaint not found")
    c.status = "resolved"
    if data and data.admin_note:
        c.admin_note = data.admin_note
    db.add(Notification(user_id=c.user_id, title="Feedback / complaint resolved",
                        body=f"Your submission '{c.subject}' was marked resolved." + (f" Note: {c.admin_note}" if c.admin_note else "")))
    audit(db, admin, "resolve_complaint", "complaint", c.id)
    db.commit()
    return {"id": c.id, "status": c.status, "admin_note": c.admin_note}
