from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    Activity,
    AthleteProfile,
    DailyHealthMetric,
    PlannedWorkout,
    ProviderConnection,
    TrainingLoadDaily,
    TrainingPlan,
    utcnow,
)
from app.services.analytics_engine import (
    get_or_create_profile,
    match_activities_to_active_plan,
    recompute_analytics_and_profile,
)


def _parse_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        # Epoch ms or seconds
        ts = float(value) / 1000.0 if float(value) > 1e11 else float(value)
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    text = str(value).strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        try:
            dt = datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S")
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None


def _extract_records(payload: Any, list_keys: tuple[str, ...]) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in list_keys:
            nested = payload.get(key)
            if isinstance(nested, list):
                return [item for item in nested if isinstance(item, dict)]
        # Fallback: single summary dictionary
        if any(k in payload for k in ("calendarDate", "date", "metric_date", "startTimeGMT")):
            return [payload]
    return []


def _pick(*vals: Any) -> Any:
    """Return the first value that is not None (preserving valid 0 / 0.0)."""
    for v in vals:
        if v is not None:
            return v
    return None


def _map_sport_to_category(sport_type: str) -> str:
    low = sport_type.lower()
    if any(tok in low for tok in ("run", "trail", "treadmill", "track", "marathon")):
        return "running"
    if any(tok in low for tok in ("strength", "weight", "gym", "crossfit", "kettlebell", "hiit")):
        return "strength"
    if any(tok in low for tok in ("cycl", "bik", "spinning", "gravel", "mtb")):
        return "cycling"
    if any(tok in low for tok in ("yoga", "pilates", "mobility", "stretch", "breath", "recovery")):
        return "mobility"
    return "other"


