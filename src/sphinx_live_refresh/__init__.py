"""Quietly reload open Sphinx and Jupyter Book HTML pages when a new build is published.

Every web HTML build ships ``live_refresh.js`` and ``live_refresh_config.js``
in ``_static/`` and writes ``_static/live_refresh.json`` with a build ID once
the build succeeds. Open pages poll that small JSON file while visible; when
the build ID changes, they reload at the next quiet moment (or immediately if
hidden) and restore the reader's scroll position.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sphinx.errors import ExtensionError

from ._config import (
    DEFAULT_BUSY_SELECTORS,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_QUIET_PERIOD,
    LiveRefreshSettings,
    resolve_settings,
)

if TYPE_CHECKING:
    from sphinx.application import Sphinx
    from sphinx.builders import Builder
    from sphinx.config import Config

__all__ = ["LiveRefreshSettings", "setup"]
__version__ = "0.1.0"

STATIC_DIR = Path(__file__).parent / "static"
SCRIPT_FILENAME = "live_refresh.js"
#: Emitted into a generated static directory at builder-inited rather than as
#: an inline script because sphinx-book-theme fingerprints static assets while
#: writing pages and emits inline scripts twice.
CONFIG_FILENAME = "live_refresh_config.js"
MANIFEST_FILENAME = "live_refresh.json"

#: Builders whose ``format`` is ``"html"`` but whose output is an offline bundle
#: or serialized fragment format rather than a web site that can poll a live server.
EXCLUDED_HTML_BUILDERS = frozenset({"epub", "epub3", "htmlhelp", "qthelp", "devhelp", "applehelp", "json", "pickle"})


def _is_web_html_builder(builder: Builder | None) -> bool:
    if builder is None or getattr(builder, "format", None) != "html":
        return False
    return getattr(builder, "name", "") not in EXCLUDED_HTML_BUILDERS


def _check_config(app: Sphinx, config: Config) -> None:
    """Validate configuration when the build starts, failing fast on bad values."""
    try:
        resolve_settings(config)
    except (TypeError, ValueError) as error:
        raise ExtensionError(f"sphinx-live-refresh: {error}") from error


def _install_assets(app: Sphinx) -> None:
    """Stage config and register static assets before pages are written."""
    if not _is_web_html_builder(app.builder):
        return
    settings = resolve_settings(app.config)
    if not settings.enabled:
        return

    generated = Path(app.doctreedir) / "_sphinx_live_refresh_static"
    generated.mkdir(parents=True, exist_ok=True)
    # Escape '<' so a downstream bundler inlining this script into <script>
    # cannot be broken out of by a '</script>' sequence inside a selector.
    payload = json.dumps(settings.to_js_config()).replace("<", "\\u003c")
    (generated / CONFIG_FILENAME).write_text(
        f"window.sphinxLiveRefreshConfig = {payload};\n",
        encoding="utf-8",
    )

    static_paths = list(app.config.html_static_path)
    for path in (str(STATIC_DIR), str(generated)):
        if path not in static_paths:
            static_paths.append(path)
    app.config.html_static_path = static_paths

    # Config first so live_refresh.js sees window.sphinxLiveRefreshConfig on load.
    app.add_js_file(CONFIG_FILENAME)
    app.add_js_file(SCRIPT_FILENAME)


def _publish_manifest(app: Sphinx, exception: Exception | None) -> None:
    """Write ``_static/live_refresh.json`` once a web HTML build succeeds."""
    if exception is not None or not _is_web_html_builder(app.builder):
        return
    settings = resolve_settings(app.config)
    if not settings.enabled:
        return

    static = Path(app.outdir, "_static")
    static.mkdir(parents=True, exist_ok=True)
    build_id = settings.build_id if settings.build_id is not None else str(time.time_ns())
    manifest = {"build": build_id}
    (static / MANIFEST_FILENAME).write_text(json.dumps(manifest) + "\n", encoding="utf-8")


def setup(app: Sphinx) -> dict[str, Any]:
    """Register the sphinx-live-refresh extension with Sphinx."""
    app.add_config_value("live_refresh_enabled", True, "html", types=(bool,))
    app.add_config_value("live_refresh_poll_interval", DEFAULT_POLL_INTERVAL, "html", types=(int, float))
    app.add_config_value("live_refresh_quiet_period", DEFAULT_QUIET_PERIOD, "html", types=(int, float))
    app.add_config_value("live_refresh_busy_selectors", DEFAULT_BUSY_SELECTORS, "html", types=(list, tuple))
    # Only written to _static/live_refresh.json at build-finished, never embedded
    # in HTML pages, so changing it does not need to trigger an HTML rebuild.
    app.add_config_value("live_refresh_build_id", None, "", types=(str, type(None)))

    app.connect("config-inited", _check_config)
    app.connect("builder-inited", _install_assets)
    app.connect("build-finished", _publish_manifest)

    return {
        "version": __version__,
        "parallel_read_safe": True,
        "parallel_write_safe": True,
    }
