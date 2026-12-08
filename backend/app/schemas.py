from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrengthSetSchema(BaseModel):
    set_no: int = 1
    reps: int = Field(ge=1, le=200)
    weight_kg: float = Field(ge=0.0, le=1000.0, default=0.0)
    rpe: float | None = Field(default=None, ge=1.0, le=10.0)
    is_warmup: bool = False


class StrengthExerciseSchema(BaseModel):
    exercise_name: str = Field(min_length=1, max_length=120)
    muscle_group: str = "full_body"
    sets: list[StrengthSetSchema] = Field(default_factory=list)
    estimated_1rm_kg: float = 0.0
    tonnage_kg: float = 0.0


class ActivityCreateRequest(BaseModel):
    category: Literal["running", "strength", "cycling", "mobility", "other"] = "running"
    sport_type: str = "running"
    name: str = Field(min_length=1, max_length=255)
    start_time: datetime
    duration_sec: int = Field(gt=0)
    distance_m: float = Field(ge=0.0, default=0.0)
    elevation_gain_m: float | None = None
    calories: int | None = None
    avg_hr: float | None = None
    max_hr: int | None = None
    avg_cadence: float | None = None
    rpe: float | None = Field(default=None, ge=1.0, le=10.0)
    notes: str | None = None
    strength_exercises: list[StrengthExerciseSchema] | None = None


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    garmin_activity_id: str | None = None
    category: str
    sport_type: str
    name: str
    start_time: datetime
    duration_sec: int
    moving_time_sec: int | None = None
    distance_m: float
    elevation_gain_m: float | None = None
    calories: int | None = None
    avg_pace_sec_km: float | None = None
    avg_hr: float | None = None
    max_hr: int | None = None
    avg_cadence: float | None = None
    avg_power_w: float | None = None
    training_effect_aerobic: float | None = None
    training_effect_anaerobic: float | None = None
    training_load: float | None = None
    rpe: float | None = None
    notes: str | None = None
    strength_exercises: list[dict[str, Any]] | None = None
    total_tonnage_kg: float = 0.0
    total_sets: int = 0
    total_reps: int = 0


class DailyHealthOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    metric_date: date
    sleep_duration_sec: int | None = None
    sleep_deep_sec: int | None = None
    sleep_light_sec: int | None = None
    sleep_rem_sec: int | None = None
    sleep_awake_sec: int | None = None
    sleep_score: int | None = None
    resting_hr: int | None = None
    min_hr: int | None = None
    max_hr: int | None = None
    hrv_overnight_ms: float | None = None
    hrv_status: str | None = None
    body_battery_charged: int | None = None
    body_battery_drained: int | None = None
    body_battery_highest: int | None = None
    body_battery_lowest: int | None = None
    stress_avg: int | None = None
    stress_max: int | None = None
    steps: int | None = None
    daily_distance_m: float | None = None
    active_calories: int | None = None
    bmr_calories: int | None = None
    moderate_intensity_min: int | None = None
    vigorous_intensity_min: int | None = None
    avg_spo2: float | None = None
    avg_respiration_rpm: float | None = None
    vo2max: float | None = None
    weight_kg: float | None = None
    hydration_ml: int | None = None
    training_readiness: int | None = None


class TrainingLoadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    metric_date: date
    run_load: float
    strength_load: float
    total_load: float
    ctl: float
    atl: float
    tsb: float
    acwr: float | None = None
    monotony: float | None = None
    strain: float | None = None
    weekly_run_km: float
    weekly_strength_sessions: int
    weekly_tonnage_kg: float
    readiness_score: int | None = None
    hrv_7d_avg: float | None = None
    hrv_28d_avg: float | None = None


class AthleteProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    age: int | None = None
    weight_kg: float | None = None
    height_cm: float | None = None
    max_hr: int
    resting_hr: int
    lthr: int | None = None
    primary_goal: str
    preferred_run_days: list[int]
    preferred_strength_days: list[int]
    equipment_access: str
    injury_notes: str | None = None
    baseline_weekly_km: float
    longest_recent_run_km: float
    vo2max: float | None = None
    vdot_estimate: float
    hrv_baseline_ms: float | None = None
    avg_sleep_hours: float | None = None
    aerobic_efficiency: float | None = None
    pace_zones: dict[str, Any] | None = None
    hr_zones: dict[str, Any] | None = None


