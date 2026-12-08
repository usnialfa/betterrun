from __future__ import annotations

import base64
import hashlib
import hmac
import time

from app.config import Settings

DEFAULT_TOKEN_TTL_SECONDS = 60 * 60 * 24 * 30  # 30 days


def is_auth_enabled(settings: Settings) -> bool:
    """Return True when APP_ACCESS_PIN is configured."""
    return bool(settings.app_access_pin.strip())


def _signing_key(settings: Settings) -> bytes:
    raw = settings.app_auth_secret.strip() or f"garmin-coach::{settings.app_access_pin.strip()}"
    return raw.encode("utf-8")


def verify_pin(pin: str, settings: Settings) -> bool:
    """Constant-time comparison for the configured access PIN."""
    expected = settings.app_access_pin.strip()
    if not expected:
        return True
    return hmac.compare_digest(pin.strip(), expected)


def create_access_token(settings: Settings, ttl_seconds: int = DEFAULT_TOKEN_TTL_SECONDS) -> str:
    """Create an HMAC-signed stateless bearer token."""
    exp = int(time.time()) + ttl_seconds
    payload_bytes = f"athlete:{exp}".encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode("ascii").rstrip("=")
    sig = hmac.new(_signing_key(settings), payload_b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{sig}"


def verify_access_token(token: str, settings: Settings) -> bool:
    """Verify HMAC signature and expiration of a bearer token."""
    if not token or "." not in token:
        return False
    payload_b64, provided_sig = token.split(".", 1)
    expected_sig = hmac.new(_signing_key(settings), payload_b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        return False

    padding = "=" * (-len(payload_b64) % 4)
    try:
        payload = base64.urlsafe_b64decode(payload_b64 + padding).decode("utf-8")
        _, exp_str = payload.split(":", 1)
        return int(exp_str) > int(time.time())
    except (ValueError, UnicodeDecodeError):
        return False
