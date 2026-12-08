from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Activity,
    AgentExecutionLog,
    DailyHealthMetric,
    PlannedWorkout,
    TrainingLoadDaily,
    TrainingPlan,
)
from app.schemas import (
    AthleteProfileOut,
    AthleteProfileUpdateRequest,
    DailyHealthOut,
    DashboardOverviewOut,
    PlanComplianceOut,
    StrengthAnalyticsOut,
    TrainingLoadOut,
)
from app.services.analytics_engine import (
    compute_hr_zones,
    compute_pace_zones,
    compute_plan_compliance,
    compute_readiness_breakdown,
    compute_strength_analytics,
    get_or_create_profile,
)
from app.services.garmin_personal_service import GarminPersonalService

router = APIRouter(prefix="/api/v1", tags=["Dashboard & Analytics"])


@router.get("/dashboard/overview", response_model=DashboardOverviewOut)
def get_dashboard_overview(db: Session = Depends(get_db)) -> DashboardOverviewOut:
    profile = get_or_create_profile(db)
    readiness_score, readiness_factors = compute_readiness_breakdown(db)

    latest_health = (
        db.query(DailyHealthMetric).order_by(DailyHealthMetric.metric_date.desc()).first()
    )
    latest_load = (
        db.query(TrainingLoadDaily).order_by(TrainingLoadDaily.metric_date.desc()).first()
    )

    active_plan = (
        db.query(TrainingPlan)
        .filter(TrainingPlan.status == "active")
        .order_by(TrainingPlan.id.desc())
        .first()
    )

    today_workouts: list[PlannedWorkout] = []
    if active_plan is not None:
        today_workouts = (
            db.query(PlannedWorkout)
            .filter(
                PlannedWorkout.plan_id == active_plan.id,
                PlannedWorkout.workout_date == date.today(),
            )
            .order_by(PlannedWorkout.session_order.asc())
            .all()
        )

    compliance = compute_plan_compliance(db, active_plan)
    recent_activities = (
        db.query(Activity).order_by(Activity.start_time.desc(), Activity.id.desc()).limit(10).all()
    )
    garmin_status = GarminPersonalService(db).get_status()
    recent_agent_logs = (
        db.query(AgentExecutionLog)
        .order_by(AgentExecutionLog.created_at.desc(), AgentExecutionLog.id.desc())
        .limit(6)
        .all()
    )

    return DashboardOverviewOut(
        readiness_score=readiness_score,
        readiness_factors=readiness_factors,
        today_workouts=today_workouts,
        latest_health=latest_health,
        latest_load=latest_load,
        compliance=compliance,
        recent_activities=recent_activities,
        profile=profile,
        garmin_status=garmin_status,
        recent_agent_logs=recent_agent_logs,
    )


@router.get("/profile", response_model=AthleteProfileOut)
def get_profile(db: Session = Depends(get_db)) -> AthleteProfileOut:
    return get_or_create_profile(db)


@router.put("/profile", response_model=AthleteProfileOut)
def update_profile(
    payload: AthleteProfileUpdateRequest,
    db: Session = Depends(get_db),
) -> AthleteProfileOut:
    profile = get_or_create_profile(db)
    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(profile, field, value)

    if any(k in update_data for k in ("max_hr", "resting_hr", "lthr")):
        profile.hr_zones = compute_hr_zones(profile.max_hr, profile.resting_hr, profile.lthr)
    if not profile.pace_zones:
        profile.pace_zones = compute_pace_zones(profile.vdot_estimate or 42.0)

    db.commit()
    db.refresh(profile)
    return profile


@router.get("/health/daily", response_model=list[DailyHealthOut])
def get_health_daily(
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
) -> list[DailyHealthMetric]:
    cutoff = date.today() - timedelta(days=days - 1)
    return (
        db.query(DailyHealthMetric)
        .filter(DailyHealthMetric.metric_date >= cutoff)
        .order_by(DailyHealthMetric.metric_date.asc())
        .all()
    )


@router.get("/analytics/pmc", response_model=list[TrainingLoadOut])
def get_pmc(
    days: int = Query(default=60, ge=1, le=365),
    db: Session = Depends(get_db),
) -> list[TrainingLoadDaily]:
    cutoff = date.today() - timedelta(days=days - 1)
    return (
        db.query(TrainingLoadDaily)
        .filter(TrainingLoadDaily.metric_date >= cutoff)
        .order_by(TrainingLoadDaily.metric_date.asc())
        .all()
    )


@router.get("/analytics/strength", response_model=StrengthAnalyticsOut)
def get_strength_analytics(
    days: int = Query(default=60, ge=1, le=365),
    db: Session = Depends(get_db),
) -> dict:
    return compute_strength_analytics(db, days=days)


@router.get("/analytics/compliance", response_model=PlanComplianceOut | None)
def get_plan_compliance(db: Session = Depends(get_db)) -> dict | None:
    active_plan = (
        db.query(TrainingPlan)
        .filter(TrainingPlan.status == "active")
        .order_by(TrainingPlan.id.desc())
        .first()
    )
    return compute_plan_compliance(db, active_plan)
