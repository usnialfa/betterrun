from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

FlexibleJSON = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ProviderConnection(Base):
    """Stores Garmin Personal API & optional AI API key overrides."""

    __tablename__ = "provider_connections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(32), unique=True, index=True, default="garmin")
    is_connected: Mapped[bool] = mapped_column(Boolean, default=False)
    api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    access_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    backfill_oldest_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    sync_status: Mapped[str] = mapped_column(String(32), default="idle")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    gemini_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    anthropic_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AthleteProfile(Base):
    """Singleton athlete physiology, preferences, and historical Garmin baseline."""

    __tablename__ = "athlete_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    name: Mapped[str] = mapped_column(String(120), default="Atlet Garmin")
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    height_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_hr: Mapped[int] = mapped_column(Integer, default=190)
    resting_hr: Mapped[int] = mapped_column(Integer, default=52)
    lthr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    primary_goal: Mapped[str] = mapped_column(String(64), default="half_marathon")
    preferred_run_days: Mapped[list[int]] = mapped_column(FlexibleJSON, default=lambda: [1, 3, 5, 6])
    preferred_strength_days: Mapped[list[int]] = mapped_column(FlexibleJSON, default=lambda: [0, 4])
    equipment_access: Mapped[str] = mapped_column(String(32), default="full_gym")  # full_gym | dumbbell_home | bodyweight
    injury_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    baseline_weekly_km: Mapped[float] = mapped_column(Float, default=20.0)
    longest_recent_run_km: Mapped[float] = mapped_column(Float, default=10.0)
    vo2max: Mapped[float | None] = mapped_column(Float, nullable=True)
    vdot_estimate: Mapped[float] = mapped_column(Float, default=42.0)
    hrv_baseline_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_sleep_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    aerobic_efficiency: Mapped[float | None] = mapped_column(Float, nullable=True)
    pace_zones: Mapped[dict[str, Any] | None] = mapped_column(FlexibleJSON, nullable=True)
    hr_zones: Mapped[dict[str, Any] | None] = mapped_column(FlexibleJSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class DailyHealthMetric(Base):
    """Comprehensive daily health & recovery metrics (1 row per calendar day)."""

    __tablename__ = "daily_health_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    metric_date: Mapped[date] = mapped_column(Date, unique=True, index=True)

    sleep_duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sleep_deep_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sleep_light_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sleep_rem_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sleep_awake_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sleep_score: Mapped[int | None] = mapped_column(Integer, nullable=True)

    resting_hr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_hr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_hr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hrv_overnight_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    hrv_status: Mapped[str | None] = mapped_column(String(32), nullable=True)

    body_battery_charged: Mapped[int | None] = mapped_column(Integer, nullable=True)
    body_battery_drained: Mapped[int | None] = mapped_column(Integer, nullable=True)
    body_battery_highest: Mapped[int | None] = mapped_column(Integer, nullable=True)
    body_battery_lowest: Mapped[int | None] = mapped_column(Integer, nullable=True)

    stress_avg: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stress_max: Mapped[int | None] = mapped_column(Integer, nullable=True)

    steps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    daily_distance_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    active_calories: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bmr_calories: Mapped[int | None] = mapped_column(Integer, nullable=True)
    moderate_intensity_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vigorous_intensity_min: Mapped[int | None] = mapped_column(Integer, nullable=True)

    avg_spo2: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_respiration_rpm: Mapped[float | None] = mapped_column(Float, nullable=True)
    vo2max: Mapped[float | None] = mapped_column(Float, nullable=True)
    weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    hydration_ml: Mapped[int | None] = mapped_column(Integer, nullable=True)
    training_readiness: Mapped[int | None] = mapped_column(Integer, nullable=True)

    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(FlexibleJSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Activity(Base):
    """Physical activity or strength session from Garmin Personal API or manual logging."""

    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(16), default="garmin")  # garmin | manual
    garmin_activity_id: Mapped[str | None] = mapped_column(String(128), unique=True, index=True, nullable=True)
    category: Mapped[str] = mapped_column(String(24), index=True, default="running")  # running | strength | cycling | mobility | other
    sport_type: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(255))
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    duration_sec: Mapped[int] = mapped_column(Integer)
    moving_time_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    distance_m: Mapped[float] = mapped_column(Float, default=0.0)
    elevation_gain_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    calories: Mapped[int | None] = mapped_column(Integer, nullable=True)

    avg_pace_sec_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_hr: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_hr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    avg_cadence: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_power_w: Mapped[float | None] = mapped_column(Float, nullable=True)

    training_effect_aerobic: Mapped[float | None] = mapped_column(Float, nullable=True)
    training_effect_anaerobic: Mapped[float | None] = mapped_column(Float, nullable=True)
    training_load: Mapped[float | None] = mapped_column(Float, nullable=True)
    rpe: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    strength_exercises: Mapped[list[dict[str, Any]] | None] = mapped_column(FlexibleJSON, nullable=True)
    total_tonnage_kg: Mapped[float] = mapped_column(Float, default=0.0)
    total_sets: Mapped[int] = mapped_column(Integer, default=0)
    total_reps: Mapped[int] = mapped_column(Integer, default=0)

    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(FlexibleJSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TrainingLoadDaily(Base):
    """Computed daily hybrid sports-science load & readiness series."""

    __tablename__ = "training_load_daily"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    metric_date: Mapped[date] = mapped_column(Date, unique=True, index=True)

    run_load: Mapped[float] = mapped_column(Float, default=0.0)
    strength_load: Mapped[float] = mapped_column(Float, default=0.0)
    total_load: Mapped[float] = mapped_column(Float, default=0.0)
    ctl: Mapped[float] = mapped_column(Float, default=0.0)
    atl: Mapped[float] = mapped_column(Float, default=0.0)
    tsb: Mapped[float] = mapped_column(Float, default=0.0)
    acwr: Mapped[float | None] = mapped_column(Float, nullable=True)
    monotony: Mapped[float | None] = mapped_column(Float, nullable=True)
    strain: Mapped[float | None] = mapped_column(Float, nullable=True)

    weekly_run_km: Mapped[float] = mapped_column(Float, default=0.0)
    weekly_strength_sessions: Mapped[int] = mapped_column(Integer, default=0)
    weekly_tonnage_kg: Mapped[float] = mapped_column(Float, default=0.0)
    readiness_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hrv_7d_avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    hrv_28d_avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class TrainingPlan(Base):
    """Periodized Hybrid Running + Strength training plan."""

    __tablename__ = "training_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200))
    goal_type: Mapped[str] = mapped_column(String(32), index=True)  # 5k | 10k | half_marathon | marathon | hybrid_fitness
    target_distance_km: Mapped[float] = mapped_column(Float, default=10.0)
    target_time_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    start_date: Mapped[date] = mapped_column(Date)
    target_date: Mapped[date] = mapped_column(Date)
    weeks: Mapped[int] = mapped_column(Integer)
    run_days_per_week: Mapped[int] = mapped_column(Integer, default=4)
    strength_days_per_week: Mapped[int] = mapped_column(Integer, default=2)
    long_run_day: Mapped[int] = mapped_column(Integer, default=6)
    equipment_access: Mapped[str] = mapped_column(String(32), default="full_gym")
    experience_level: Mapped[str] = mapped_column(String(32), default="intermediate")
    current_weekly_km: Mapped[float] = mapped_column(Float, default=20.0)
    peak_weekly_km: Mapped[float] = mapped_column(Float, default=40.0)
    vdot: Mapped[float] = mapped_column(Float, default=42.0)
    pace_zones: Mapped[dict[str, Any] | None] = mapped_column(FlexibleJSON, nullable=True)
    coach_rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    supervisor_review: Mapped[dict[str, Any] | None] = mapped_column(FlexibleJSON, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="active", index=True)  # active | archived
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    workouts: Mapped[list["PlannedWorkout"]] = relationship(
        "PlannedWorkout",
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="(PlannedWorkout.workout_date.asc(), PlannedWorkout.session_order.asc())",
    )
    races: Mapped[list["PlanRace"]] = relationship(
        "PlanRace",
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="PlanRace.race_date.asc()",
    )


class PlanRace(Base):
    """Main A-Race or intermediate B/C tune-up race inside a TrainingPlan."""

    __tablename__ = "plan_races"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("training_plans.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    race_date: Mapped[date] = mapped_column(Date, index=True)
    distance_km: Mapped[float] = mapped_column(Float)
    priority: Mapped[str] = mapped_column(String(8), default="B")  # A | B | C
    target_time_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    plan: Mapped["TrainingPlan"] = relationship("TrainingPlan", back_populates="races")


class PlannedWorkout(Base):
    """Individual Running, Strength, Mobility, or Rest session in a TrainingPlan."""

    __tablename__ = "planned_workouts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(Integer, ForeignKey("training_plans.id", ondelete="CASCADE"), index=True)
    workout_date: Mapped[date] = mapped_column(Date, index=True)
    session_order: Mapped[int] = mapped_column(Integer, default=1)
    week_number: Mapped[int] = mapped_column(Integer)
    phase: Mapped[str] = mapped_column(String(32))  # Base | Build | Peak | Recovery | Taper | Race Week
    day_of_week: Mapped[int] = mapped_column(Integer)
    domain: Mapped[str] = mapped_column(String(24), default="running")  # running | strength | mobility | rest
    workout_type: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    target_distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_pace_min_sec_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_pace_max_sec_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_hr_zone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_rpe: Mapped[float | None] = mapped_column(Float, nullable=True)
    run_segments: Mapped[list[dict[str, Any]] | None] = mapped_column(FlexibleJSON, nullable=True)
    strength_prescription: Mapped[list[dict[str, Any]] | None] = mapped_column(FlexibleJSON, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="planned")  # planned | completed | skipped | adapted
    matched_activity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actual_distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actual_tonnage_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    coach_adaptation_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    plan: Mapped["TrainingPlan"] = relationship("TrainingPlan", back_populates="workouts")


class CoachMessage(Base):
    """Multi-agent coach consultation chat history."""

    __tablename__ = "coach_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role: Mapped[str] = mapped_column(String(16))  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    task_tier: Mapped[str] = mapped_column(String(16), default="small")  # small | large
    worker_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    manager_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    supervisor_verdict: Mapped[str | None] = mapped_column(String(24), nullable=True)
    supervisor_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AgentExecutionLog(Base):
    """Audit trail of Gemini Neon/Carbon worker runs supervised by Claude Manager."""

    __tablename__ = "agent_execution_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_name: Mapped[str] = mapped_column(String(120))
    task_tier: Mapped[str] = mapped_column(String(16))  # large | small
    worker_model: Mapped[str] = mapped_column(String(64))
    manager_model: Mapped[str] = mapped_column(String(64))
    verdict: Mapped[str] = mapped_column(String(24))  # approved | revised
    audit_checks: Mapped[list[dict[str, Any]] | None] = mapped_column(FlexibleJSON, nullable=True)
    worker_summary: Mapped[str] = mapped_column(Text)
    supervisor_notes: Mapped[str] = mapped_column(Text)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
