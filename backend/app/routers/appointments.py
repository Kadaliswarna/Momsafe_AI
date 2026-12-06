"""Doctor availability management, slot computation, and patient/doctor appointment workflows."""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import schemas
from ..database import get_db
from ..models import (Appointment, ApptStatus, Consultation, DoctorAvailability, DoctorProfile, Notification,
                      PatientProfile, RecordConsent, Reminder, Role, User, VerificationStatus)
from ..security import audit, require_roles

router = APIRouter(prefix="/api", tags=["appointments"])
PatientUser = Depends(require_roles(Role.patient))
DoctorUser = Depends(require_roles(Role.doctor))

ACTIVE_BOOKING_STATUSES = (ApptStatus.pending, ApptStatus.accepted, ApptStatus.completed)


def _norm(dt: datetime) -> datetime:
    return dt.replace(tzinfo=None, second=0, microsecond=0)


def _doc_profile(user: User) -> DoctorProfile:
    if not user.doctor_profile:
        raise HTTPException(404, "Doctor profile not found")
    return user.doctor_profile


def _patient_profile(user: User) -> PatientProfile:
    if not user.patient_profile:
        raise HTTPException(404, "Patient profile not found")
    return user.patient_profile


def _generate_slots_for_date(db: Session, doctor_id: int, target_date: date, mode: str | None = None) -> list[dict]:
    weekday = target_date.weekday()
    avails = db.scalars(
        select(DoctorAvailability).where(
            DoctorAvailability.doctor_id == doctor_id,
            DoctorAvailability.weekday == weekday,
            DoctorAvailability.is_active.is_(True),
        ).order_by(DoctorAvailability.start_time)
    ).all()
    if not avails:
        return []

    day_start = datetime.combine(target_date, time.min)
    day_end = day_start + timedelta(days=1)
    taken_rows = db.scalars(
        select(Appointment).where(
            Appointment.doctor_id == doctor_id,
            Appointment.scheduled_at >= day_start,
            Appointment.scheduled_at < day_end,
            Appointment.status.in_(ACTIVE_BOOKING_STATUSES),
        )
    ).all()
    taken = {_norm(a.scheduled_at) for a in taken_rows}

    now = datetime.now()
    slots: list[dict] = []
    seen: set[datetime] = set()
    for av in avails:
        if mode and av.mode != "both" and av.mode != mode:
            continue
        cur = datetime.combine(target_date, av.start_time)
        end = datetime.combine(target_date, av.end_time)
        step = timedelta(minutes=av.slot_minutes or 30)
        while cur + step <= end:
            slot_dt = _norm(cur)
            if slot_dt > now and slot_dt not in taken and slot_dt not in seen:
                seen.add(slot_dt)
                slots.append({
                    "scheduled_at": slot_dt.isoformat(),
                    "time_label": slot_dt.strftime("%I:%M %p").lstrip("0"),
                    "mode": av.mode,
                    "duration_minutes": av.slot_minutes or 30,
                })
            cur += step
    slots.sort(key=lambda s: s["scheduled_at"])
    return slots


def _validate_slot_available(db: Session, doctor: DoctorProfile, slot_dt: datetime, mode: str, exclude_appt_id: int | None = None) -> int:
    if doctor.verification_status != VerificationStatus.approved:
        raise HTTPException(400, "Selected doctor is not verified for bookings")
    if slot_dt <= datetime.now():
        raise HTTPException(422, "Appointment time must be in the future")

    weekday = slot_dt.weekday()
    avails = db.scalars(
        select(DoctorAvailability).where(
            DoctorAvailability.doctor_id == doctor.id,
            DoctorAvailability.weekday == weekday,
            DoctorAvailability.is_active.is_(True),
        )
    ).all()
    if not avails:
        raise HTTPException(422, "Doctor is not available on the selected date")

    matched_duration = None
    slot_t = slot_dt.time()
    for av in avails:
        if av.mode != "both" and av.mode != mode:
            continue
        cur = datetime.combine(slot_dt.date(), av.start_time)
        end = datetime.combine(slot_dt.date(), av.end_time)
        step = timedelta(minutes=av.slot_minutes or 30)
        while cur + step <= end:
            if cur.time() == slot_t:
                matched_duration = av.slot_minutes or 30
                break
            cur += step
        if matched_duration:
            break
    if not matched_duration:
        raise HTTPException(422, "Selected time slot does not match the doctor's available schedule or mode")

    conflict_stmt = select(Appointment).where(
        Appointment.doctor_id == doctor.id,
        Appointment.scheduled_at == slot_dt,
        Appointment.status.in_(ACTIVE_BOOKING_STATUSES),
    )
    if exclude_appt_id is not None:
        conflict_stmt = conflict_stmt.where(Appointment.id != exclude_appt_id)
    if db.scalar(conflict_stmt):
        raise HTTPException(status.HTTP_409_CONFLICT, "This time slot is already booked. Please choose another slot.")
    return matched_duration


