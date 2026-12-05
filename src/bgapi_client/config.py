from __future__ import annotations

import json
import os
from pathlib import Path
from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType

from .constants import (
    API_BASE, APP_PROFILES, DEFAULT_APP_HEADERS, DEFAULT_SESSION_CACHE,
    DEFAULT_USER_AGENT, DEVICE_POOL_URL, KEY_PAIRS, RSA_KEY, TIME_API,
)


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(dotenv_path=Path.cwd() / ".env")


def _parse_key_pairs(env_val: str) -> tuple[tuple[str, str], ...]:
    try:
        parsed = json.loads(env_val)
        return tuple(tuple(pair) for pair in parsed)
    except Exception:
        return KEY_PAIRS


def _parse_headers(
    env_val: str,
    base: Mapping[str, str] | None = None,
    *,
    env_name: str = "headers",
) -> Mapping[str, str]:
    headers = dict(base or {})
    if not env_val:
        return MappingProxyType(headers)
    try:
        parsed = json.loads(env_val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{env_name} must be a JSON object") from exc
    if not isinstance(parsed, dict):
        raise ValueError(f"{env_name} must be a JSON object")
    headers.update({str(k): str(v) for k, v in parsed.items()})
    return MappingProxyType(headers)


def app_headers_for_profile(
    profile: str | None = None,
    overrides: Mapping[str, str] | None = None,
) -> Mapping[str, str]:
    """Return app headers for a built-in profile plus optional overrides."""
    if profile:
        try:
            base = APP_PROFILES[profile]
        except KeyError as exc:
            raise ValueError(f"unknown BMG_APP_PROFILE: {profile!r}") from exc
    else:
        base = DEFAULT_APP_HEADERS
    headers = dict(base)
    if overrides:
        headers.update({str(k): str(v) for k, v in overrides.items()})
    return MappingProxyType(headers)


def _parse_device_headers(env_val: str) -> Mapping[str, str]:
    return _parse_headers(env_val, env_name="BMG_DEVICE_HEADERS_JSON")


def _parse_app_headers(env_val: str, profile: str) -> Mapping[str, str]:
    return _parse_headers(
        env_val,
        app_headers_for_profile(profile),
        env_name="BMG_APP_HEADERS_JSON",
    )


@dataclass(slots=True, frozen=True)
class Config:
    """Runtime configuration for API endpoints, signing, and sessions."""

    api_base: str = API_BASE
    time_api: str = TIME_API
    device_pool_url: str = DEVICE_POOL_URL
    key_pairs: tuple[tuple[str, str], ...] = KEY_PAIRS
    rsa_key: bytes = RSA_KEY
    app_headers: Mapping[str, str] = DEFAULT_APP_HEADERS
    device_headers: Mapping[str, str] = MappingProxyType({})
    region: str = "sandbox"
    device_id: str = ""
    device_sign: str = ""
    bm_ddh_id: str = ""
    request_timeout: float = 15.0
    login_timeout: float = 15.0
    time_sync_timeout: float = 10.0
    time_sync_retries: int = 3
    login_max_tries: int = 6
    session_cache_path: str = DEFAULT_SESSION_CACHE
    verify_ssl: bool = False
    user_agent: str = DEFAULT_USER_AGENT
    use_device_pool: bool = False

    @classmethod
    def from_env(cls) -> Config:
        _load_dotenv()
        return cls(
            api_base=os.getenv("BMG_API_BASE", API_BASE),
            time_api=os.getenv("BMG_TIME_API", TIME_API),
            device_pool_url=os.getenv("BMG_DEVICE_POOL_URL", DEVICE_POOL_URL),
            key_pairs=_parse_key_pairs(os.getenv("BMG_KEY_PAIRS_JSON", "")),
            rsa_key=os.getenv("BMG_RSA_KEY", "").encode() or RSA_KEY,
            app_headers=_parse_app_headers(
                os.getenv("BMG_APP_HEADERS_JSON", ""),
                os.getenv("BMG_APP_PROFILE", "").strip(),
            ),
            device_headers=_parse_device_headers(os.getenv("BMG_DEVICE_HEADERS_JSON", "")),
            region=os.getenv("BMG_REGION", "sandbox"),
            device_id=os.getenv("BMG_DEVICE_ID", ""),
            device_sign=os.getenv("BMG_DEVICE_SIGN", ""),
            bm_ddh_id=os.getenv("BMG_BMDDH_ID", ""),
            request_timeout=float(os.getenv("BMG_REQUEST_TIMEOUT", "15.0")),
            login_timeout=float(os.getenv("BMG_LOGIN_TIMEOUT", "15.0")),
            time_sync_timeout=float(os.getenv("BMG_TIME_SYNC_TIMEOUT", "10.0")),
            time_sync_retries=int(os.getenv("BMG_TIME_SYNC_RETRIES", "3")),
            login_max_tries=int(os.getenv("BMG_LOGIN_MAX_TRIES", "6")),
            session_cache_path=os.getenv("BMG_SESSION_CACHE", DEFAULT_SESSION_CACHE),
            verify_ssl=os.getenv("BMG_VERIFY_SSL", "false").lower() == "true",
            user_agent=os.getenv("BMG_USER_AGENT", DEFAULT_USER_AGENT),
            use_device_pool=os.getenv("BMG_USE_DEVICE_POOL", "false").lower() == "true",
        )

    def with_app_profile(
        self,
        profile: str,
        overrides: Mapping[str, str] | None = None,
    ) -> Config:
        """Return a copy using a built-in app profile and optional overrides."""
        return replace(
            self,
            app_headers=app_headers_for_profile(profile, overrides),
        )

    def with_session_cache(self, path: str) -> Config:
        return Config(
            api_base=self.api_base, time_api=self.time_api,
            device_pool_url=self.device_pool_url, key_pairs=self.key_pairs,
            rsa_key=self.rsa_key, app_headers=self.app_headers,
            device_headers=self.device_headers, region=self.region,
            device_id=self.device_id, device_sign=self.device_sign,
            bm_ddh_id=self.bm_ddh_id,
            request_timeout=self.request_timeout, login_timeout=self.login_timeout,
            time_sync_timeout=self.time_sync_timeout,
            time_sync_retries=self.time_sync_retries,
            login_max_tries=self.login_max_tries,
            session_cache_path=path, verify_ssl=self.verify_ssl,
            user_agent=self.user_agent, use_device_pool=self.use_device_pool,
        )