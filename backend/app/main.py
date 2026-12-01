from contextlib import asynccontextmanager
from datetime import date, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.routers import dashboard, sync
from app.services.analytics_service import recompute_analytics_and_insights
from app.services.garmin_service import GarminPersonalService
from app.services.strava_service import StravaService

scheduler = AsyncIOScheduler()


async def scheduled_recent_sync() -> None:
    """Periodic background pull for Garmin Personal API & Strava recent data."""
    today = date.today()
    start = today - timedelta(days=3)
    db = SessionLocal()
    try:
        garmin = GarminPersonalService(db)
        strava = StravaService(db)
        try:
            await garmin.sync_range(start, today)
        except Exception:
            pass
        try:
            await strava.sync_range(start, today)
        except Exception:
            pass
        recompute_analytics_and_insights(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    settings = get_settings()
    if settings.enable_scheduler:
        scheduler.add_job(
            scheduled_recent_sync,
            "interval",
            minutes=settings.sync_interval_minutes,
            id="betterrun_recent_sync",
            replace_existing=True,
        )
        scheduler.start()
    yield
    if scheduler.running:
        scheduler.shutdown(wait=False)


app = FastAPI(
    title="Betterrun API",
    version="0.1.0",
    description="Personal Health & Training Monitoring API (Garmin Personal API + Strava API v3)",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PUBLIC_PATHS = {
    "/health",
    "/api/v1/auth/strava/callback",
    "/api/v1/webhooks/strava",
}


@app.middleware("http")
async def api_key_guard(request: Request, call_next):
    api_key = get_settings().app_api_key.strip()
    if api_key and request.method != "OPTIONS" and request.url.path not in PUBLIC_PATHS:
        provided = request.headers.get("X-API-Key", "").strip()
        if provided != api_key:
            return JSONResponse(status_code=401, content={"detail": "Invalid or missing X-API-Key"})
    return await call_next(request)

app.include_router(dashboard.router, prefix="/api/v1")
app.include_router(sync.router, prefix="/api/v1")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "app": "Betterrun"}
