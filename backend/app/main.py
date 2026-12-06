from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import SessionLocal, engine
from .migrate import ensure_schema
from .routers import admin, ai, appointments, auth, doctor, exercise, notifications, nutrition, patient, postpartum, wearables
from .seed import ensure_admin


@asynccontextmanager
async def lifespan(app: FastAPI):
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


@app.get("/api/health")
def health():
    return {"status": "ok"}
