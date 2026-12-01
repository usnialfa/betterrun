from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import DailyHealthMetric, ProviderConnection
from app.services.dedup import upsert_activity


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


class GarminPersonalService:
    """Adapter for Garmin Connect Personal API (https://personal.connectapi.garmin.com)."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()

    def _get_or_create_connection(self) -> ProviderConnection:
        conn = self.db.scalar(select(ProviderConnection).where(ProviderConnection.provider == "garmin"))
        if not conn:
            conn = ProviderConnection(
                provider="garmin",
                is_connected=bool(self.settings.garmin_personal_api_key),
                api_key=self.settings.garmin_personal_api_key or None,
            )
            self.db.add(conn)
            self.db.flush()
        return conn

    def save_personal_api_key(self, api_key: str) -> ProviderConnection:
        conn = self._get_or_create_connection()
        conn.api_key = api_key.strip()
        conn.access_token = None
        conn.token_expires_at = None
        conn.is_connected = bool(conn.api_key)
        conn.last_error = None
        self.db.commit()
        self.db.refresh(conn)
        return conn

    def _resolve_api_key(self, conn: ProviderConnection) -> str:
        key = conn.api_key or self.settings.garmin_personal_api_key
        if not key:
            raise ValueError("Garmin Personal API key belum dikonfigurasi. Isi di .env atau halaman Sync.")
        return key

    async def _get_bearer_token(self, client: httpx.AsyncClient, conn: ProviderConnection) -> str:
        """Exchange Garmin Personal API Key for a short-lived Bearer Token."""
        now = datetime.now(timezone.utc)
        expires_at = _as_utc(conn.token_expires_at)
        if conn.access_token and expires_at and expires_at > now + timedelta(minutes=2):
            return conn.access_token

        api_key = self._resolve_api_key(conn)
        base = self.settings.garmin_api_base_url.rstrip("/")
        resp = await client.post(
            f"{base}/personalapitoken-service/personal-api/personal-api-key/token",
            headers={"Authorization": f"ApiKey {api_key}"},
            timeout=20.0,
        )
        resp.raise_for_status()

        token: str | None = None
        expires_in = 3600
        content_type = resp.headers.get("content-type", "")
        if "application/json" in content_type:
            payload = resp.json()
            if isinstance(payload, dict):
                token = (
                    payload.get("access_token")
                    or payload.get("token")
                    or payload.get("jwt")
                    or payload.get("bearerToken")
                )
                expires_in = int(payload.get("expires_in") or payload.get("expiresIn") or 3600)
            elif isinstance(payload, str):
                token = payload
        else:
            token = resp.text.strip().strip('"')

        if not token:
            raise RuntimeError(f"Response token Garmin Personal API tidak berisi token: {resp.text[:200]}")

        conn.access_token = token
        conn.token_expires_at = now + timedelta(seconds=expires_in)
        conn.is_connected = True
        return token

    async def sync_range(self, start_date: date, end_date: date) -> dict[str, int]:
        """Pull daily health summaries, sleep, HRV, and activities from Garmin Personal API."""
        conn = self._get_or_create_connection()
        conn.sync_status = "syncing"
        conn.last_error = None
        self.db.commit()

        health_count = 0
        activity_count = 0
        base = self.settings.garmin_api_base_url.rstrip("/")

        try:
            async with httpx.AsyncClient() as client:
                token = await self._get_bearer_token(client, conn)
                headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

                # 1) Pull daily summaries, sleep, and HRV in 14-day chunks
                cursor = start_date
                while cursor <= end_date:
                    chunk_end = min(cursor + timedelta(days=13), end_date)
                    s_str = cursor.isoformat()
                    e_str = chunk_end.isoformat()

                    # Daily summaries (v2)
                    d_resp = await client.get(
                        f"{base}/usersummary-service/v2/dailysummaries",
                        headers=headers,
                        params={"startDate": s_str, "endDate": e_str},
                        timeout=30.0,
                    )
                    if d_resp.status_code == 200:
                        items = d_resp.json()
                        if isinstance(items, dict):
                            items = items.get("dailySummaries") or items.get("dailies") or []
                        for item in items:
                            if isinstance(item, dict):
                                self._upsert_daily_health(item)
                                health_count += 1

                    # Sleep summaries
                    sl_resp = await client.get(
                        f"{base}/sleep-service/sleep/dailySleepSummariesByDate",
                        headers=headers,
                        params={"startDate": s_str, "endDate": e_str},
                        timeout=30.0,
                    )
                    if sl_resp.status_code == 200:
                        items = sl_resp.json()
                        if isinstance(items, dict):
                            items = items.get("dailySleepDTOs") or items.get("sleeps") or []
                        for item in items:
                            if isinstance(item, dict):
                                self._merge_sleep(item)

                    # HRV daily summaries
                    hrv_resp = await client.get(
                        f"{base}/hrv-service/hrv/daily/{s_str}/{e_str}",
                        headers=headers,
                        timeout=30.0,
                    )
                    if hrv_resp.status_code == 200:
                        payload = hrv_resp.json()
                        items = payload.get("hrvSummaries", []) if isinstance(payload, dict) else payload
                        if isinstance(items, list):
                            for item in items:
                                if isinstance(item, dict):
                                    self._merge_hrv(item)

                    cursor = chunk_end + timedelta(days=1)

                # 2) Pull activities via activitylist-service search
                start_offset = 0
                page_size = 50
                while True:
                    a_resp = await client.get(
                        f"{base}/activitylist-service/activities/search/activities",
                        headers=headers,
                        params={
                            "start": start_offset,
                            "limit": page_size,
                            "startDate": start_date.isoformat(),
                            "endDate": end_date.isoformat(),
                        },
                        timeout=30.0,
                    )
                    if a_resp.status_code != 200:
                        break
                    batch = a_resp.json()
                    if isinstance(batch, dict):
                        batch = batch.get("activities") or []
                    if not batch:
                        break
                    for item in batch:
                        if isinstance(item, dict):
                            self._ingest_activity(item)
                            activity_count += 1
                    if len(batch) < page_size:
                        break
                    start_offset += page_size

            conn.last_synced_at = datetime.now(timezone.utc)
            if conn.backfill_oldest_date is None or start_date < conn.backfill_oldest_date:
                conn.backfill_oldest_date = start_date
            conn.sync_status = "idle"
            self.db.commit()
            return {"health_days": health_count, "activities": activity_count}
        except Exception as exc:
            conn.sync_status = "error"
            conn.last_error = str(exc)
            self.db.commit()
            raise

    def _get_or_create_health_row(self, metric_date: date) -> DailyHealthMetric:
        row = self.db.scalar(select(DailyHealthMetric).where(DailyHealthMetric.metric_date == metric_date))
        if not row:
            row = DailyHealthMetric(metric_date=metric_date)
            self.db.add(row)
        return row

    def _upsert_daily_health(self, item: dict[str, Any]) -> DailyHealthMetric | None:
        day_str = item.get("calendarDate") or item.get("date")
        if not day_str:
            return None
        row = self._get_or_create_health_row(date.fromisoformat(str(day_str)[:10]))

        row.steps = item.get("totalSteps", item.get("steps", row.steps))
        row.daily_distance_m = item.get("totalDistanceMeters", item.get("distanceInMeters", row.daily_distance_m))
        row.active_calories = item.get("activeKilocalories", row.active_calories)
        row.bmr_calories = item.get("bmrKilocalories", row.bmr_calories)
        row.resting_hr = item.get("restingHeartRate", item.get("restingHeartRateInBeatsPerMinute", row.resting_hr))
        row.min_hr = item.get("minHeartRate", item.get("minHeartRateInBeatsPerMinute", row.min_hr))
        row.max_hr = item.get("maxHeartRate", item.get("maxHeartRateInBeatsPerMinute", row.max_hr))
        row.stress_avg = item.get("averageStressLevel", row.stress_avg)
        row.stress_max = item.get("maxStressLevel", row.stress_max)
        row.body_battery_charged = item.get("bodyBatteryChargedValue", row.body_battery_charged)
        row.body_battery_drained = item.get("bodyBatteryDrainedValue", row.body_battery_drained)
        row.body_battery_highest = item.get("bodyBatteryHighestValue", row.body_battery_highest)
        row.body_battery_lowest = item.get("bodyBatteryLowestValue", row.body_battery_lowest)
        row.moderate_intensity_min = item.get("moderateIntensityMinutes", row.moderate_intensity_min)
        row.vigorous_intensity_min = item.get("vigorousIntensityMinutes", row.vigorous_intensity_min)
        row.floors_climbed = item.get("floorsAscended", row.floors_climbed)
        row.avg_spo2 = item.get("averageSpo2", row.avg_spo2)
        row.avg_respiration_rpm = item.get("avgWakingRespirationValue", row.avg_respiration_rpm)
        row.raw_payload = {**(row.raw_payload or {}), "daily": item}
        return row

    def _merge_sleep(self, item: dict[str, Any]) -> None:
        day_str = item.get("calendarDate")
        if not day_str:
            return
        row = self._get_or_create_health_row(date.fromisoformat(str(day_str)[:10]))
        row.sleep_duration_sec = item.get("sleepTimeSeconds", item.get("sleepDurationInSeconds", row.sleep_duration_sec))
        row.sleep_deep_sec = item.get("deepSleepSeconds", row.sleep_deep_sec)
        row.sleep_light_sec = item.get("lightSleepSeconds", row.sleep_light_sec)
        row.sleep_rem_sec = item.get("remSleepSeconds", row.sleep_rem_sec)
        row.sleep_awake_sec = item.get("awakeSleepSeconds", row.sleep_awake_sec)
        scores = item.get("sleepScores") or {}
        overall = scores.get("overall") if isinstance(scores, dict) else None
        if isinstance(overall, dict) and overall.get("value") is not None:
            row.sleep_score = int(overall["value"])
        elif item.get("sleepScore") is not None:
            row.sleep_score = int(item["sleepScore"])
        row.raw_payload = {**(row.raw_payload or {}), "sleep": item}

    def _merge_hrv(self, item: dict[str, Any]) -> None:
        day_str = item.get("calendarDate")
        if not day_str:
            return
        row = self._get_or_create_health_row(date.fromisoformat(str(day_str)[:10]))
        if item.get("lastNightAvg") is not None:
            row.hrv_overnight_ms = float(item["lastNightAvg"])
        elif item.get("hrvOvernightAverage") is not None:
            row.hrv_overnight_ms = float(item["hrvOvernightAverage"])
        if item.get("status"):
            row.hrv_status = str(item["status"])
        row.raw_payload = {**(row.raw_payload or {}), "hrv": item}

    def _ingest_activity(self, item: dict[str, Any]) -> None:
        start_gmt = item.get("startTimeGMT")
        start_ts = item.get("startTimeInSeconds")
        if start_ts:
            start_time = datetime.fromtimestamp(int(start_ts), tz=timezone.utc)
        elif start_gmt:
            # Garmin often formats "2026-11-30 06:15:00"
            clean = str(start_gmt).replace(" ", "T").replace("Z", "+00:00")
            parsed = datetime.fromisoformat(clean)
            start_time = parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        else:
            return

        duration_sec = int(float(item.get("duration") or item.get("durationInSeconds") or 0))
        distance_m = float(item.get("distance") or item.get("distanceInMeters") or 0.0)
        avg_pace = (duration_sec / (distance_m / 1000.0)) if distance_m > 0 and duration_sec > 0 else None

        act_type = item.get("activityType")
        if isinstance(act_type, dict):
            sport_type = act_type.get("typeKey") or "running"
        else:
            sport_type = str(act_type or "running")

        upsert_activity(
            self.db,
            source="garmin",
            data={
                "garmin_activity_id": str(item.get("activityId") or item.get("summaryId")),
                "sport_type": sport_type,
                "name": item.get("activityName") or "Garmin Activity",
                "start_time": start_time,
                "duration_sec": duration_sec,
                "moving_time_sec": int(float(item["movingDuration"])) if item.get("movingDuration") else None,
                "distance_m": distance_m,
                "elevation_gain_m": item.get("elevationGain", item.get("totalElevationGainInMeters")),
                "calories": int(float(item["calories"])) if item.get("calories") else None,
                "avg_pace_sec_km": avg_pace,
                "avg_hr": item.get("averageHR", item.get("averageHeartRateInBeatsPerMinute")),
                "max_hr": int(float(item["maxHR"])) if item.get("maxHR") else item.get("maxHeartRateInBeatsPerMinute"),
                "avg_cadence": item.get("averageRunningCadenceInStepsPerMinute", item.get("averageRunCadenceInStepsPerMinute")),
                "avg_power_w": item.get("avgPower", item.get("averagePowerInWatts")),
                "stride_length_cm": item.get("avgStrideLength"),
                "ground_contact_time_ms": item.get("avgGroundContactTime"),
                "vertical_oscillation_cm": item.get("avgVerticalOscillation"),
                "training_effect_aerobic": item.get("aerobicTrainingEffect"),
                "training_effect_anaerobic": item.get("anaerobicTrainingEffect"),
                "training_load": item.get("activityTrainingLoad"),
                "vo2max_estimate": item.get("vO2MaxValue"),
                "raw_garmin_payload": item,
            },
        )
