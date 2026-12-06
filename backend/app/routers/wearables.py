"""Smart Health Monitoring & Smartwatch Integration module.
Supports Android Health Connect, Apple HealthKit (via iOS companion app), and Fitbit/compatible wearables,
with explicit user permissions, companion-app ingestion, and clearly labelled Demo Mode."""
import secrets
from datetime import date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import HealthMetric, PatientProfile, Role, User, WearableConnection
from ..security import audit, current_user, require_roles

router = APIRouter(prefix="/api/wearables", tags=["wearables"])
PatientUser = Depends(require_roles(Role.patient))

PROVIDERS = {
    "health_connect": {
        "name": "Android Health Connect",
        "architecture": "Android Companion App reads Health Connect permissions and POSTs encrypted batches to /api/wearables/sync.",
        "platform": "Android 14+ / Health Connect Jetpack SDK",
    },
    "healthkit": {
        "name": "Apple HealthKit (iOS Companion)",
        "architecture": "iOS Companion App requests HKHealthStore read authorization and pushes background deliveries to /api/wearables/sync.",
        "platform": "iOS / watchOS HealthKit Companion",
    },
    "fitbit": {
        "name": "Fitbit / Compatible Wearable",
        "architecture": "Fitbit Web API OAuth bridge or companion sync pushes daily steps, sleep stages, and heart-rate summaries.",
        "platform": "Fitbit / WearOS / Compatible Trackers",
    },
}
ALL_SCOPES = ["steps", "distance", "sleep", "heart_rate", "active_minutes"]


class ConnectWearableIn(BaseModel):
    provider: Literal["health_connect", "healthkit", "fitbit"]
    device_name: str | None = Field(default=None, max_length=120)
    consent_given: bool
    permissions: list[Literal["steps", "distance", "sleep", "heart_rate", "active_minutes"]] = Field(default_factory=lambda: list(ALL_SCOPES))
    demo_mode: bool = False


class DisconnectWearableIn(BaseModel):
    provider: Literal["health_connect", "healthkit", "fitbit"]


class SyncMetricItem(BaseModel):
    recorded_at: datetime | None = None
    steps: float | None = Field(default=None, ge=0, le=100000)
    distance_km: float | None = Field(default=None, ge=0, le=200)
    sleep_hours: float | None = Field(default=None, ge=0, le=24)
    sleep_deep_hours: float | None = Field(default=None, ge=0, le=24)
    sleep_light_hours: float | None = Field(default=None, ge=0, le=24)
    sleep_rem_hours: float | None = Field(default=None, ge=0, le=24)
    heart_rate: float | None = Field(default=None, ge=30, le=220)
    active_minutes: float | None = Field(default=None, ge=0, le=1440)
    activity_note: str | None = Field(default=None, max_length=255)


class WearableSyncIn(BaseModel):
    provider: Literal["health_connect", "healthkit", "fitbit"]
    samples: list[SyncMetricItem] = Field(min_length=1, max_length=60)


class DemoSyncIn(BaseModel):
    provider: Literal["health_connect", "healthkit", "fitbit"] = "health_connect"
    days: int = Field(default=14, ge=7, le=30)


def _conn_out(provider: str, c: WearableConnection | None) -> dict:
    meta = PROVIDERS[provider]
    tok = c.companion_token if c else None
    masked = (tok[:6] + "..." + tok[-4:]) if tok and len(tok) > 10 else None
    return {
        "provider": provider,
        "display_name": meta["name"],
        "platform": meta["platform"],
        "architecture": meta["architecture"],
        "status": c.status if c else "disconnected",
        "consent_given": c.consent_given if c else False,
        "device_name": c.device_name if c else None,
        "permissions": c.permissions if (c and c.permissions is not None) else list(ALL_SCOPES),
        "is_demo_mode": c.is_demo_mode if c else False,
        "last_synced_at": c.last_synced_at if c else None,
        "companion_token_preview": masked,
    }


