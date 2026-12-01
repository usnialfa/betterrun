from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Activity

# Tolerance for matching the same workout synced across Garmin & Strava
TIME_TOLERANCE_SECONDS = 120
DISTANCE_TOLERANCE_RATIO = 0.05


def _normalize_sport(sport: str) -> str:
    s = (sport or "other").strip().lower()
    if "run" in s:
        return "running"
    if "ride" in s or "cycl" in s or "bik" in s:
        return "cycling"
    if "swim" in s:
        return "swimming"
    if "walk" in s or "hik" in s:
        return "walking"
    if "strength" in s or "weight" in s or "gym" in s:
        return "strength"
    return s


def find_matching_activity(
    db: Session,
    *,
    start_time: datetime,
    sport_type: str,
    distance_m: float,
    garmin_activity_id: str | None = None,
    strava_activity_id: str | None = None,
) -> Activity | None:
    """Find an existing activity by external ID or fuzzy timestamp/sport/distance match."""
    if garmin_activity_id:
        existing = db.scalar(select(Activity).where(Activity.garmin_activity_id == garmin_activity_id))
        if existing:
            return existing

    if strava_activity_id:
        existing = db.scalar(select(Activity).where(Activity.strava_activity_id == strava_activity_id))
        if existing:
            return existing

    window_start = start_time - timedelta(seconds=TIME_TOLERANCE_SECONDS)
    window_end = start_time + timedelta(seconds=TIME_TOLERANCE_SECONDS)
    candidates = db.scalars(
        select(Activity).where(Activity.start_time >= window_start, Activity.start_time <= window_end)
    ).all()

    target_sport = _normalize_sport(sport_type)
    for cand in candidates:
        if _normalize_sport(cand.sport_type) != target_sport:
            continue
        if distance_m > 0 and cand.distance_m > 0:
            diff_ratio = abs(cand.distance_m - distance_m) / max(cand.distance_m, distance_m)
            if diff_ratio > DISTANCE_TOLERANCE_RATIO:
                continue
        return cand
    return None


def upsert_activity(
    db: Session,
    *,
    source: str,  # "garmin" | "strava"
    data: dict[str, Any],
) -> Activity:
    """Upsert and merge activity metrics without creating duplicates across Garmin & Strava."""
    existing = find_matching_activity(
        db,
        start_time=data["start_time"],
        sport_type=data.get("sport_type", "running"),
        distance_m=float(data.get("distance_m") or 0.0),
        garmin_activity_id=data.get("garmin_activity_id"),
        strava_activity_id=data.get("strava_activity_id"),
    )

    if not existing:
        activity = Activity(
            garmin_activity_id=data.get("garmin_activity_id"),
            strava_activity_id=data.get("strava_activity_id"),
            primary_source=source,
            sport_type=_normalize_sport(data.get("sport_type", "running")),
            name=data.get("name") or "Untitled Activity",
            start_time=data["start_time"],
            duration_sec=int(data.get("duration_sec") or 0),
            moving_time_sec=data.get("moving_time_sec"),
            distance_m=float(data.get("distance_m") or 0.0),
            elevation_gain_m=data.get("elevation_gain_m"),
            calories=data.get("calories"),
            avg_pace_sec_km=data.get("avg_pace_sec_km"),
            max_pace_sec_km=data.get("max_pace_sec_km"),
            avg_hr=data.get("avg_hr"),
            max_hr=data.get("max_hr"),
            avg_cadence=data.get("avg_cadence"),
            avg_power_w=data.get("avg_power_w"),
            stride_length_cm=data.get("stride_length_cm"),
            ground_contact_time_ms=data.get("ground_contact_time_ms"),
            vertical_oscillation_cm=data.get("vertical_oscillation_cm"),
            training_effect_aerobic=data.get("training_effect_aerobic"),
            training_effect_anaerobic=data.get("training_effect_anaerobic"),
            training_load=data.get("training_load"),
            relative_effort=data.get("relative_effort"),
            vo2max_estimate=data.get("vo2max_estimate"),
            hr_zones=data.get("hr_zones"),
            laps_splits=data.get("laps_splits"),
            route_polyline=data.get("route_polyline"),
            raw_garmin_payload=data.get("raw_garmin_payload"),
            raw_strava_payload=data.get("raw_strava_payload"),
        )
        db.add(activity)
        return activity

    # Merge strategy:
    # - Garmin takes priority for physiological & running dynamics metrics
    # - Strava takes priority for activity title, route polyline, and relative effort
    if source == "garmin":
        existing.garmin_activity_id = data.get("garmin_activity_id") or existing.garmin_activity_id
        existing.raw_garmin_payload = data.get("raw_garmin_payload") or existing.raw_garmin_payload
        garmin_priority_fields = [
            "avg_hr",
            "max_hr",
            "avg_cadence",
            "avg_power_w",
            "stride_length_cm",
            "ground_contact_time_ms",
            "vertical_oscillation_cm",
            "training_effect_aerobic",
            "training_effect_anaerobic",
            "training_load",
            "vo2max_estimate",
            "hr_zones",
            "calories",
        ]
        for field in garmin_priority_fields:
            if data.get(field) is not None:
                setattr(existing, field, data[field])
        if existing.strava_activity_id:
            existing.primary_source = "merged"
    elif source == "strava":
        existing.strava_activity_id = data.get("strava_activity_id") or existing.strava_activity_id
        existing.raw_strava_payload = data.get("raw_strava_payload") or existing.raw_strava_payload
        if data.get("name"):
            existing.name = data["name"]
        if data.get("route_polyline"):
            existing.route_polyline = data["route_polyline"]
        if data.get("relative_effort") is not None:
            existing.relative_effort = data["relative_effort"]
        if data.get("moving_time_sec") is not None:
            existing.moving_time_sec = data["moving_time_sec"]
        # Fill any missing physiology fields from Strava if Garmin didn't provide them
        for fallback_field in ["avg_hr", "max_hr", "avg_cadence", "elevation_gain_m", "avg_pace_sec_km"]:
            if getattr(existing, fallback_field) is None and data.get(fallback_field) is not None:
                setattr(existing, fallback_field, data[fallback_field])
        if existing.garmin_activity_id:
            existing.primary_source = "merged"

    return existing