class AthleteProfileUpdateRequest(BaseModel):
    name: str | None = None
    age: int | None = None
    weight_kg: float | None = None
    height_cm: float | None = None
    max_hr: int | None = Field(default=None, ge=120, le=230)
    resting_hr: int | None = Field(default=None, ge=30, le=110)
    lthr: int | None = Field(default=None, ge=100, le=210)
    primary_goal: str | None = None
    preferred_run_days: list[int] | None = None
    preferred_strength_days: list[int] | None = None
    equipment_access: Literal["full_gym", "dumbbell_home", "bodyweight"] | None = None
    injury_notes: str | None = None


class GarminConnectRequest(BaseModel):
    garmin_personal_api_key: str | None = None
    gemini_api_key: str | None = None
    anthropic_api_key: str | None = None


class GarminSyncRequest(BaseModel):
    days: int = Field(default=30, ge=1, le=365)


class GarminStatusOut(BaseModel):
    provider: str = "garmin"
    is_connected: bool
    has_garmin_key: bool
    has_gemini_key: bool
    has_anthropic_key: bool
    gemini_large_model: str
    gemini_small_model: str
    claude_supervisor_model: str
    last_synced_at: datetime | None = None
    backfill_oldest_date: date | None = None
    sync_status: str
    last_error: str | None = None


class AuditCheckOut(BaseModel):
    check: str
    passed: bool
    detail: str


class SupervisorReviewOut(BaseModel):
    task_name: str
    task_tier: Literal["large", "small"]
    worker_model: str
    manager_model: str
    verdict: Literal["approved", "revised"]
    audit_checks: list[AuditCheckOut] = Field(default_factory=list)
    supervisor_notes: str
    latency_ms: int = 0


class PlannedWorkoutOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    workout_date: date
    session_order: int
    week_number: int
    phase: str
    day_of_week: int
    domain: str
    workout_type: str
    title: str
    description: str
    target_distance_km: float | None = None
    target_duration_min: int | None = None
    target_pace_min_sec_km: float | None = None
    target_pace_max_sec_km: float | None = None
    target_hr_zone: str | None = None
    target_rpe: float | None = None
    run_segments: list[dict[str, Any]] | None = None
    strength_prescription: list[dict[str, Any]] | None = None
    status: str
    matched_activity_id: int | None = None
    actual_distance_km: float | None = None
    actual_duration_min: int | None = None
    actual_tonnage_kg: float | None = None
    coach_adaptation_note: str | None = None


class PlannedWorkoutUpdateRequest(BaseModel):
    status: Literal["planned", "completed", "skipped", "adapted"] | None = None
    coach_adaptation_note: str | None = None


class PlanRaceCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    race_date: date
    distance_km: float = Field(gt=0.5, le=250.0)
    priority: Literal["B", "C"] = "B"
    target_time_sec: int | None = None
    notes: str | None = None


class PlanRaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    name: str
    race_date: date
    distance_km: float
    priority: str
    target_time_sec: int | None = None
    notes: str | None = None


class TrainingPlanCreateRequest(BaseModel):
    name: str | None = None
    goal_type: Literal["5k", "10k", "half_marathon", "marathon", "hybrid_fitness"] = "half_marathon"
    target_distance_km: float | None = None
    target_time_sec: int | None = None
    weeks: int | None = Field(default=None, ge=4, le=78)
    target_date: date | None = None
    run_days_per_week: int = Field(default=4, ge=2, le=6)
    strength_days_per_week: int = Field(default=2, ge=1, le=4)
    long_run_day: int = Field(default=6, ge=0, le=6)
    rest_days: list[int] = Field(default_factory=list)
    equipment_access: Literal["full_gym", "dumbbell_home", "bodyweight"] = "full_gym"
    experience_level: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    notes: str | None = None
    intermediate_races: list[PlanRaceCreateRequest] = Field(default_factory=list)


class TrainingPlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    goal_type: str
    target_distance_km: float
    target_time_sec: int | None = None
    start_date: date
    target_date: date
    weeks: int
    run_days_per_week: int
    strength_days_per_week: int
    long_run_day: int
    equipment_access: str
    experience_level: str
    current_weekly_km: float
    peak_weekly_km: float
    vdot: float
    pace_zones: dict[str, Any] | None = None
    coach_rationale: str | None = None
    supervisor_review: dict[str, Any] | None = None
    status: str
    workouts: list[PlannedWorkoutOut] = Field(default_factory=list)
    races: list[PlanRaceOut] = Field(default_factory=list)


class PlanComplianceOut(BaseModel):
    plan_id: int
    plan_name: str
    planned_runs: int
    completed_runs: int
    run_compliance_pct: float
    planned_run_km: float
    actual_run_km: float
    km_compliance_pct: float
    planned_strength_sessions: int
    completed_strength_sessions: int
    strength_compliance_pct: float
    weekly_breakdown: list[dict[str, Any]] = Field(default_factory=list)


class StrengthAnalyticsOut(BaseModel):
    total_sessions: int
    total_tonnage_kg: float
    weekly_tonnage: list[dict[str, Any]] = Field(default_factory=list)
    exercise_prs: list[dict[str, Any]] = Field(default_factory=list)


class CoachEvaluationOut(BaseModel):
    headline: str
    overall_status: Literal["optimal", "productive", "caution", "overreaching"]
    fitness_trend_summary: str
    recovery_health_summary: str
    strength_balance_summary: str
    key_findings: list[str]
    next_week_recommendations: list[str]
    supervisor_review: SupervisorReviewOut


class TodayAdaptationOut(BaseModel):
    readiness_score: int | None = None
    status: Literal["go", "caution", "adapt"]
    headline: str
    advice: str
    adapted_workouts: list[PlannedWorkoutOut] = Field(default_factory=list)
    supervisor_review: SupervisorReviewOut


class CoachChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class CoachMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    task_tier: str
    worker_model: str | None = None
    manager_model: str | None = None
    supervisor_verdict: str | None = None
    supervisor_notes: str | None = None
    created_at: datetime


class AgentExecutionLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_name: str
    task_tier: str
    worker_model: str
    manager_model: str
    verdict: str
    audit_checks: list[dict[str, Any]] | None = None
    worker_summary: str
    supervisor_notes: str
    latency_ms: int
    created_at: datetime


class DashboardOverviewOut(BaseModel):
    readiness_score: int | None = None
    readiness_factors: dict[str, Any] = Field(default_factory=dict)
    today_workouts: list[PlannedWorkoutOut] = Field(default_factory=list)
    latest_health: DailyHealthOut | None = None
    latest_load: TrainingLoadOut | None = None
    compliance: PlanComplianceOut | None = None
    recent_activities: list[ActivityOut] = Field(default_factory=list)
    profile: AthleteProfileOut
    garmin_status: GarminStatusOut
    recent_agent_logs: list[AgentExecutionLogOut] = Field(default_factory=list)


class ActivityHrZoneOut(BaseModel):
    zone: str
    label: str
    seconds: float
    pct: float


class ActivityInsightOut(BaseModel):
    category: str
    severity: Literal["positive", "info", "caution"]
    title: str
    detail: str


class ActivityDetailOut(ActivityOut):
    running_dynamics: dict[str, Any] = Field(default_factory=dict)
    fastest_splits: dict[str, float | None] = Field(default_factory=dict)
    hr_zone_distribution: list[ActivityHrZoneOut] = Field(default_factory=list)
    garmin_exercise_sets: list[dict[str, Any]] = Field(default_factory=list)
    day_context: dict[str, Any] = Field(default_factory=dict)
    aerobic_efficiency: float | None = None
    baseline_aerobic_efficiency: float | None = None
    quick_insights: list[ActivityInsightOut] = Field(default_factory=list)


class ActivityEvaluationOut(BaseModel):
    activity_id: int
    headline: str
    performance_rating: Literal["excellent", "solid", "moderate", "fatigued"]
    execution_summary: str
    physiological_impact: str
    biomechanics_or_strength_notes: str
    strengths: list[str]
    improvements: list[str]
    recovery_and_next_step: str
    supervisor_review: SupervisorReviewOut
