"""Lightweight Supabase Auth REST client using Python stdlib (no extra dependencies)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from config import Config


def is_supabase_configured() -> bool:
    """Return True if SUPABASE_URL and SUPABASE_ANON_KEY are configured."""
    return bool(Config.SUPABASE_URL and Config.SUPABASE_ANON_KEY)


def _supabase_request(
    path: str,
    method: str = "POST",
    payload: dict[str, Any] | None = None,
    bearer_token: str | None = None,
) -> tuple[bool, dict[str, Any]]:
    """Send an HTTP request to Supabase GoTrue Auth REST API."""
    url = f"{Config.SUPABASE_URL}{path}"
    headers = {
        "apikey": Config.SUPABASE_ANON_KEY,
        "Content-Type": "application/json",
    }
    if bearer_token:
        headers["Authorization"] = f"Bearer {bearer_token}"

    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            body = resp.read().decode("utf-8")
            return True, json.loads(body) if body else {}
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            err_json = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            err_json = {"msg": raw or str(err)}
        msg = (
            err_json.get("error_description")
            or err_json.get("msg")
            or err_json.get("message")
            or f"HTTP {err.code}"
        )
        return False, {"error": msg, "status": err.code}
    except urllib.error.URLError as err:
        return False, {"error": f"Unable to reach Supabase Auth: {err.reason}", "status": 503}


def supabase_sign_up(
    email: str,
    password: str,
    full_name: str,
    role: str,
) -> tuple[bool, dict[str, Any]]:
    """Register a user in Supabase Auth."""
    return _supabase_request(
        "/auth/v1/signup",
        method="POST",
        payload={
            "email": email,
            "password": password,
            "data": {"full_name": full_name, "role": role},
        },
    )


def supabase_sign_in(email: str, password: str) -> tuple[bool, dict[str, Any]]:
    """Authenticate email & password via Supabase Auth."""
    return _supabase_request(
        "/auth/v1/token?grant_type=password",
        method="POST",
        payload={"email": email, "password": password},
    )


def supabase_get_user(access_token: str) -> tuple[bool, dict[str, Any]]:
    """Verify a Supabase JWT access token by fetching the authenticated user."""
    return _supabase_request(
        "/auth/v1/user",
        method="GET",
        bearer_token=access_token,
    )
