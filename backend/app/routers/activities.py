from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Activity, PlannedWorkout
from app.schemas import ActivityCreateRequest, ActivityDetailOut, ActivityEvaluationOut, ActivityOut
from app.services.analytics_engine import (
    _as_utc_naive,
    build_activity_detail,
    compute_strength_metrics,
    match_activities_to_active_plan,
    recompute_analytics_and_profile,
)
from app.services.coach_orchestrator import evaluate_single_activity

router = APIRouter(prefix="/api/v1/activities", tags=["Activities & Strength"])


@router.get("", response_model=list[ActivityOut])
def list_activities(
    category: str | None = Query(default=None),
    days: int | None = Query(default=None, ge=1, le=365),
    db: Session = Depends(get_db),
) -> list[Activity]:
    query = db.query(Activity)
    if category and category != "all":
        query = query.filter(Activity.category == category)

    rows = query.order_by(Activity.start_time.desc(), Activity.id.desc()).all()
    if days is not None:
        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
        rows = [r for r in rows if _as_utc_naive(r.start_time) >= cutoff]
    return rows


@router.post("", response_model=ActivityOut, status_code=201)
def create_activity(
    payload: ActivityCreateRequest,
    db: Session = Depends(get_db),
) -> Activity:
    avg_pace_sec_km: float | None = None
    if payload.category == "running" and payload.distance_m > 0:
        avg_pace_sec_km = round(payload.duration_sec / (payload.distance_m / 1000.0), 1)

    raw_exercises = (
        [ex.model_dump() for ex in payload.strength_exercises]
        if payload.strength_exercises
        else None
    )
    norm_exercises, total_tonnage, total_sets, total_reps = compute_strength_metrics(
        raw_exercises
    )

    start_time = (
        payload.start_time
        if payload.start_time.tzinfo is not None
        else payload.start_time.replace(tzinfo=timezone.utc)
    )

    act = Activity(
        source="manual",
        category=payload.category,
        sport_type=payload.sport_type,
        name=payload.name.strip(),
        start_time=start_time,
        duration_sec=payload.duration_sec,
        moving_time_sec=payload.duration_sec,
        distance_m=payload.distance_m,
        elevation_gain_m=payload.elevation_gain_m,
        calories=payload.calories,
        avg_pace_sec_km=avg_pace_sec_km,
        avg_hr=payload.avg_hr,
        max_hr=payload.max_hr,
        avg_cadence=payload.avg_cadence,
        rpe=payload.rpe,
        notes=payload.notes,
        strength_exercises=norm_exercises if norm_exercises else None,
        total_tonnage_kg=total_tonnage,
        total_sets=total_sets,
        total_reps=total_reps,
    )
    db.add(act)
    db.commit()
    db.refresh(act)

    recompute_analytics_and_profile(db)
    match_activities_to_active_plan(db)
    db.refresh(act)
    return act


@router.delete("/{activity_id}")
def delete_activity(
    activity_id: int,
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    act = db.get(Activity, activity_id)
    if act is None:
        raise HTTPException(status_code=404, detail="Aktivitas tidak ditemukan.")

    matched_workouts = (
        db.query(PlannedWorkout)
        .filter(PlannedWorkout.matched_activity_id == activity_id)
        .all()
    )
    for w in matched_workouts:
        w.matched_activity_id = None
        if w.status == "completed":
            w.status = "planned"
        w.actual_distance_km = None
        w.actual_duration_min = None
        w.actual_tonnage_kg = None

    db.delete(act)
    db.commit()
    recompute_analytics_and_profile(db)
    return {"deleted": True}


@router.get("/{activity_id}/detail", response_model=ActivityDetailOut)
def get_activity_detail(
    activity_id: int,
    db: Session = Depends(get_db),
) -> dict:
    act = db.get(Activity, activity_id)
    if act is None:
        raise HTTPException(status_code=404, detail="Aktivitas tidak ditemukan.")
    return build_activity_detail(db, act)


@router.post("/{activity_id}/evaluate", response_model=ActivityEvaluationOut)
async def evaluate_activity_endpoint(
    activity_id: int,
    db: Session = Depends(get_db),
) -> ActivityEvaluationOut:
    try:
        return await evaluate_single_activity(db, activity_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
