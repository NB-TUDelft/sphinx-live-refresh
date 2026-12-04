"""Package metadata and bundled asset checks."""

from __future__ import annotations

from importlib.metadata import distribution
from importlib.resources import files

import sphinx_live_refresh


def test_distribution_version_matches_module() -> None:
    assert distribution("sphinx-live-refresh").version == sphinx_live_refresh.__version__


def test_every_declared_entry_point_loads() -> None:
    for entry_point in distribution("sphinx-live-refresh").entry_points:
        entry_point.load()


def test_static_script_is_packaged() -> None:
    script = files("sphinx_live_refresh") / "static" / "live_refresh.js"
    assert script.is_file()
    assert "live_refresh.json" in script.read_text(encoding="utf-8")
