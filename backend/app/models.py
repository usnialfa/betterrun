from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import Date, DateTime, Float, Integer, JSON, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

# Uses JSONB on PostgreSQL (Supabase) and JSON on SQLite seamlessly.
FlexibleJSON = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ProviderConnection(Base):
    """Stores Garmin Personal API / Strava OAuth connection state & sync cursors."""

    __tablename__ = "provider_connections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(32), unique=True, index=True)  # garmin | strava
    is_connected: Mapped[bool] = mapped_column(default=False)

    # Strava OAuth2 / Garmin Bearer Token
    access_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Garmin Personal API Key (optional override if configured via UI instead of .env)
    api_key: Mapped[str | None] = mapped_column(Text, nullable=True)

    external_athlete_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    backfill_oldest_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    sync_status: Mapped[str] = mapped_column(String(32), default="idle")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class DailyHealthMetric(Base):
    """Comprehensive daily health & recovery metrics (1 row per calendar day)."""

    __tablename__ = "daily_health_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    metric_date: Mapped[date] = mapped_column(Date, unique=True, index=True)

    # Sleep metrics
    sleep_duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sleep_deep_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sleep_light_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sleep_rem_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sleep_awake_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sleep_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    avg_spo2: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_respiration_rpm: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Heart & Recovery metrics
    resting_hr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_hr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_hr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hrv_overnight_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    hrv_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    body_battery_charged: Mapped[int | None] = mapped_column(Integer, nullable=True)
    body_battery_drained: Mapped[int | None] = mapped_column(Integer, nullable=True)
    body_battery_highest: Mapped[int | None] = mapped_column(Integer, nullable=True)
    body_battery_lowest: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Stress metrics
    stress_avg: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stress_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stress_rest_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stress_low_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stress_medium_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stress_high_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Daily movement & readiness
    steps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    daily_distance_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    active_calories: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bmr_calories: Mapped[int | None] = mapped_column(Integer, nullable=True)
    moderate_intensity_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vigorous_intensity_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    floors_climbed: Mapped[float | None] = mapped_column(Float, nullable=True)
    vo2max: Mapped[float | None] = mapped_column(Float, nullable=True)
    training_readiness: Mapped[int | None] = mapped_column(Integer, nullable=True)
    training_status: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Full raw JSON payload from Garmin so no metric is ever lost
    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(FlexibleJSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Activity(Base):
    """Unified workout/training activity deduplicated across Garmin & Strava."""

    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    garmin_activity_id: Mapped[str | None] = mapped_column(String(128), unique=True, index=True, nullable=True)
    strava_activity_id: Mapped[str | None] = mapped_column(String(128), unique=True, index=True, nullable=True)
    primary_source: Mapped[str] = mapped_column(String(32), default="garmin")  # garmin | strava | merged

    sport_type: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(255))
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    # Core metrics
    duration_sec: Mapped[int] = mapped_column(Integer)
    moving_time_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    distance_m: Mapped[float] = mapped_column(Float, default=0.0)
    elevation_gain_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    calories: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Running & physiological performance metrics
    avg_pace_sec_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_pace_sec_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_hr: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_hr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    avg_cadence: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_power_w: Mapped[float | None] = mapped_column(Float, nullable=True)
    stride_length_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    ground_contact_time_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    vertical_oscillation_cm: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Training load & effect
    training_effect_aerobic: Mapped[float | None] = mapped_column(Float, nullable=True)
    training_effect_anaerobic: Mapped[float | None] = mapped_column(Float, nullable=True)
    training_load: Mapped[float | None] = mapped_column(Float, nullable=True)
    relative_effort: Mapped[float | None] = mapped_column(Float, nullable=True)
    vo2max_estimate: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Detailed structured & raw payloads
    hr_zones: Mapped[dict[str, Any] | None] = mapped_column(FlexibleJSON, nullable=True)
    laps_splits: Mapped[list[dict[str, Any]] | None] = mapped_column(FlexibleJSON, nullable=True)
    route_polyline: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_garmin_payload: Mapped[dict[str, Any] | None] = mapped_column(FlexibleJSON, nullable=True)
    raw_strava_payload: Mapped[dict[str, Any] | None] = mapped_column(FlexibleJSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class TrainingLoadDaily(Base):
    """Computed daily sports-science load & readiness series (CTL/ATL/TSB/ACWR)."""

    __tablename__ = "training_load_daily"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    metric_date: Mapped[date] = mapped_column(Date, unique=True, index=True)

    daily_load: Mapped[float] = mapped_column(Float, default=0.0)
    ctl: Mapped[float] = mapped_column(Float, default=0.0)  # Fitness (42-day EMA)
    atl: Mapped[float] = mapped_column(Float, default=0.0)  # Fatigue (7-day EMA)
    tsb: Mapped[float] = mapped_column(Float, default=0.0)  # Form (CTL - ATL)
    acwr: Mapped[float | None] = mapped_column(Float, nullable=True)  # Acute:Chronic Workload Ratio
    weekly_volume_km: Mapped[float] = mapped_column(Float, default=0.0)
    readiness_index: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 0-100 composite
    hrv_7d_avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    hrv_28d_avg: Mapped[float | None] = mapped_column(Float, nullable=True)

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Insight(Base):
    """Actionable daily insights generated from health & training metrics."""

    __tablename__ = "insights"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    metric_date: Mapped[date] = mapped_column(Date, index=True)
    category: Mapped[str] = mapped_column(String(32), index=True)  # recovery | training_load | sleep | efficiency | warning
    severity: Mapped[str] = mapped_column(String(16), default="info")  # positive | info | caution | alert
    title: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str] = mapped_column(Text)
    recommendation: Mapped[str] = mapped_column(Text)
    metrics_snapshot: Mapped[dict[str, Any] | None] = mapped_column(FlexibleJSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
