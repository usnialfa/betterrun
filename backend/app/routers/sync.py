from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal, get_db
from app.models import ProviderConnection
from app.schemas import BackfillRequest, GarminKeyRequest, ProviderStatusOut
from app.services.analytics_service import recompute_analytics_and_insights
from app.services.garmin_service import GarminPersonalService
from app.services.strava_service import StravaService

router = APIRouter(tags=["sync"])


@router.get("/sync/status", response_model=list[ProviderStatusOut])
def get_sync_status(db: Session = Depends(get_db)) -> list[ProviderStatusOut]:
    settings = get_settings()
    existing = {c.provider: c for c in db.scalars(select(ProviderConnection)).all()}

    results: list[ProviderStatusOut] = []
    for provider in ("garmin", "strava"):
        conn = existing.get(provider)
        if conn:
            results.append(
                ProviderStatusOut(
                    provider=provider,
                    is_connected=conn.is_connected,
                    last_synced_at=conn.last_synced_at,
                    backfill_oldest_date=conn.backfill_oldest_date,
                    sync_status=conn.sync_status,
                    last_error=conn.last_error,
                )
            )
        else:
            results.append(
                ProviderStatusOut(
                    provider=provider,
                    is_connected=bool(settings.garmin_personal_api_key) if provider == "garmin" else False,
                    sync_status="idle",
                )
            )
    return results


@router.post("/auth/garmin/key", response_model=ProviderStatusOut)
def configure_garmin_key(payload: GarminKeyRequest, db: Session = Depends(get_db)) -> ProviderStatusOut:
    svc = GarminPersonalService(db)
    conn = svc.save_personal_api_key(payload.personal_api_key)
    return ProviderStatusOut(
        provider=conn.provider,
        is_connected=conn.is_connected,
        last_synced_at=conn.last_synced_at,
        backfill_oldest_date=conn.backfill_oldest_date,
        sync_status=conn.sync_status,
        last_error=conn.last_error,
    )


@router.get("/auth/strava/authorize")
def get_strava_authorize_url(db: Session = Depends(get_db)) -> dict[str, str]:
    svc = StravaService(db)
    try:
        return {"authorize_url": svc.build_authorize_url()}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/auth/strava/callback")
async def strava_oauth_callback(code: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    svc = StravaService(db)
    conn = await svc.exchange_code(code)
    return {"status": "connected", "provider": "strava", "athlete_id": conn.external_athlete_id}


@router.post("/sync/now")
async def trigger_recent_sync(db: Session = Depends(get_db)) -> dict[str, Any]:
    today = date.today()
    start = today - timedelta(days=7)
    summary: dict[str, Any] = {}

    for name, cls in (("garmin", GarminPersonalService), ("strava", StravaService)):
        try:
            summary[name] = await cls(db).sync_range(start, today)
        except Exception as exc:
            summary[name] = {"error": str(exc)}

    summary["analytics"] = recompute_analytics_and_insights(db)
    return summary


async def _run_backfill_task(provider: str, days: int) -> None:
    today = date.today()
    start = today - timedelta(days=days)
    db = SessionLocal()
    try:
        if provider in ("garmin", "all"):
            try:
                await GarminPersonalService(db).sync_range(start, today)
            except Exception:
                pass
        if provider in ("strava", "all"):
            try:
                await StravaService(db).sync_range(start, today)
            except Exception:
                pass
        recompute_analytics_and_insights(db, lookback_days=max(90, days))
    finally:
        db.close()


@router.post("/sync/backfill")
def trigger_historical_backfill(
    payload: BackfillRequest,
    background_tasks: BackgroundTasks,
) -> dict[str, Any]:
    background_tasks.add_task(_run_backfill_task, payload.provider, payload.days)
    return {
        "status": "started",
        "provider": payload.provider,
        "days": payload.days,
        "message": f"Historical backfill untuk {payload.days} hari berjalan di background.",
    }


@router.post("/analytics/recompute")
def recompute_now(db: Session = Depends(get_db)) -> dict[str, int]:
    return recompute_analytics_and_insights(db)


@router.get("/webhooks/strava")
def verify_strava_webhook(
    hub_mode: str = Query(alias="hub.mode"),
    hub_verify_token: str = Query(alias="hub.verify_token"),
    hub_challenge: str = Query(alias="hub.challenge"),
) -> dict[str, str]:
    settings = get_settings()
    if hub_mode == "subscribe" and hub_verify_token == settings.strava_webhook_verify_token:
        return {"hub.challenge": hub_challenge}
    raise HTTPException(status_code=403, detail="Invalid Strava webhook verify token")


@router.post("/webhooks/strava")
async def receive_strava_webhook(
    event: dict[str, Any],
    background_tasks: BackgroundTasks,
) -> dict[str, str]:
    if event.get("object_type") == "activity" and event.get("aspect_type") in ("create", "update"):
        activity_id = str(event.get("object_id"))

        async def _sync_one() -> None:
            db = SessionLocal()
            try:
                await StravaService(db).sync_single_activity(activity_id)
                recompute_analytics_and_insights(db)
            finally:
                db.close()

        background_tasks.add_task(_sync_one)
    return {"status": "received"}