def _appt_out(a: Appointment) -> dict:
    doc = a.doctor
    pat = a.patient
    cons = a.consultation
    return {
        "id": a.id,
        "patient_id": a.patient_id,
        "patient_name": pat.user.full_name if pat and pat.user else "Patient",
        "doctor_id": a.doctor_id,
        "doctor_name": doc.user.full_name if doc and doc.user else "Doctor",
        "specialization": doc.specialization if doc else None,
        "hospital": doc.hospital if doc else None,
        "city": doc.city if doc else None,
        "consultation_fee": doc.consultation_fee if doc else 0,
        "scheduled_at": a.scheduled_at,
        "duration_minutes": a.duration_minutes,
        "mode": a.mode,
        "status": a.status.value,
        "reason": a.reason,
        "cancellation_reason": a.cancellation_reason,
        "follow_up_of_id": a.follow_up_of_id,
        "consultation": {
            "notes": cons.notes,
            "follow_up_instructions": cons.follow_up_instructions,
            "follow_up_date": cons.follow_up_date,
        } if cons else None,
    }


# ---------- Patient Endpoints ----------
@router.get("/doctors/{doctor_id}/slots")
def doctor_slots(
    doctor_id: int,
    target_date: date | None = None,
    mode: str | None = None,
    user: User = PatientUser,
    db: Session = Depends(get_db),
):
    doc = db.get(DoctorProfile, doctor_id)
    if not doc or doc.verification_status != VerificationStatus.approved:
        raise HTTPException(404, "Doctor not found")
    if target_date:
        if target_date < date.today():
            return {"doctor_id": doctor_id, "dates": []}
        return {"doctor_id": doctor_id, "dates": [{"date": target_date.isoformat(), "slots": _generate_slots_for_date(db, doctor_id, target_date, mode)}]}
    dates = []
    for offset in range(0, 7):
        d = date.today() + timedelta(days=offset)
        slots = _generate_slots_for_date(db, doctor_id, d, mode)
        if slots:
            dates.append({"date": d.isoformat(), "slots": slots})
    return {"doctor_id": doctor_id, "dates": dates}