class GarminPersonalService:
    """Client & persistence layer for Garmin Connect Personal API and AI provider keys."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()

    def _get_or_create_connection(self) -> ProviderConnection:
        conn = (
            self.db.query(ProviderConnection)
            .filter(ProviderConnection.provider == "garmin")
            .first()
        )
        if conn is None:
            conn = ProviderConnection(
                provider="garmin",
                is_connected=bool(self.settings.garmin_personal_api_key),
            )
            self.db.add(conn)
            self.db.commit()
            self.db.refresh(conn)
        return conn

    def get_status(self) -> dict[str, Any]:
        conn = (
            self.db.query(ProviderConnection)
            .filter(ProviderConnection.provider == "garmin")
            .first()
        )
        has_garmin_key = bool((conn and conn.api_key) or self.settings.garmin_personal_api_key)
        has_gemini_key = bool((conn and conn.gemini_api_key) or self.settings.gemini_api_key)
        has_anthropic_key = bool(
            (conn and conn.anthropic_api_key) or self.settings.anthropic_api_key
        )
        is_connected = bool(conn.is_connected) if conn else has_garmin_key

        return {
            "provider": "garmin",
            "is_connected": is_connected,
            "has_garmin_key": has_garmin_key,
            "has_gemini_key": has_gemini_key,
            "has_anthropic_key": has_anthropic_key,
            "gemini_large_model": self.settings.gemini_large_model,
            "gemini_small_model": self.settings.gemini_small_model,
            "claude_supervisor_model": self.settings.claude_supervisor_model,
            "last_synced_at": conn.last_synced_at if conn else None,
            "backfill_oldest_date": conn.backfill_oldest_date if conn else None,
            "sync_status": conn.sync_status if conn else "idle",
            "last_error": conn.last_error if conn else None,
        }

    def save_keys(
        self,
        garmin_key: str | None = None,
        gemini_key: str | None = None,
        anthropic_key: str | None = None,
    ) -> ProviderConnection:
        conn = self._get_or_create_connection()

        if garmin_key is not None and garmin_key.strip():
            conn.api_key = garmin_key.strip()
            conn.is_connected = True
            conn.access_token = None
            conn.token_expires_at = None
            conn.last_error = None

        if gemini_key is not None and gemini_key.strip():
            conn.gemini_api_key = gemini_key.strip()

        if anthropic_key is not None and anthropic_key.strip():
            conn.anthropic_api_key = anthropic_key.strip()

        conn.updated_at = utcnow()
        self.db.commit()
        self.db.refresh(conn)
        return conn

    def _upsert_health_day(
        self,
        cache: dict[date, DailyHealthMetric],
        metric_date: date,
    ) -> DailyHealthMetric:
        row = cache.get(metric_date)
        if row is None:
            row = (
                self.db.query(DailyHealthMetric)
                .filter(DailyHealthMetric.metric_date == metric_date)
                .first()
            )
            if row is None:
                row = DailyHealthMetric(metric_date=metric_date, raw_payload={})
                self.db.add(row)
            cache[metric_date] = row
        if row.raw_payload is None:
            row.raw_payload = {}
        return row

    async def _exchange_token(self, client: httpx.AsyncClient, api_key: str) -> tuple[str, int | None]:
        resp = await client.post(
            "/personalapitoken-service/personal-api/personal-api-key/token",
            headers={"Authorization": f"ApiKey {api_key}"},
        )
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "").lower()
        raw_text = resp.text.strip()
        token: str | None = None
        expires_in: int | None = 3600

        if "json" in content_type or raw_text.startswith("{") or raw_text.startswith("["):
            data = resp.json()
            if isinstance(data, dict):
                token = (
                    data.get("access_token")
                    or data.get("token")
                    or data.get("jwt")
                    or data.get("oauthToken")
                    or data.get("bearerToken")
                )
                if data.get("expires_in") is not None:
                    expires_in = int(data["expires_in"])
                elif data.get("expiresIn") is not None:
                    expires_in = int(data["expiresIn"])
            elif isinstance(data, str):
                token = data.strip().strip('"')
        else:
            token = raw_text.strip('"')

        if not token:
            raise ValueError("Respons token Garmin Personal API tidak menyertakan access_token.")
        return str(token), expires_in

    async def _safe_get_json(
        self,
        client: httpx.AsyncClient,
        path: str,
        headers: dict[str, str],
        params: dict[str, Any] | None = None,
    ) -> Any:
        resp = await client.get(path, headers=headers, params=params)
        if resp.status_code in (401, 403):
            resp.raise_for_status()
        if resp.status_code in (204, 404):
            return None
        if resp.status_code >= 400:
            return None
        try:
            return resp.json()
        except ValueError:
            return None

    def _purge_demo_data(self) -> None:
        """Remove seeded demo records once real Garmin data is verified."""
        self.db.query(Activity).filter(
            Activity.garmin_activity_id.like("garmin-demo-%")
        ).delete(synchronize_session=False)
        self.db.query(DailyHealthMetric).filter(
            DailyHealthMetric.raw_payload.is_(None)
        ).delete(synchronize_session=False)
        self.db.query(TrainingLoadDaily).delete(synchronize_session=False)

        demo_plans = (
            self.db.query(TrainingPlan)
            .filter(
                TrainingPlan.status == "active",
                TrainingPlan.coach_rationale.contains("VO2max ~49.4"),
            )
            .all()
        )
        for dp in demo_plans:
            dp.status = "archived"

    def _apply_daily_summary_v2(self, row: DailyHealthMetric, item: dict[str, Any]) -> None:
        """Populate DailyHealthMetric from Garmin Personal API v2 nested objects or flat v1 keys."""
        hr = item.get("heartRate") if isinstance(item.get("heartRate"), dict) else {}
        movement = item.get("movement") if isinstance(item.get("movement"), dict) else {}
        steps_obj = movement.get("steps") if isinstance(movement.get("steps"), dict) else {}
        calories = item.get("calories") if isinstance(item.get("calories"), dict) else {}
        intensity = (
            item.get("intensityMinutes") if isinstance(item.get("intensityMinutes"), dict) else {}
        )
        stress = item.get("stress") if isinstance(item.get("stress"), dict) else {}
        bb = item.get("bodyBattery") if isinstance(item.get("bodyBattery"), dict) else {}
        resp_obj = item.get("respiration") if isinstance(item.get("respiration"), dict) else {}
        spo2_obj = item.get("pulseOx") if isinstance(item.get("pulseOx"), dict) else {}

        row.resting_hr = _pick(
            hr.get("restingValue"),
            item.get("restingHeartRate"),
            item.get("resting_hr"),
            row.resting_hr,
        )
        row.min_hr = _pick(
            hr.get("minValue"),
            item.get("minHeartRate"),
            item.get("min_hr"),
            row.min_hr,
        )
        row.max_hr = _pick(
            hr.get("maxValue"),
            item.get("maxHeartRate"),
            item.get("max_hr"),
            row.max_hr,
        )
        row.body_battery_charged = _pick(
            bb.get("chargedValue"),
            item.get("bodyBatteryChargedValue"),
            item.get("body_battery_charged"),
            row.body_battery_charged,
        )
        row.body_battery_drained = _pick(
            bb.get("drainedValue"),
            item.get("bodyBatteryDrainedValue"),
            item.get("body_battery_drained"),
            row.body_battery_drained,
        )
        row.body_battery_highest = _pick(
            bb.get("maxValue"),
            item.get("bodyBatteryHighestValue"),
            item.get("body_battery_highest"),
            row.body_battery_highest,
        )
        row.body_battery_lowest = _pick(
            bb.get("minValue"),
            item.get("bodyBatteryLowestValue"),
            item.get("body_battery_lowest"),
            row.body_battery_lowest,
        )
        row.stress_avg = _pick(
            stress.get("avgLevel"),
            item.get("averageStressLevel"),
            item.get("stress_avg"),
            row.stress_avg,
        )
        row.stress_max = _pick(
            stress.get("maxLevel"),
            item.get("maxStressLevel"),
            item.get("stress_max"),
            row.stress_max,
        )
        row.steps = _pick(
            steps_obj.get("value"),
            item.get("totalSteps"),
            item.get("steps"),
            row.steps,
        )
        row.daily_distance_m = _pick(
            steps_obj.get("distanceInMeters"),
            item.get("totalDistanceMeters"),
            item.get("daily_distance_m"),
            row.daily_distance_m,
        )
        row.active_calories = _pick(
            calories.get("burnedActive"),
            item.get("activeKilocalories"),
            item.get("active_calories"),
            row.active_calories,
        )
        row.bmr_calories = _pick(
            calories.get("burnedResting"),
            item.get("bmrKilocalories"),
            item.get("bmr_calories"),
            row.bmr_calories,
        )
        row.moderate_intensity_min = _pick(
            intensity.get("moderate"),
            item.get("moderateIntensityMinutes"),
            item.get("moderate_intensity_min"),
            row.moderate_intensity_min,
        )
        row.vigorous_intensity_min = _pick(
            intensity.get("vigorous"),
            item.get("vigorousIntensityMinutes"),
            item.get("vigorous_intensity_min"),
            row.vigorous_intensity_min,
        )
        row.avg_spo2 = _pick(
            spo2_obj.get("avgValue"),
            item.get("averageSpo2"),
            item.get("avg_spo2"),
            row.avg_spo2,
        )
        row.avg_respiration_rpm = _pick(
            resp_obj.get("avgValue"),
            item.get("avgWakingRespirationValue"),
            item.get("avg_respiration_rpm"),
            row.avg_respiration_rpm,
        )
        row.training_readiness = _pick(
            item.get("trainingReadiness"),
            item.get("training_readiness"),
            row.training_readiness,
        )
        row.raw_payload = {**(row.raw_payload or {}), "daily_summary": item}

    async def sync_historical_range(self, start_date: date, end_date: date) -> dict[str, int]:
        if end_date < start_date:
            start_date, end_date = end_date, start_date

        conn = self._get_or_create_connection()
        api_key = (conn.api_key or self.settings.garmin_personal_api_key or "").strip()
        if not api_key:
            conn.sync_status = "error"
            conn.last_error = "Garmin Personal API Key belum dikonfigurasi."
            self.db.commit()
            raise ValueError("Garmin Personal API Key belum dikonfigurasi.")

        conn.sync_status = "syncing"
        conn.last_error = None
        self.db.commit()

        base_url = self.settings.garmin_api_base_url.rstrip("/")
        health_cache: dict[date, DailyHealthMetric] = {}
        touched_health_dates: set[date] = set()
        synced_activities = 0
        purged_demo = False

        def _ensure_demo_purged() -> None:
            nonlocal purged_demo
            if not purged_demo:
                self._purge_demo_data()
                purged_demo = True

        try:
            async with httpx.AsyncClient(base_url=base_url, timeout=30.0) as client:
                access_token, expires_in = await self._exchange_token(client, api_key)
                conn.access_token = access_token
                if expires_in:
                    conn.token_expires_at = utcnow() + timedelta(seconds=expires_in)
                self.db.commit()

                auth_headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/json"}

                # 1. Loop 14-day chunks across health endpoints
                chunk_start = start_date
                while chunk_start <= end_date:
                    chunk_end = min(end_date, chunk_start + timedelta(days=13))
                    s_str = chunk_start.isoformat()
                    e_str = chunk_end.isoformat()

                    # Daily summaries (v2 nested & v1 flat)
                    daily_payload = await self._safe_get_json(
                        client,
                        "/usersummary-service/v2/dailysummaries",
                        auth_headers,
                        params={"startDate": s_str, "endDate": e_str},
                    )
                    daily_records = _extract_records(
                        daily_payload, ("data", "dailySummaries", "summaries", "items")
                    )
                    if daily_records:
                        _ensure_demo_purged()
                    for item in daily_records:
                        m_date = _parse_date(
                            item.get("calendarDate") or item.get("date") or item.get("metric_date")
                        )
                        if not m_date:
                            continue
                        row = self._upsert_health_day(health_cache, m_date)
                        touched_health_dates.add(m_date)
                        self._apply_daily_summary_v2(row, item)

                    # Sleep summaries
                    sleep_payload = await self._safe_get_json(
                        client,
                        "/sleep-service/sleep/dailySleepSummariesByDate",
                        auth_headers,
                        params={"startDate": s_str, "endDate": e_str},
                    )
                    sleep_records = _extract_records(
                        sleep_payload, ("dailySleepDTOs", "sleepSummaries", "items", "data")
                    )
                    if sleep_records:
                        _ensure_demo_purged()
                    for item in sleep_records:
                        dto = item.get("dailySleepDTO") if isinstance(item.get("dailySleepDTO"), dict) else item
                        m_date = _parse_date(
                            dto.get("calendarDate") or item.get("calendarDate") or dto.get("date")
                        )
                        if not m_date:
                            continue
                        row = self._upsert_health_day(health_cache, m_date)
                        touched_health_dates.add(m_date)
                        row.sleep_duration_sec = _pick(dto.get("sleepTimeSeconds"), dto.get("sleep_duration_sec"), row.sleep_duration_sec)
                        row.sleep_deep_sec = _pick(dto.get("deepSleepSeconds"), dto.get("sleep_deep_sec"), row.sleep_deep_sec)
                        row.sleep_light_sec = _pick(dto.get("lightSleepSeconds"), dto.get("sleep_light_sec"), row.sleep_light_sec)
                        row.sleep_rem_sec = _pick(dto.get("remSleepSeconds"), dto.get("sleep_rem_sec"), row.sleep_rem_sec)
                        row.sleep_awake_sec = _pick(dto.get("awakeSleepSeconds"), dto.get("sleep_awake_sec"), row.sleep_awake_sec)
                        row.avg_spo2 = _pick(dto.get("averageSpO2Value"), row.avg_spo2)
                        row.avg_respiration_rpm = _pick(dto.get("averageRespirationValue"), row.avg_respiration_rpm)
                        scores = dto.get("sleepScores") or {}
                        overall_score = (
                            scores.get("overall", {}).get("value")
                            if isinstance(scores.get("overall"), dict)
                            else _pick(dto.get("sleepScore"), dto.get("sleep_score"))
                        )
                        if overall_score is not None:
                            row.sleep_score = int(overall_score)
                        row.raw_payload = {**(row.raw_payload or {}), "sleep": item}

                    # HRV daily
                    hrv_payload = await self._safe_get_json(
                        client,
                        f"/hrv-service/hrv/daily/{s_str}/{e_str}",
                        auth_headers,
                    )
                    for item in _extract_records(
                        hrv_payload, ("hrvSummaries", "items", "data")
                    ):
                        m_date = _parse_date(item.get("calendarDate") or item.get("date"))
                        if not m_date:
                            continue
                        row = self._upsert_health_day(health_cache, m_date)
                        touched_health_dates.add(m_date)
                        hrv_val = _pick(item.get("lastNightAvg"), item.get("weeklyAvg"), item.get("hrv_overnight_ms"))
                        if hrv_val is not None:
                            row.hrv_overnight_ms = float(hrv_val)
                        row.hrv_status = _pick(item.get("status"), item.get("hrv_status"), row.hrv_status)
                        row.raw_payload = {**(row.raw_payload or {}), "hrv": item}

                    # VO2max / MaxMet
                    maxmet_payload = await self._safe_get_json(
                        client,
                        f"/metrics-service/metrics/maxmet/daily/{s_str}/{e_str}",
                        auth_headers,
                    )
                    for item in _extract_records(
                        maxmet_payload, ("maxMetData", "items", "data")
                    ):
                        generic = item.get("generic") if isinstance(item.get("generic"), dict) else item
                        m_date = _parse_date(
                            generic.get("calendarDate") or item.get("calendarDate") or generic.get("date")
                        )
                        if not m_date:
                            continue
                        vo2 = _pick(generic.get("vo2MaxPreciseValue"), generic.get("vo2MaxValue"), item.get("vo2max"))
                        if vo2 is not None:
                            row = self._upsert_health_day(health_cache, m_date)
                            touched_health_dates.add(m_date)
                            row.vo2max = float(vo2)

                    # Weight range
                    weight_payload = await self._safe_get_json(
                        client,
                        f"/weight-service/weight/range/{s_str}/{e_str}",
                        auth_headers,
                    )
                    for item in _extract_records(
                        weight_payload, ("dailyWeightSummaries", "dateWeightList", "items", "data")
                    ):
                        m_date = _parse_date(item.get("summaryDate") or item.get("calendarDate") or item.get("date"))
                        if not m_date:
                            continue
                        weight_grams = item.get("weight")
                        weight_kg = _pick(
                            item.get("weight_kg"),
                            round(float(weight_grams) / 1000.0, 2) if weight_grams and float(weight_grams) > 250 else weight_grams,
                        )
                        if weight_kg is not None:
                            row = self._upsert_health_day(health_cache, m_date)
                            touched_health_dates.add(m_date)
                            row.weight_kg = float(weight_kg)

                    # Hydration daily
                    hydration_payload = await self._safe_get_json(
                        client,
                        f"/usersummary-service/stats/hydration/daily/{s_str}/{e_str}",
                        auth_headers,
                    )
                    for item in _extract_records(
                        hydration_payload, ("hydrationStats", "items", "data")
                    ):
                        m_date = _parse_date(item.get("calendarDate") or item.get("date"))
                        if not m_date:
                            continue
                        val_ml = _pick(item.get("valueInML"), item.get("hydration_ml"))
                        if val_ml is not None:
                            row = self._upsert_health_day(health_cache, m_date)
                            touched_health_dates.add(m_date)
                            row.hydration_ml = int(round(float(val_ml)))

                    chunk_start = chunk_end + timedelta(days=1)

                # 2. Fetch biometric heart rate zones (list of DEFAULT/RUNNING objects or dict)
                hr_zones_payload = await self._safe_get_json(
                    client,
                    "/biometric-service/heartRateZones/v2",
                    auth_headers,
                )
                if hr_zones_payload:
                    profile = get_or_create_profile(self.db)
                    selected_zone: dict[str, Any] | None = None
                    if isinstance(hr_zones_payload, dict):
                        selected_zone = hr_zones_payload
                        profile.hr_zones = hr_zones_payload
                    elif isinstance(hr_zones_payload, list):
                        dict_items = [z for z in hr_zones_payload if isinstance(z, dict)]
                        running_zone = next(
                            (z for z in dict_items if str(z.get("sport", "")).upper() == "RUNNING"),
                            None,
                        )
                        selected_zone = running_zone or (dict_items[0] if dict_items else None)
                        profile.hr_zones = {"garmin_zones": dict_items}

                    if selected_zone:
                        if selected_zone.get("maxHeartRateUsed"):
                            profile.max_hr = int(selected_zone["maxHeartRateUsed"])
                        if selected_zone.get("restingHeartRateUsed"):
                            profile.resting_hr = int(selected_zone["restingHeartRateUsed"])
                        lthr_val = _pick(
                            selected_zone.get("lactateThresholdHeartRateUsed"),
                            selected_zone.get("lactateThresholdHeartRate"),
                        )
                        if lthr_val:
                            profile.lthr = int(lthr_val)

                # 3. Paginate activities
                offset = 0
                limit = 50
                for _ in range(40):
                    act_payload = await self._safe_get_json(
                        client,
                        "/activitylist-service/activities/search/activities",
                        auth_headers,
                        params={
                            "start": offset,
                            "limit": limit,
                            "startDate": start_date.isoformat(),
                            "endDate": end_date.isoformat(),
                        },
                    )
                    records = _extract_records(act_payload, ("activities", "items", "data"))
                    if not records:
                        break

                    _ensure_demo_purged()

                    for item in records:
                        garmin_id = _pick(item.get("activityId"), item.get("garmin_activity_id"), item.get("id"))
                        if garmin_id is None:
                            continue
                        garmin_id_str = str(garmin_id)

                        act_type_obj = item.get("activityType")
                        if isinstance(act_type_obj, dict):
                            sport_type = str(act_type_obj.get("typeKey") or "other")
                        else:
                            sport_type = str(_pick(item.get("sportType"), item.get("sport_type"), act_type_obj, "other"))

                        category = _map_sport_to_category(sport_type)
                        # Prefer startTimeLocal so wall-clock date/time matches user's Garmin Connect
                        start_dt = _parse_datetime(
                            item.get("startTimeLocal")
                            or item.get("startTimeGMT")
                            or item.get("start_time")
                        ) or datetime.now(timezone.utc)

                        duration_sec = max(1, int(round(float(_pick(item.get("duration"), item.get("duration_sec"), 1)))))
                        moving_sec = _pick(item.get("movingDuration"), item.get("moving_time_sec"))
                        distance_m = float(_pick(item.get("distance"), item.get("distance_m"), 0.0))

                        avg_pace = item.get("avg_pace_sec_km")
                        if avg_pace is None and category == "running" and distance_m > 0:
                            dist_km = distance_m / 1000.0
                            avg_speed = item.get("averageSpeed")
                            if moving_sec is not None and float(moving_sec) > 0:
                                avg_pace = round(float(moving_sec) / dist_km, 1)
                            elif avg_speed is not None and float(avg_speed) > 0:
                                avg_pace = round(1000.0 / float(avg_speed), 1)
                            else:
                                avg_pace = round(duration_sec / dist_km, 1)

                        act = (
                            self.db.query(Activity)
                            .filter(Activity.garmin_activity_id == garmin_id_str)
                            .first()
                        )
                        if act is None:
                            act = Activity(
                                source="garmin",
                                garmin_activity_id=garmin_id_str,
                                category=category,
                                sport_type=sport_type,
                                name=str(item.get("activityName") or item.get("name") or sport_type.title()),
                                start_time=start_dt,
                                duration_sec=duration_sec,
                            )
                            self.db.add(act)
                        else:
                            act.category = category
                            act.sport_type = sport_type
                            act.name = str(item.get("activityName") or item.get("name") or act.name)
                            act.start_time = start_dt
                            act.duration_sec = duration_sec

                        act.moving_time_sec = int(round(float(moving_sec))) if moving_sec is not None else act.moving_time_sec
                        act.distance_m = distance_m
                        act.elevation_gain_m = _pick(item.get("elevationGain"), item.get("elevation_gain_m"))
                        act.calories = int(round(float(item["calories"]))) if item.get("calories") is not None else act.calories
                        act.avg_pace_sec_km = float(avg_pace) if avg_pace is not None else None
                        act.avg_hr = float(item["averageHR"]) if item.get("averageHR") is not None else item.get("avg_hr")
                        act.max_hr = int(round(float(item["maxHR"]))) if item.get("maxHR") is not None else item.get("max_hr")
                        act.avg_cadence = _pick(item.get("averageRunningCadenceInStepsPerMinute"), item.get("avg_cadence"))
                        act.avg_power_w = _pick(item.get("avgPower"), item.get("avg_power_w"))
                        act.training_effect_aerobic = _pick(item.get("aerobicTrainingEffect"), item.get("training_effect_aerobic"))
                        act.training_effect_anaerobic = _pick(item.get("anaerobicTrainingEffect"), item.get("training_effect_anaerobic"))
                        act.training_load = _pick(item.get("activityTrainingLoad"), item.get("training_load"))
                        if category == "strength":
                            g_sets = _pick(item.get("totalSets"), item.get("activeSets"))
                            g_reps = item.get("totalReps")
                            if g_sets is not None and not act.strength_exercises:
                                act.total_sets = int(g_sets)
                            if g_reps is not None and not act.strength_exercises:
                                act.total_reps = int(g_reps)
                        act.raw_payload = item
                        synced_activities += 1

                    if len(records) < limit:
                        break
                    offset += limit

                self.db.commit()

            # 4. Recompute analytics & auto-match plan
            recompute_analytics_and_profile(self.db)
            match_activities_to_active_plan(self.db)

            conn.is_connected = True
            conn.last_synced_at = utcnow()
            conn.sync_status = "idle"
            conn.last_error = None
            if conn.backfill_oldest_date is None or start_date < conn.backfill_oldest_date:
                conn.backfill_oldest_date = start_date
            self.db.commit()

            return {
                "health_days": len(touched_health_dates),
                "activities": synced_activities,
            }
        except Exception as exc:
            conn.sync_status = "error"
            conn.last_error = str(exc)
            self.db.commit()
            raise