@router.get("/connections")
def list_connections(user: User = PatientUser, db: Session = Depends(get_db)):
    p: PatientProfile = user.patient_profile
    rows = {c.provider: c for c in db.scalars(select(WearableConnection).where(WearableConnection.patient_id == p.id)).all()}
    return [_conn_out(prov, rows.get(prov)) for prov in PROVIDERS]


@router.post("/connect")
def connect_wearable(data: ConnectWearableIn, user: User = PatientUser, db: Session = Depends(get_db)):
    if not data.consent_given:
        raise HTTPException(400, "Explicit permission and consent are required before connecting a wearable data source.")
    p: PatientProfile = user.patient_profile
    c = db.scalar(select(WearableConnection).where(
        WearableConnection.patient_id == p.id, WearableConnection.provider == data.provider
    ))
    token = (c.companion_token if c and c.companion_token else f"msw_{secrets.token_urlsafe(24)}")
    if c:
        c.consent_given = True
        c.status = "connected"
        c.device_name = data.device_name or PROVIDERS[data.provider]["name"]
        c.permissions = list(data.permissions)
        c.is_demo_mode = data.demo_mode
        c.companion_token = token
    else:
        c = WearableConnection(
            patient_id=p.id,
            provider=data.provider,
            device_name=data.device_name or PROVIDERS[data.provider]["name"],
            consent_given=True,
            status="connected",
            is_demo_mode=data.demo_mode,
            permissions=list(data.permissions),
            companion_token=token,
        )
        db.add(c)
    audit(db, user, "connect_wearable", "wearable_connection")
    db.commit()
    db.refresh(c)
    out = _conn_out(data.provider, c)
    out["companion_token"] = token  # returned once on connect so companion app can store it securely
    return out


@router.post("/disconnect")
def disconnect_wearable(data: DisconnectWearableIn, user: User = PatientUser, db: Session = Depends(get_db)):
    p: PatientProfile = user.patient_profile
    c = db.scalar(select(WearableConnection).where(
        WearableConnection.patient_id == p.id, WearableConnection.provider == data.provider
    ))
    if c:
        c.status = "disconnected"
        c.consent_given = False
        c.is_demo_mode = False
        audit(db, user, "disconnect_wearable", "wearable_connection", c.id)
        db.commit()
    return _conn_out(data.provider, c)


def _write_samples(db: Session, patient_id: int, provider: str, allowed_scopes: set[str], samples: list[SyncMetricItem], is_demo: bool):
    field_map = [
        ("steps", "steps", "steps", "steps"),
        ("distance_km", "distance_km", "km", "distance"),
        ("sleep_hours", "sleep_hours", "hrs", "sleep"),
        ("sleep_deep_hours", "sleep_deep_hours", "hrs", "sleep"),
        ("sleep_light_hours", "sleep_light_hours", "hrs", "sleep"),
        ("sleep_rem_hours", "sleep_rem_hours", "hrs", "sleep"),
        ("heart_rate", "heart_rate", "bpm", "heart_rate"),
        ("active_minutes", "active_minutes", "min", "active_minutes"),
    ]
    count = 0
    for s in samples:
        ts = (s.recorded_at or datetime.now()).replace(tzinfo=None)
        for attr, mtype, unit, scope in field_map:
            if scope not in allowed_scopes:
                continue
            val = getattr(s, attr)
            if val is not None:
                db.add(HealthMetric(
                    patient_id=patient_id,
                    metric_type=mtype,
                    value=float(val),
                    unit=unit,
                    source="demo" if is_demo else provider,
                    is_demo=is_demo,
                    note=s.activity_note,
                    recorded_at=ts,
                ))
                count += 1
    return count