@router.post("/appointments", status_code=201)
def book_appointment(data: schemas.AppointmentBookIn, user: User = PatientUser, db: Session = Depends(get_db)):
    p = _patient_profile(user)
    doc = db.get(DoctorProfile, data.doctor_id)
    if not doc:
        raise HTTPException(404, "Doctor not found")
    slot_dt = _norm(data.scheduled_at)
    duration = _validate_slot_available(db, doc, slot_dt, data.mode)

    existing_inactive = db.scalar(
        select(Appointment).where(
            Appointment.doctor_id == doc.id,
            Appointment.scheduled_at == slot_dt,
            Appointment.status.in_([ApptStatus.cancelled, ApptStatus.rejected]),
        )
    )
    if existing_inactive:
        existing_inactive.patient_id = p.id
        existing_inactive.mode = data.mode
        existing_inactive.status = ApptStatus.pending
        existing_inactive.reason = data.reason
        existing_inactive.duration_minutes = duration
        existing_inactive.cancellation_reason = None
        existing_inactive.cancelled_by = None
        appt = existing_inactive
    else:
        appt = Appointment(
            patient_id=p.id,
            doctor_id=doc.id,
            scheduled_at=slot_dt,
            mode=data.mode,
            status=ApptStatus.pending,
            reason=data.reason,
            duration_minutes=duration,
        )
        db.add(appt)

    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This time slot is already booked. Please choose another slot.")

    if data.grant_consent:
        consent = db.scalar(select(RecordConsent).where(RecordConsent.patient_id == p.id, RecordConsent.doctor_id == doc.id))
        if consent:
            consent.granted = True
        else:
            db.add(RecordConsent(patient_id=p.id, doctor_id=doc.id, granted=True))

    when_str = slot_dt.strftime("%b %d, %Y at %I:%M %p")
    db.add(Notification(user_id=doc.user_id, title="New appointment request",
                        body=f"{user.full_name} requested a {data.mode} consultation for {when_str}."))
    db.add(Notification(user_id=user.id, title="Appointment requested",
                        body=f"Your {data.mode} appointment with {doc.user.full_name} on {when_str} is awaiting confirmation."))
    audit(db, user, "book_appointment", "appointment", appt.id)
    db.commit()
    db.refresh(appt)
    return _appt_out(appt)


@router.get("/appointments/my")
def my_appointments(user: User = PatientUser, db: Session = Depends(get_db)):
    p = _patient_profile(user)
    rows = db.scalars(
        select(Appointment).where(Appointment.patient_id == p.id).order_by(Appointment.scheduled_at.desc())
    ).all()
    return [_appt_out(a) for a in rows]


@router.put("/appointments/{appointment_id}/cancel")
def cancel_appointment(appointment_id: int, data: schemas.AppointmentCancelIn | None = None,
                       user: User = PatientUser, db: Session = Depends(get_db)):
    p = _patient_profile(user)
    appt = db.get(Appointment, appointment_id)
    if not appt or appt.patient_id != p.id:
        raise HTTPException(404, "Appointment not found")
    if appt.status not in (ApptStatus.pending, ApptStatus.accepted):
        raise HTTPException(400, f"Cannot cancel an appointment that is {appt.status.value}")
    appt.status = ApptStatus.cancelled
    appt.cancelled_by = "patient"
    appt.cancellation_reason = data.reason if data else None
    when_str = _norm(appt.scheduled_at).strftime("%b %d, %Y at %I:%M %p")
    db.add(Notification(user_id=appt.doctor.user_id, title="Appointment cancelled",
                        body=f"{user.full_name} cancelled their appointment for {when_str}."))
    audit(db, user, "cancel_appointment", "appointment", appt.id)
    db.commit()
    return _appt_out(appt)


@router.put("/appointments/{appointment_id}/reschedule")
def reschedule_appointment(appointment_id: int, data: schemas.AppointmentRescheduleIn,
                           user: User = PatientUser, db: Session = Depends(get_db)):
    p = _patient_profile(user)
    appt = db.get(Appointment, appointment_id)
    if not appt or appt.patient_id != p.id:
        raise HTTPException(404, "Appointment not found")
    if appt.status not in (ApptStatus.pending, ApptStatus.accepted):
        raise HTTPException(400, f"Cannot reschedule an appointment that is {appt.status.value}")
    new_mode = data.mode or appt.mode
    new_dt = _norm(data.scheduled_at)
    duration = _validate_slot_available(db, appt.doctor, new_dt, new_mode, exclude_appt_id=appt.id)

    # Clear any stale cancelled/rejected row sitting on the target slot so unique constraint stays satisfied
    stale = db.scalar(
        select(Appointment).where(
            Appointment.doctor_id == appt.doctor_id,
            Appointment.scheduled_at == new_dt,
            Appointment.status.in_([ApptStatus.cancelled, ApptStatus.rejected]),
            Appointment.id != appt.id,
        )
    )
    if stale:
        db.delete(stale)
        db.flush()

    appt.scheduled_at = new_dt
    appt.mode = new_mode
    appt.duration_minutes = duration
    appt.status = ApptStatus.pending
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This time slot is already booked. Please choose another slot.")

    when_str = new_dt.strftime("%b %d, %Y at %I:%M %p")
    db.add(Notification(user_id=appt.doctor.user_id, title="Appointment rescheduled",
                        body=f"{user.full_name} rescheduled their {new_mode} consultation to {when_str}."))
    audit(db, user, "reschedule_appointment", "appointment", appt.id)
    db.commit()
    db.refresh(appt)
    return _appt_out(appt)


