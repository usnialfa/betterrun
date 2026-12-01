from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Activity, DailyHealthMetric, Insight, TrainingLoadDaily
from app.schemas import (
    ActivityDetailOut,
    ActivityEvaluationOut,
    ActivityOut,
    DailyHealthOut,
    InsightOut,
    TodayDashboardOut,
    TrainingLoadPointOut,
)
from app.services.analytics_service import evaluate_activity

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/today", response_model=TodayDashboardOut)
def get_today_dashboard(db: Session = Depends(get_db)) -> TodayDashboardOut:
    latest_health = db.scalar(select(DailyHealthMetric).order_by(desc(DailyHealthMetric.metric_date)).limit(1))
    latest_load = db.scalar(select(TrainingLoadDaily).order_by(desc(TrainingLoadDaily.metric_date)).limit(1))

    as_of = (
        latest_health.metric_date
        if latest_health
        else (latest_load.metric_date if latest_load else date.today())
    )

    insights = db.scalars(
        select(Insight).where(Insight.metric_date == as_of).order_by(Insight.id.asc())
    ).all()
    if not insights:
        insights = db.scalars(select(Insight).order_by(desc(Insight.metric_date)).limit(5)).all()

    recent_activities = db.scalars(select(Activity).order_by(desc(Activity.start_time)).limit(10)).all()

    return TodayDashboardOut(
        as_of_date=as_of,
        health=DailyHealthOut.model_validate(latest_health) if latest_health else None,
        training_load=TrainingLoadPointOut.model_validate(latest_load) if latest_load else None,
        insights=[InsightOut.model_validate(i) for i in insights],
        recent_activities=[ActivityOut.model_validate(a) for a in recent_activities],
    )


@router.get("/activities", response_model=list[ActivityOut])
def list_activities(
    limit: int = Query(default=30, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    sport_type: str | None = None,
    db: Session = Depends(get_db),
) -> list[ActivityOut]:
    stmt = select(Activity).order_by(desc(Activity.start_time))
    if sport_type:
        stmt = stmt.where(Activity.sport_type == sport_type.lower())
    rows = db.scalars(stmt.offset(offset).limit(limit)).all()
    return [ActivityOut.model_validate(r) for r in rows]


@router.get("/activities/{activity_id}", response_model=ActivityDetailOut)
def get_activity_detail(activity_id: int, db: Session = Depends(get_db)) -> ActivityDetailOut:
    row = db.get(Activity, activity_id)
    if not row:
        raise HTTPException(status_code=404, detail="Activity not found")
    evaluation = ActivityEvaluationOut.model_validate(evaluate_activity(db, row))
    base = ActivityOut.model_validate(row)
    return ActivityDetailOut(**base.model_dump(), evaluation=evaluation)


@router.get("/trends/health", response_model=list[DailyHealthOut])
def get_health_trends(
    days: int = Query(default=30, ge=7, le=365),
    db: Session = Depends(get_db),
) -> list[DailyHealthOut]:
    latest = db.scalar(select(DailyHealthMetric).order_by(desc(DailyHealthMetric.metric_date)).limit(1))
    end_date = latest.metric_date if latest else date.today()
    start_date = end_date - timedelta(days=days - 1)
    rows = db.scalars(
        select(DailyHealthMetric)
        .where(DailyHealthMetric.metric_date >= start_date)
        .order_by(DailyHealthMetric.metric_date.asc())
    ).all()
    return [DailyHealthOut.model_validate(r) for r in rows]


@router.get("/trends/training-load", response_model=list[TrainingLoadPointOut])
def get_training_load_trends(
    days: int = Query(default=42, ge=7, le=365),
    db: Session = Depends(get_db),
) -> list[TrainingLoadPointOut]:
    latest = db.scalar(select(TrainingLoadDaily).order_by(desc(TrainingLoadDaily.metric_date)).limit(1))
    end_date = latest.metric_date if latest else date.today()
    start_date = end_date - timedelta(days=days - 1)
    rows = db.scalars(
        select(TrainingLoadDaily)
        .where(TrainingLoadDaily.metric_date >= start_date)
        .order_by(TrainingLoadDaily.metric_date.asc())
    ).all()
    return [TrainingLoadPointOut.model_validate(r) for r in rows]


@router.get("/insights", response_model=list[InsightOut])
def list_insights(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[InsightOut]:
    rows = db.scalars(select(Insight).order_by(desc(Insight.metric_date), Insight.id.asc()).limit(limit)).all()
    return [InsightOut.model_validate(r) for r in rows]
