"""Configuration schema and validation for sphinx-live-refresh."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

DEFAULT_POLL_INTERVAL: float = 60.0
DEFAULT_QUIET_PERIOD: float = 10.0
MAX_SECONDS: float = 86_400.0
DEFAULT_BUSY_SELECTORS: tuple[str, ...] = (
    "dialog[open]",
    ".thebe-cell",
    ".thebelab-cell",
    ".thebe-controls",
)


@dataclass(frozen=True)
class LiveRefreshSettings:
    """Validated, immutable extension settings for a Sphinx build."""

    enabled: bool = True
    poll_interval: float = DEFAULT_POLL_INTERVAL
    quiet_period: float = DEFAULT_QUIET_PERIOD
    busy_selectors: tuple[str, ...] = DEFAULT_BUSY_SELECTORS
    build_id: str | None = None

    def to_js_config(self) -> dict[str, Any]:
        """Serialize browser-side settings for ``live_refresh_config.js``."""
        return {
            "pollMs": round(self.poll_interval * 1000),
            "quietMs": round(self.quiet_period * 1000),
            "busySelectors": list(self.busy_selectors),
        }


def _validate_bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise TypeError(f"{name} must be a boolean, got {type(value).__name__}")
    return value


def _validate_seconds(value: Any, name: str, *, minimum: float, maximum: float = MAX_SECONDS) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number, got {type(value).__name__}")
    number = float(value)
    if not math.isfinite(number) or number < minimum or number > maximum:
        raise ValueError(f"{name} must be a finite number between {minimum:g} and {maximum:g}, got {value!r}")
    return number


def _validate_selectors(value: Any, name: str) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        raise TypeError(f"{name} must be a list or tuple of CSS selectors, got {type(value).__name__}")
    cleaned: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise TypeError(f"{name} entries must be strings, got {type(item).__name__}")
        if not item.strip():
            raise ValueError(f"{name} entries must be non-empty strings, got {item!r}")
        cleaned.append(item.strip())
    return tuple(cleaned)


def _validate_build_id(value: Any, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string or None, got {type(value).__name__}")
    if not value.strip():
        raise ValueError(f"{name} must be a non-empty string or None, got {value!r}")
    return value.strip()


def resolve_settings(config: Any) -> LiveRefreshSettings:
    """Extract and validate extension settings from a Sphinx ``Config`` object."""
    return LiveRefreshSettings(
        enabled=_validate_bool(config.live_refresh_enabled, "live_refresh_enabled"),
        poll_interval=_validate_seconds(
            config.live_refresh_poll_interval,
            "live_refresh_poll_interval",
            minimum=1.0,
        ),
        quiet_period=_validate_seconds(
            config.live_refresh_quiet_period,
            "live_refresh_quiet_period",
            minimum=0.0,
        ),
        busy_selectors=_validate_selectors(
            config.live_refresh_busy_selectors,
            "live_refresh_busy_selectors",
        ),
        build_id=_validate_build_id(
            config.live_refresh_build_id,
            "live_refresh_build_id",
        ),
    )