@router.post("/sync")
def sync_wearable(
    data: WearableSyncIn,
    authorization: str | None = Header(default=None),
    x_companion_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """Secure sync endpoint for companion apps (JWT bearer OR X-Companion-Token)."""
    patient_id = None
    actor_user = None
    if x_companion_token:
        c = db.scalar(select(WearableConnection).where(
            WearableConnection.companion_token == x_companion_token,
            WearableConnection.provider == data.provider,
        ))
        if not c or c.status != "connected" or not c.consent_given:
            raise HTTPException(401, "Invalid or disconnected companion token")
        patient_id = c.patient_id
    else:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(401, "Authentication or X-Companion-Token required")
        from fastapi.security import HTTPAuthorizationCredentials
        cred = HTTPAuthorizationCredentials(scheme="Bearer", credentials=authorization.split(" ", 1)[1])
        actor_user = current_user(cred, db)
        if actor_user.role != Role.patient or not actor_user.patient_profile:
            raise HTTPException(403, "Only patients can sync wearable data")
        patient_id = actor_user.patient_profile.id
        c = db.scalar(select(WearableConnection).where(
            WearableConnection.patient_id == patient_id, WearableConnection.provider == data.provider
        ))
        if not c or c.status != "connected" or not c.consent_given:
            raise HTTPException(400, f"Connect and grant permission for {PROVIDERS[data.provider]['name']} first.")

    allowed = set(c.permissions or ALL_SCOPES)
    written = _write_samples(db, patient_id, data.provider, allowed, data.samples, is_demo=False)
    c.is_demo_mode = False
    c.last_synced_at = datetime.now()
    if actor_user:
        audit(db, actor_user, "wearable_sync", "wearable_connection", c.id)
    db.commit()
    return {"synced_metrics": written, "provider": data.provider, "is_demo": False, "last_synced_at": c.last_synced_at}


@router.post("/demo-sync")
def demo_sync(data: DemoSyncIn, user: User = PatientUser, db: Session = Depends(get_db)):
    """Explicitly labelled Demo Mode sync for previewing charts when no physical smartwatch is paired."""
    p: PatientProfile = user.patient_profile
    c = db.scalar(select(WearableConnection).where(
        WearableConnection.patient_id == p.id, WearableConnection.provider == data.provider
    ))
    if not c:
        c = WearableConnection(
            patient_id=p.id,
            provider=data.provider,
            device_name=f"{PROVIDERS[data.provider]['name']} (Demo Mode)",
            consent_given=True,
            status="connected",
            is_demo_mode=True,
            permissions=list(ALL_SCOPES),
        )
        db.add(c)
    else:
        c.consent_given = True
        c.status = "connected"
        c.is_demo_mode = True
        if not c.permissions:
            c.permissions = list(ALL_SCOPES)

    # Clear prior simulated demo points so repeated previews don't stack duplicates
    db.execute(delete(HealthMetric).where(HealthMetric.patient_id == p.id, HealthMetric.is_demo.is_(True)))

    today = date.today()
    samples: list[SyncMetricItem] = []
    for i in range(data.days - 1, -1, -1):
        d = today - timedelta(days=i)
        wave = (i % 5)
        steps = 4600 + wave * 650 + (i % 3) * 280
        sleep = round(6.8 + (i % 4) * 0.35, 1)
        samples.append(SyncMetricItem(
            recorded_at=datetime.combine(d, time(20, 0)),
            steps=steps,
            distance_km=round(steps * 0.00072, 2),
            sleep_hours=sleep,
            sleep_deep_hours=round(sleep * 0.22, 1),
            sleep_light_hours=round(sleep * 0.56, 1),
            sleep_rem_hours=round(sleep * 0.22, 1),
            heart_rate=74 + (i % 6),
            active_minutes=20 + wave * 5,
            activity_note="Simulated demo sample (gentle walk & sleep)",
        ))
    written = _write_samples(db, p.id, data.provider, set(c.permissions or ALL_SCOPES), samples, is_demo=True)
    c.last_synced_at = datetime.now()
    audit(db, user, "wearable_demo_sync", "wearable_connection")
    db.commit()
    return {
        "synced_metrics": written,
        "provider": data.provider,
        "is_demo": True,
        "notice": "Simulated sample wearable readings created for Demo Mode preview. Not real device data.",
        "last_synced_at": c.last_synced_at,
    }


def compute_wearable_metrics(db: Session, patient_id: int, days: int = 30) -> dict:
    today = date.today()
    start_dt = datetime.combine(today - timedelta(days=days - 1), time.min)
    wearable_types = ["steps", "distance_km", "sleep_hours", "sleep_deep_hours", "sleep_light_hours", "sleep_rem_hours", "heart_rate", "active_minutes"]
    rows = db.scalars(
        select(HealthMetric).where(
            HealthMetric.patient_id == patient_id,
            HealthMetric.metric_type.in_(wearable_types),
            HealthMetric.recorded_at >= start_dt,
        ).order_by(HealthMetric.recorded_at.asc())
    ).all()

    by_day: dict[date, dict] = {
        (today - timedelta(days=i)): {
            "date": (today - timedelta(days=i)).isoformat(),
            "steps": 0,
            "distance_km": 0.0,
            "sleep_hours": 0.0,
            "sleep_deep_hours": 0.0,
            "sleep_light_hours": 0.0,
            "sleep_rem_hours": 0.0,
            "heart_rate": None,
            "active_minutes": 0,
            "is_demo": False,
            "_hr_vals": [],
        }
        for i in range(days - 1, -1, -1)
    }

    has_demo = False
    has_real = False
    for r in rows:
        d = r.recorded_at.date()
        if r.is_demo:
            has_demo = True
        else:
            has_real = True
        if d not in by_day:
            continue
        entry = by_day[d]
        if r.is_demo:
            entry["is_demo"] = True
        if r.metric_type == "heart_rate":
            entry["_hr_vals"].append(r.value)
        elif r.metric_type in ("steps", "active_minutes"):
            entry[r.metric_type] += int(round(r.value))
        else:
            entry[r.metric_type] = round(entry[r.metric_type] + float(r.value), 2)

    series = []
    for d in sorted(by_day.keys()):
        e = by_day[d]
        hrs = e.pop("_hr_vals")
        e["heart_rate"] = round(sum(hrs) / len(hrs), 1) if hrs else None
        series.append(e)

    # Latest non-zero day or today
    latest = next((x for x in reversed(series) if x["steps"] or x["sleep_hours"] or x["heart_rate"] or x["active_minutes"]), series[-1] if series else {})
    conns = db.scalars(select(WearableConnection).where(WearableConnection.patient_id == patient_id)).all()
    connected = [c for c in conns if c.status == "connected"]
    last_sync = max((c.last_synced_at for c in connected if c.last_synced_at), default=None)

    return {
        "connected_devices": [_conn_out(c.provider, c) for c in connected],
        "last_synced_at": last_sync,
        "has_demo_data": has_demo,
        "has_real_data": has_real,
        "snapshot": {
            "date": latest.get("date"),
            "steps": latest.get("steps", 0),
            "distance_km": latest.get("distance_km", 0),
            "sleep_hours": latest.get("sleep_hours", 0),
            "sleep_pattern": {
                "deep": latest.get("sleep_deep_hours", 0),
                "light": latest.get("sleep_light_hours", 0),
                "rem": latest.get("sleep_rem_hours", 0),
            },
            "heart_rate": latest.get("heart_rate"),
            "active_minutes": latest.get("active_minutes", 0),
            "is_demo": latest.get("is_demo", False),
        },
        "weekly": series[-7:],
        "monthly": series,
    }


@router.get("/metrics")
def wearable_metrics(days: int = 30, user: User = PatientUser, db: Session = Depends(get_db)):
    days = max(7, min(30, days))
    return compute_wearable_metrics(db, user.patient_profile.id, days=days)


@router.get("/companion-guide")
def companion_guide(user: User = PatientUser):
    return {
        "providers": PROVIDERS,
        "sync_endpoint": "/api/wearables/sync",
        "auth_headers": ["Authorization: Bearer <jwt>", "OR X-Companion-Token: <token from /api/wearables/connect>"],
        "sample_payload": {
            "provider": "health_connect",
            "samples": [
                {
                    "recorded_at": datetime.now().replace(microsecond=0).isoformat(),
                    "steps": 6200,
                    "distance_km": 4.4,
                    "sleep_hours": 7.5,
                    "sleep_deep_hours": 1.6,
                    "sleep_light_hours": 4.2,
                    "sleep_rem_hours": 1.7,
                    "heart_rate": 76,
                    "active_minutes": 32,
                    "activity_note": "Morning walk",
                }
            ],
        },
    }
