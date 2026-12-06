from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .config import settings
from .database import SessionLocal, engine
from .migrate import ensure_schema
from .routers import admin, ai, appointments, auth, doctor, exercise, notifications, nutrition, patient, postpartum, wearables
from .seed import ensure_admin

log = logging.getLogger("momsafe.app")


def _validate_production_settings():
    if settings.environment.lower() != "production":
        return
    if settings.jwt_secret in ("", "change-me-in-production", "replace-with-a-long-random-production-secret"):
        raise RuntimeError("Insecure JWT_SECRET in production. Set a unique random JWT_SECRET environment variable.")
    if settings.admin_password in ("", "Admin@12345", "replace-with-a-unique-strong-password"):
        raise RuntimeError("Insecure ADMIN_PASSWORD in production. Set a strong private ADMIN_PASSWORD environment variable.")
    if not settings.cors_origins.strip() and not settings.cors_origin_regex.strip():
        log.warning("CORS_ORIGINS is empty in production; browser requests from Vercel will be blocked.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    _validate_production_settings()
    ensure_schema(engine)
    with SessionLocal() as db:
        ensure_admin(db)
    yield


app = FastAPI(title="MomSafe AI API", version="0.1.0", lifespan=lifespan)
_cors_origins = [o.strip().rstrip("/") for o in settings.cors_origins.split(",") if o.strip()]
_cors_regex = settings.cors_origin_regex.strip() or None
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=_cors_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
for r in (auth, patient, doctor, admin, notifications, ai, appointments, nutrition, exercise, wearables, postpartum):
    app.include_router(r.router)


@app.get("/")
def root():
    return {"service": "MomSafe AI API", "status": "ok", "health": "/api/health", "docs": "/docs"}


@app.get("/api/health")
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}
