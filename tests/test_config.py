"""Unit tests for configuration parsing and validation."""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import pytest

from sphinx_live_refresh._config import (
    DEFAULT_BUSY_SELECTORS,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_QUIET_PERIOD,
    LiveRefreshSettings,
    resolve_settings,
)


def _config(**overrides) -> SimpleNamespace:
    values = {
        "live_refresh_enabled": True,
        "live_refresh_poll_interval": DEFAULT_POLL_INTERVAL,
        "live_refresh_quiet_period": DEFAULT_QUIET_PERIOD,
        "live_refresh_busy_selectors": list(DEFAULT_BUSY_SELECTORS),
        "live_refresh_build_id": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_default_settings_match_expected_defaults() -> None:
    settings = resolve_settings(_config())
    assert settings == LiveRefreshSettings(
        enabled=True,
        poll_interval=60.0,
        quiet_period=10.0,
        busy_selectors=DEFAULT_BUSY_SELECTORS,
        build_id=None,
    )
    assert settings.to_js_config() == {
        "pollMs": 60_000,
        "quietMs": 10_000,
        "busySelectors": list(DEFAULT_BUSY_SELECTORS),
    }


def test_settings_are_immutable_and_copy_input_selectors() -> None:
    selectors = [".custom-modal", "dialog[open]"]
    settings = resolve_settings(_config(live_refresh_busy_selectors=selectors))
    selectors.append(".mutated-later")

    assert settings.busy_selectors == (".custom-modal", "dialog[open]")
    with pytest.raises(dataclasses.FrozenInstanceError):
        settings.enabled = False  # type: ignore[misc]


def test_custom_valid_settings() -> None:
    settings = resolve_settings(
        _config(
            live_refresh_enabled=False,
            live_refresh_poll_interval=1.5,
            live_refresh_quiet_period=0,
            live_refresh_busy_selectors=[],
            live_refresh_build_id="commit-abc123",
        )
    )
    assert settings.enabled is False
    assert settings.poll_interval == pytest.approx(1.5)
    assert settings.quiet_period == pytest.approx(0.0)
    assert settings.busy_selectors == ()
    assert settings.build_id == "commit-abc123"
    assert settings.to_js_config() == {
        "pollMs": 1_500,
        "quietMs": 0,
        "busySelectors": [],
    }


@pytest.mark.parametrize("bad_enabled", ["true", 1, 0, None])
def test_invalid_enabled_raises(bad_enabled) -> None:
    with pytest.raises(TypeError, match="live_refresh_enabled"):
        resolve_settings(_config(live_refresh_enabled=bad_enabled))


@pytest.mark.parametrize("bad_poll", [True, False, "60"])
def test_non_numeric_poll_interval_raises(bad_poll) -> None:
    with pytest.raises(TypeError, match="live_refresh_poll_interval"):
        resolve_settings(_config(live_refresh_poll_interval=bad_poll))


@pytest.mark.parametrize("bad_poll", [0, -5, 0.5, 86_401, 1e308, float("nan"), float("inf")])
def test_out_of_range_poll_interval_raises(bad_poll) -> None:
    with pytest.raises(ValueError, match="live_refresh_poll_interval"):
        resolve_settings(_config(live_refresh_poll_interval=bad_poll))


@pytest.mark.parametrize("bad_quiet", [True, False, "10"])
def test_non_numeric_quiet_period_raises(bad_quiet) -> None:
    with pytest.raises(TypeError, match="live_refresh_quiet_period"):
        resolve_settings(_config(live_refresh_quiet_period=bad_quiet))


@pytest.mark.parametrize("bad_quiet", [-1, -0.1, 86_401, 1e308, float("nan"), float("inf")])
def test_out_of_range_quiet_period_raises(bad_quiet) -> None:
    with pytest.raises(ValueError, match="live_refresh_quiet_period"):
        resolve_settings(_config(live_refresh_quiet_period=bad_quiet))


@pytest.mark.parametrize("bad_selectors", ["dialog[open]", 123, [123]])
def test_wrong_type_busy_selectors_raises(bad_selectors) -> None:
    with pytest.raises(TypeError, match="live_refresh_busy_selectors"):
        resolve_settings(_config(live_refresh_busy_selectors=bad_selectors))


@pytest.mark.parametrize("bad_selectors", [[""], ["   "], [".valid", ""]])
def test_empty_busy_selectors_raises(bad_selectors) -> None:
    with pytest.raises(ValueError, match="live_refresh_busy_selectors"):
        resolve_settings(_config(live_refresh_busy_selectors=bad_selectors))


@pytest.mark.parametrize("bad_build_id", [123, True])
def test_wrong_type_build_id_raises(bad_build_id) -> None:
    with pytest.raises(TypeError, match="live_refresh_build_id"):
        resolve_settings(_config(live_refresh_build_id=bad_build_id))


@pytest.mark.parametrize("bad_build_id", ["", "   "])
def test_empty_build_id_raises(bad_build_id) -> None:
    with pytest.raises(ValueError, match="live_refresh_build_id"):
        resolve_settings(_config(live_refresh_build_id=bad_build_id))
