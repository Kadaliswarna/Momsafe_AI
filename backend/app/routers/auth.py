import secrets

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import schemas
from ..config import settings
from ..database import get_db
from ..models import DoctorProfile, Notification, PatientProfile, Role, User
from ..pregnancy import compute_due_date
from ..security import audit, create_token, current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _ensure_free(db: Session, email: str):
    if db.scalar(select(User).where(User.email == email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")


@router.post("/register/patient", response_model=schemas.TokenOut, status_code=201)
def register_patient(data: schemas.RegisterPatient, db: Session = Depends(get_db)):
    _ensure_free(db, data.email)
    user = User(email=data.email.lower(), password_hash=hash_password(data.password), full_name=data.full_name, phone=data.phone, role=Role.patient)
    lmp = data.last_menstrual_period
    user.patient_profile = PatientProfile(last_menstrual_period=lmp, expected_due_date=compute_due_date(lmp) if lmp else None)
    db.add(user)
    db.flush()
    db.add(Notification(user_id=user.id, title="Welcome to MomSafe AI", body="Complete your profile to personalise your journey."))
    db.commit()
    return schemas.TokenOut(access_token=create_token(user), user=user)


@router.post("/register/doctor", response_model=schemas.TokenOut, status_code=201)
def register_doctor(data: schemas.RegisterDoctor, db: Session = Depends(get_db)):
    _ensure_free(db, data.email)
    user = User(email=data.email.lower(), password_hash=hash_password(data.password), full_name=data.full_name, phone=data.phone, role=Role.doctor)
    user.doctor_profile = DoctorProfile(**data.model_dump(include={"specialization", "qualifications", "license_number", "experience_years", "hospital", "city"}))
    db.add(user)
    db.flush()
    for admin in db.scalars(select(User).where(User.role == Role.admin)):
        db.add(Notification(user_id=admin.id, title="Doctor awaiting verification", body=f"{data.full_name} ({data.specialization})"))
    db.commit()
    return schemas.TokenOut(access_token=create_token(user), user=user)


@router.post("/login", response_model=schemas.TokenOut)
def login(data: schemas.LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been deactivated")
    audit(db, user, "login", "user", user.id)
    db.commit()
    return schemas.TokenOut(access_token=create_token(user), user=user)


@router.get("/providers")
def auth_providers():
    client_id = settings.google_client_id.strip()
    return {"google": {"enabled": bool(client_id), "client_id": client_id}}


async def _verify_google_profile(data: schemas.GoogleAuthIn) -> tuple[str, str]:
    client_id = settings.google_client_id.strip()
    if not client_id:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Google Sign-In is not configured. Set GOOGLE_CLIENT_ID in backend/.env.",
        )
    if not data.id_token and not data.access_token:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Missing Google token")

    async with httpx.AsyncClient(timeout=10.0) as client:
        if data.id_token:
            res = await client.get("https://oauth2.googleapis.com/tokeninfo", params={"id_token": data.id_token})
            if res.status_code != 200:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google ID token")
            info = res.json()
            if info.get("aud") != client_id:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google token audience mismatch")
            if info.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google token issuer")
            if str(info.get("email_verified", "")).lower() != "true":
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google email is not verified")
            email = info.get("email")
            name = info.get("name") or (email.split("@")[0] if email else "MomSafe User")
        else:
            info_res = await client.get("https://oauth2.googleapis.com/tokeninfo", params={"access_token": data.access_token})
            if info_res.status_code != 200:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google access token")
            info = info_res.json()
            if info.get("aud") != client_id and info.get("azp") != client_id:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google token client mismatch")
            user_res = await client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {data.access_token}"},
            )
            if user_res.status_code != 200:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Could not fetch Google user profile")
            profile = user_res.json()
            if profile.get("email_verified") is not True and str(profile.get("email_verified", "")).lower() != "true":
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google email is not verified")
            email = profile.get("email")
            name = profile.get("name") or (email.split("@")[0] if email else "MomSafe User")

    if not email:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Google account did not return an email address")
    return email.lower(), name


@router.post("/google", response_model=schemas.TokenOut)
async def google_login(data: schemas.GoogleAuthIn, db: Session = Depends(get_db)):
    email, full_name = await _verify_google_profile(data)
    user = db.scalar(select(User).where(User.email == email))
    if user:
        if not user.is_active:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been deactivated")
        audit(db, user, "google_login", "user", user.id)
        db.commit()
        return schemas.TokenOut(access_token=create_token(user), user=user)

    if data.role == "admin":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Admin accounts cannot be created via Google Sign-In. Sign in with an existing admin email.",
        )

    role = Role.doctor if data.role == "doctor" else Role.patient
    user = User(
        email=email,
        password_hash=hash_password(secrets.token_urlsafe(32)),
        full_name=full_name[:150],
        role=role,
    )
    if role == Role.patient:
        user.patient_profile = PatientProfile()
        db.add(user)
        db.flush()
        db.add(Notification(user_id=user.id, title="Welcome to MomSafe AI", body="Complete your profile to personalise your journey."))
    else:
        user.doctor_profile = DoctorProfile(
            specialization="General Practice",
            qualifications="Pending verification",
            license_number="GOOGLE-OAUTH",
            experience_years=0,
        )
        db.add(user)
        db.flush()
        for admin in db.scalars(select(User).where(User.role == Role.admin)):
            db.add(Notification(user_id=admin.id, title="Doctor awaiting verification", body=f"{user.full_name} (via Google Sign-In)"))

    audit(db, user, "google_register", "user", user.id)
    db.commit()
    return schemas.TokenOut(access_token=create_token(user), user=user)


@router.get("/me", response_model=schemas.UserOut)
def me(user: User = Depends(current_user)):
    return user
