from __future__ import annotations

import inspect
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import Activity, DailyHealthMetric, TrainingPlan
from app.services.analytics_engine import _as_utc_naive

router = APIRouter(prefix="/api/v1/export", tags=["Export"])


@router.get("/plan.ics")
def export_plan_ics(
    week: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
) -> Response:
    from app.services.export_service import build_plan_ics

    active_plan = (
        db.query(TrainingPlan)
        .options(selectinload(TrainingPlan.workouts))
        .filter(TrainingPlan.status == "active")
        .order_by(TrainingPlan.id.desc())
        .first()
    )
    if active_plan is None:
        raise HTTPException(
            status_code=404,
            detail="Belum ada rencana latihan aktif untuk diekspor ke kalender.",
        )

    sig = inspect.signature(build_plan_ics)
    if "week_number" in sig.parameters:
        ics_content = build_plan_ics(active_plan, week_number=week)
    elif "week" in sig.parameters:
        ics_content = build_plan_ics(active_plan, week=week)
    else:
        if week is not None:
            filtered = [w for w in active_plan.workouts if w.week_number == week]
            original_workouts = list(active_plan.workouts)
            try:
                active_plan.workouts = filtered
                ics_content = build_plan_ics(active_plan)
            finally:
                active_plan.workouts = original_workouts
        else:
            ics_content = build_plan_ics(active_plan)

    return Response(
        content=ics_content,
        media_type="text/calendar",
        headers={"Content-Disposition": "attachment; filename=garmin-hybrid-plan.ics"},
    )


@router.get("/weekly-summary")
def export_weekly_summary(
    target_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    from app.services.export_service import build_weekly_markdown_report

    ref_date = target_date or date.today()
    sig = inspect.signature(build_weekly_markdown_report)
    if "target_date" in sig.parameters:
        report = build_weekly_markdown_report(db, target_date=ref_date)
    else:
        report = build_weekly_markdown_report(db)

    if isinstance(report, dict) and "markdown" in report and "summary" in report:
        return report

    week_start = ref_date - timedelta(days=ref_date.weekday())
    week_end = week_start + timedelta(days=6)

    activities = [
        a
        for a in db.query(Activity).all()
        if week_start <= _as_utc_naive(a.start_time).date() <= week_end
    ]
    health_rows = (
        db.query(DailyHealthMetric)
        .filter(
            DailyHealthMetric.metric_date >= week_start,
            DailyHealthMetric.metric_date <= week_end,
        )
        .all()
    )
    runs = [a for a in activities if a.category == "running"]
    strengths = [a for a in activities if a.category == "strength"]
    sleep_vals = [h.sleep_duration_sec / 3600.0 for h in health_rows if h.sleep_duration_sec]
    hrv_vals = [h.hrv_overnight_ms for h in health_rows if h.hrv_overnight_ms is not None]

    return {
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "markdown": str(report),
        "summary": {
            "runs_completed": len(runs),
            "total_run_km": round(sum(a.distance_m / 1000.0 for a in runs), 1),
            "strength_sessions": len(strengths),
            "total_tonnage_kg": round(sum(a.total_tonnage_kg or 0.0 for a in strengths), 1),
            "avg_sleep_hours": round(sum(sleep_vals) / len(sleep_vals), 2) if sleep_vals else None,
            "avg_hrv_ms": round(sum(hrv_vals) / len(hrv_vals), 1) if hrv_vals else None,
        },
    }
