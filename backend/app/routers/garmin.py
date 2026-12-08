from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Activity, DailyHealthMetric
from app.schemas import GarminConnectRequest, GarminStatusOut, GarminSyncRequest
from app.services.garmin_personal_service import GarminPersonalService

router = APIRouter(prefix="/api/v1/garmin", tags=["Garmin & Provider Keys"])


@router.get("/status", response_model=GarminStatusOut)
def get_garmin_status(db: Session = Depends(get_db)) -> dict[str, Any]:
    return GarminPersonalService(db).get_status()


@router.post("/connect", response_model=GarminStatusOut)
def connect_keys(
    payload: GarminConnectRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    service = GarminPersonalService(db)
    service.save_keys(
        garmin_key=payload.garmin_personal_api_key,
        gemini_key=payload.gemini_api_key,
        anthropic_key=payload.anthropic_api_key,
    )
    return service.get_status()


@router.post("/sync")
async def sync_garmin(
    payload: GarminSyncRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    service = GarminPersonalService(db)
    end_date = date.today()
    start_date = end_date - timedelta(days=payload.days - 1)
    try:
        counts = await service.sync_historical_range(start_date=start_date, end_date=end_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Garmin Personal API mengembalikan status {exc.response.status_code}. Periksa API key Anda.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Gagal menyinkronkan data dari Garmin Personal API: {exc}",
        ) from exc

    return {
        "health_days": counts["health_days"],
        "activities": counts["activities"],
        "message": (
            f"Berhasil menyinkronkan {counts['health_days']} hari metrik kesehatan "
            f"dan {counts['activities']} aktivitas dari Garmin."
        ),
    }


@router.post("/seed-demo")
def seed_demo(db: Session = Depends(get_db)) -> dict[str, Any]:
    from app.seed_demo import seed_demo_data

    result = seed_demo_data(db)
    if isinstance(result, dict):
        health_days = int(
            result.get("health_days", db.query(DailyHealthMetric).count())
        )
        activities = int(result.get("activities", db.query(Activity).count()))
        message = str(
            result.get(
                "message",
                f"Data demo Garmin berhasil dimuat ({health_days} hari kesehatan, {activities} aktivitas).",
            )
        )
        return {
            "status": str(result.get("status", "ok")),
            "health_days": health_days,
            "activities": activities,
            "message": message,
        }

    health_days = db.query(DailyHealthMetric).count()
    activities = db.query(Activity).count()
    return {
        "status": "ok",
        "health_days": health_days,
        "activities": activities,
        "message": f"Data demo Garmin berhasil dimuat ({health_days} hari kesehatan, {activities} aktivitas).",
    }