# ---------- Doctor Availability & Appointment Management ----------
@router.get("/doctor/availability", response_model=list[schemas.AvailabilityOut])
def list_availability(user: User = DoctorUser, db: Session = Depends(get_db)):
    d = _doc_profile(user)
    return db.scalars(
        select(DoctorAvailability).where(DoctorAvailability.doctor_id == d.id)
        .order_by(DoctorAvailability.weekday, DoctorAvailability.start_time)
    ).all()


@router.post("/doctor/availability", response_model=schemas.AvailabilityOut, status_code=201)
def add_availability(data: schemas.AvailabilityIn, user: User = DoctorUser, db: Session = Depends(get_db)):
    d = _doc_profile(user)
    if data.start_time >= data.end_time:
        raise HTTPException(422, "End time must be after start time")
    av = DoctorAvailability(doctor_id=d.id, **data.model_dump())
    db.add(av)
    db.commit()
    db.refresh(av)
    return av


@router.put("/doctor/availability/{avail_id}", response_model=schemas.AvailabilityOut)
def update_availability(avail_id: int, data: schemas.AvailabilityIn, user: User = DoctorUser, db: Session = Depends(get_db)):
    d = _doc_profile(user)
    av = db.get(DoctorAvailability, avail_id)
    if not av or av.doctor_id != d.id:
        raise HTTPException(404, "Availability slot not found")
    if data.start_time >= data.end_time:
        raise HTTPException(422, "End time must be after start time")
    for k, v in data.model_dump().items():
        setattr(av, k, v)
    db.commit()
    db.refresh(av)
    return av


@router.delete("/doctor/availability/{avail_id}", status_code=204)
def delete_availability(avail_id: int, user: User = DoctorUser, db: Session = Depends(get_db)):
    d = _doc_profile(user)
    av = db.get(DoctorAvailability, avail_id)
    if not av or av.doctor_id != d.id:
        raise HTTPException(404, "Availability slot not found")
    db.delete(av)
    db.commit()


@router.get("/doctor/appointments")
def doctor_appointments(status_filter: ApptStatus | None = None, user: User = DoctorUser, db: Session = Depends(get_db)):
    d = _doc_profile(user)
    stmt = select(Appointment).where(Appointment.doctor_id == d.id)
    if status_filter:
        stmt = stmt.where(Appointment.status == status_filter)
    rows = db.scalars(stmt.order_by(Appointment.scheduled_at.asc())).all()
    out = []
    for a in rows:
        item = _appt_out(a)
        consent = db.scalar(select(RecordConsent).where(
            RecordConsent.patient_id == a.patient_id,
            RecordConsent.doctor_id == d.id,
            RecordConsent.granted.is_(True),
        ))
        item["consent"] = bool(consent)
        out.append(item)
    return out


@router.put("/doctor/appointments/{appointment_id}/respond")
def respond_appointment(appointment_id: int, data: schemas.DoctorRespondIn,
                        user: User = DoctorUser, db: Session = Depends(get_db)):
    d = _doc_profile(user)
    if d.verification_status != VerificationStatus.approved:
        raise HTTPException(403, "Your account is awaiting admin verification")
    appt = db.get(Appointment, appointment_id)
    if not appt or appt.doctor_id != d.id:
        raise HTTPException(404, "Appointment not found")
    if appt.status not in (ApptStatus.pending, ApptStatus.accepted):
        raise HTTPException(400, f"Cannot update an appointment that is {appt.status.value}")

    appt.status = ApptStatus.accepted if data.status == "accepted" else ApptStatus.rejected
    if data.status == "rejected":
        appt.cancelled_by = "doctor"
        appt.cancellation_reason = data.note

    when_str = _norm(appt.scheduled_at).strftime("%b %d, %Y at %I:%M %p")
    db.add(Notification(
        user_id=appt.patient.user_id,
        title=f"Appointment {data.status}",
        body=f"{user.full_name} {data.status} your {appt.mode} appointment for {when_str}."
             + (f" Note: {data.note}" if data.note else ""),
    ))
    audit(db, user, f"appointment_{data.status}", "appointment", appt.id)
    db.commit()
    return _appt_out(appt)


