from datetime import date, datetime
from typing import Any
from pydantic import BaseModel, ConfigDict


class DailyHealthOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    metric_date: date
    sleep_duration_sec: int | None = None
    sleep_deep_sec: int | None = None
    sleep_light_sec: int | None = None
    sleep_rem_sec: int | None = None
    sleep_awake_sec: int | None = None
    sleep_score: int | None = None
    avg_spo2: float | None = None
    avg_respiration_rpm: float | None = None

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
    floors_climbed: float | None = None
    vo2max: float | None = None
    training_readiness: int | None = None
    training_status: str | None = None


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    garmin_activity_id: str | None = None
    strava_activity_id: str | None = None
    primary_source: str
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
    stride_length_cm: float | None = None
    ground_contact_time_ms: float | None = None
    vertical_oscillation_cm: float | None = None
    training_effect_aerobic: float | None = None
    training_effect_anaerobic: float | None = None
    training_load: float | None = None
    relative_effort: float | None = None
    vo2max_estimate: float | None = None
    hr_zones: dict[str, Any] | None = None
    laps_splits: list[dict[str, Any]] | None = None
    route_polyline: str | None = None


class ActivityInsightPoint(BaseModel):
    label: str
    status: str = "info"  # positive | info | caution | alert
    detail: str


class ActivityEvaluationOut(BaseModel):
    session_type: str
    intensity_zone: str
    effort_score: int | None = None
    efficiency_factor: float | None = None
    efficiency_vs_30d_pct: float | None = None
    recovery_hours_estimate: int
    headline: str
    highlights: list[ActivityInsightPoint]
    next_session_recommendation: str


class ActivityDetailOut(ActivityOut):
    evaluation: ActivityEvaluationOut


class TrainingLoadPointOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    metric_date: date
    daily_load: float
    ctl: float
    atl: float
    tsb: float
    acwr: float | None = None
    weekly_volume_km: float
    readiness_index: int | None = None
    hrv_7d_avg: float | None = None
    hrv_28d_avg: float | None = None


class InsightOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    metric_date: date
    category: str
    severity: str
    title: str
    summary: str
    recommendation: str
    metrics_snapshot: dict[str, Any] | None = None


class ProviderStatusOut(BaseModel):
    provider: str
    is_connected: bool
    last_synced_at: datetime | None = None
    backfill_oldest_date: date | None = None
    sync_status: str
    last_error: str | None = None


class TodayDashboardOut(BaseModel):
    as_of_date: date
    health: DailyHealthOut | None = None
    training_load: TrainingLoadPointOut | None = None
    insights: list[InsightOut]
    recent_activities: list[ActivityOut]


class BackfillRequest(BaseModel):
    provider: str = "all"  # garmin | strava | all
    days: int = 90


class GarminKeyRequest(BaseModel):
    personal_api_key: str
