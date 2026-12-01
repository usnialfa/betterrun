from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import ProviderConnection
from app.services.dedup import upsert_activity

STRAVA_AUTH_URL = "https://www.strava.com/oauth/authorize"
STRAVA_TOKEN_URL = "https://www.strava.com/oauth/token"
STRAVA_API_BASE = "https://www.strava.com/api/v3"


class StravaService:
    """Strava API v3 OAuth2, historical backfill, and webhook ingestion service."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()

    def _get_or_create_connection(self) -> ProviderConnection:
        conn = self.db.scalar(select(ProviderConnection).where(ProviderConnection.provider == "strava"))
        if not conn:
            conn = ProviderConnection(provider="strava", is_connected=False)
            self.db.add(conn)
            self.db.flush()
        return conn

    def build_authorize_url(self) -> str:
        if not self.settings.strava_client_id:
            raise ValueError("STRAVA_CLIENT_ID belum diisi di file .env")
        params = urlencode(
            {
                "client_id": self.settings.strava_client_id,
                "redirect_uri": self.settings.strava_redirect_uri,
                "response_type": "code",
                "approval_prompt": "auto",
                "scope": "read,activity:read_all,profile:read_all",
            }
        )
        return f"{STRAVA_AUTH_URL}?{params}"

    async def exchange_code(self, code: str) -> ProviderConnection:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                STRAVA_TOKEN_URL,
                data={
                    "client_id": self.settings.strava_client_id,
                    "client_secret": self.settings.strava_client_secret,
                    "code": code,
                    "grant_type": "authorization_code",
                },
                timeout=20.0,
            )
            resp.raise_for_status()
            payload = resp.json()

        conn = self._get_or_create_connection()
        conn.is_connected = True
        conn.access_token = payload["access_token"]
        conn.refresh_token = payload["refresh_token"]
        conn.token_expires_at = datetime.fromtimestamp(int(payload["expires_at"]), tz=timezone.utc)
        athlete = payload.get("athlete") or {}
        conn.external_athlete_id = str(athlete.get("id")) if athlete.get("id") else conn.external_athlete_id
        conn.last_error = None
        self.db.commit()
        self.db.refresh(conn)
        return conn

    async def _ensure_valid_token(self, client: httpx.AsyncClient, conn: ProviderConnection) -> str:
        if not conn.is_connected or not conn.refresh_token:
            raise ValueError("Akun Strava belum terhubung. Lakukan OAuth di halaman Sync.")

        now = datetime.now(timezone.utc)
        expires_at = conn.token_expires_at
        if expires_at is not None and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if conn.access_token and expires_at and expires_at > now + timedelta(minutes=5):
            return conn.access_token

        resp = await client.post(
            STRAVA_TOKEN_URL,
            data={
                "client_id": self.settings.strava_client_id,
                "client_secret": self.settings.strava_client_secret,
                "grant_type": "refresh_token",
                "refresh_token": conn.refresh_token,
            },
            timeout=20.0,
        )
        resp.raise_for_status()
        payload = resp.json()
        conn.access_token = payload["access_token"]
        conn.refresh_token = payload["refresh_token"]
        conn.token_expires_at = datetime.fromtimestamp(int(payload["expires_at"]), tz=timezone.utc)
        return conn.access_token

    async def sync_range(self, start_date: date, end_date: date) -> dict[str, int]:
        """Paginate through Strava /athlete/activities for a date range."""
        conn = self._get_or_create_connection()
        conn.sync_status = "syncing"
        conn.last_error = None
        self.db.commit()

        after_ts = int(datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc).timestamp())
        before_ts = int(datetime.combine(end_date + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc).timestamp())
        ingested = 0

        try:
            async with httpx.AsyncClient() as client:
                token = await self._ensure_valid_token(client, conn)
                headers = {"Authorization": f"Bearer {token}"}
                page = 1
                while True:
                    resp = await client.get(
                        f"{STRAVA_API_BASE}/athlete/activities",
                        headers=headers,
                        params={"after": after_ts, "before": before_ts, "per_page": 100, "page": page},
                        timeout=30.0,
                    )
                    resp.raise_for_status()
                    batch = resp.json()
                    if not batch:
                        break
                    for item in batch:
                        self._ingest_activity(item)
                        ingested += 1
                    if len(batch) < 100:
                        break
                    page += 1

            conn.last_synced_at = datetime.now(timezone.utc)
            if conn.backfill_oldest_date is None or start_date < conn.backfill_oldest_date:
                conn.backfill_oldest_date = start_date
            conn.sync_status = "idle"
            self.db.commit()
            return {"activities": ingested}
        except Exception as exc:
            conn.sync_status = "error"
            conn.last_error = str(exc)
            self.db.commit()
            raise

    async def sync_single_activity(self, strava_activity_id: str) -> None:
        """Fetch a single activity triggered by a Strava Webhook event."""
        conn = self._get_or_create_connection()
        async with httpx.AsyncClient() as client:
            token = await self._ensure_valid_token(client, conn)
            resp = await client.get(
                f"{STRAVA_API_BASE}/activities/{strava_activity_id}",
                headers={"Authorization": f"Bearer {token}"},
                timeout=20.0,
            )
            resp.raise_for_status()
            self._ingest_activity(resp.json())
        conn.last_synced_at = datetime.now(timezone.utc)
        self.db.commit()

    def _ingest_activity(self, item: dict[str, Any]) -> None:
        start_time = datetime.fromisoformat(item["start_date"].replace("Z", "+00:00"))
        elapsed_sec = int(item.get("elapsed_time") or 0)
        moving_sec = int(item.get("moving_time") or elapsed_sec)
        distance_m = float(item.get("distance") or 0.0)
        avg_pace = (moving_sec / (distance_m / 1000.0)) if distance_m > 0 and moving_sec > 0 else None
        cadence = item.get("average_cadence")
        # Strava reports running cadence as single-foot SPM; double it to match Garmin SPM
        if cadence and "run" in (item.get("sport_type") or item.get("type") or "").lower() and cadence < 120:
            cadence = cadence * 2.0

        summary_map = item.get("map") or {}
        upsert_activity(
            self.db,
            source="strava",
            data={
                "strava_activity_id": str(item["id"]),
                "sport_type": item.get("sport_type") or item.get("type") or "running",
                "name": item.get("name") or "Strava Activity",
                "start_time": start_time,
                "duration_sec": elapsed_sec,
                "moving_time_sec": moving_sec,
                "distance_m": distance_m,
                "elevation_gain_m": item.get("total_elevation_gain"),
                "calories": item.get("calories"),
                "avg_pace_sec_km": avg_pace,
                "avg_hr": item.get("average_heartrate"),
                "max_hr": int(item["max_heartrate"]) if item.get("max_heartrate") else None,
                "avg_cadence": cadence,
                "avg_power_w": item.get("average_watts"),
                "relative_effort": item.get("suffer_score"),
                "route_polyline": summary_map.get("summary_polyline") or summary_map.get("polyline"),
                "raw_strava_payload": item,
            },
        )