@router.post("/doctor/appointments/{appointment_id}/complete")
def complete_consultation(appointment_id: int, data: schemas.ConsultationCompleteIn,
                          user: User = DoctorUser, db: Session = Depends(get_db)):
    d = _doc_profile(user)
    if d.verification_status != VerificationStatus.approved:
        raise HTTPException(403, "Your account is awaiting admin verification")
    appt = db.get(Appointment, appointment_id)
    if not appt or appt.doctor_id != d.id:
        raise HTTPException(404, "Appointment not found")
    if appt.status in (ApptStatus.cancelled, ApptStatus.rejected):
        raise HTTPException(400, "Cannot complete a cancelled or rejected appointment")

    appt.status = ApptStatus.completed
    cons = appt.consultation
    if cons:
        cons.notes = data.notes
        cons.follow_up_instructions = data.follow_up_instructions
        cons.follow_up_date = data.follow_up_date
    else:
        cons = Consultation(
            appointment_id=appt.id,
            notes=data.notes,
            follow_up_instructions=data.follow_up_instructions,
            follow_up_date=data.follow_up_date,
        )
        db.add(cons)

    follow_up_appt = None
    if data.follow_up_scheduled_at:
        f_dt = _norm(data.follow_up_scheduled_at)
        if f_dt <= datetime.now():
            raise HTTPException(422, "Follow-up appointment time must be in the future")
        conflict = db.scalar(select(Appointment).where(
            Appointment.doctor_id == d.id,
            Appointment.scheduled_at == f_dt,
            Appointment.status.in_(ACTIVE_BOOKING_STATUSES),
        ))
        if conflict:
            raise HTTPException(status.HTTP_409_CONFLICT, "Follow-up time slot is already booked")
        stale = db.scalar(select(Appointment).where(
            Appointment.doctor_id == d.id,
            Appointment.scheduled_at == f_dt,
            Appointment.status.in_([ApptStatus.cancelled, ApptStatus.rejected]),
        ))
        if stale:
            db.delete(stale)
            db.flush()
        follow_up_appt = Appointment(
            patient_id=appt.patient_id,
            doctor_id=d.id,
            scheduled_at=f_dt,
            mode=data.follow_up_mode,
            status=ApptStatus.accepted,
            reason=f"Follow-up: {(data.follow_up_instructions or 'Post-consultation review')[:200]}",
            duration_minutes=appt.duration_minutes,
            follow_up_of_id=appt.id,
        )
        db.add(follow_up_appt)
        db.add(Reminder(
            user_id=appt.patient.user_id,
            kind="follow_up",
            message=f"Follow-up consultation with {user.full_name} ({data.follow_up_mode})",
            remind_at=f_dt,
        ))
    elif data.follow_up_date:
        db.add(Reminder(
            user_id=appt.patient.user_id,
            kind="follow_up",
            message=data.follow_up_instructions or f"Follow-up recommended by {user.full_name}",
            remind_at=datetime.combine(data.follow_up_date, time(9, 0)),
        ))

    db.add(Notification(
        user_id=appt.patient.user_id,
        title="Consultation summary added",
        body=f"{user.full_name} completed your consultation."
             + (f" Follow-up scheduled for {_norm(follow_up_appt.scheduled_at).strftime('%b %d, %Y at %I:%M %p')}." if follow_up_appt else ""),
    ))
    audit(db, user, "complete_consultation", "appointment", appt.id)
    db.commit()
    db.refresh(appt)
    res = _appt_out(appt)
    if follow_up_appt:
        db.refresh(follow_up_appt)
        res["follow_up_appointment"] = _appt_out(follow_up_appt)
    return res
