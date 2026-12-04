"""Integration tests running real Sphinx builds."""

from __future__ import annotations

import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from sphinx.application import Sphinx
from sphinx.errors import ExtensionError
from sphinx.util.docutils import docutils_namespace

import sphinx_live_refresh


def _build(tmp_path: Path, conf: str = "", *, builder: str = "html", out_name: str = "out") -> tuple[Path, str]:
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    (src / "conf.py").write_text('extensions = ["sphinx_live_refresh"]\n' + conf, encoding="utf-8")
    (src / "index.rst").write_text("Title\n=====\n\nHello world.\n", encoding="utf-8")
    out = tmp_path / out_name
    warnings = io.StringIO()
    with docutils_namespace():
        app = Sphinx(
            str(src),
            str(src),
            str(out),
            str(tmp_path / f"doctrees-{out_name}"),
            builder,
            status=None,
            warning=warnings,
            freshenv=True,
        )
        app.build()
    return out, warnings.getvalue()


def test_html_build_links_assets_and_writes_manifest(tmp_path: Path) -> None:
    out, warnings = _build(tmp_path)
    assert warnings == ""
    static = out / "_static"

    assert (static / "live_refresh.js").is_file()
    assert (static / "live_refresh_config.js").is_file()
    manifest_path = static / "live_refresh.json"
    assert manifest_path.is_file()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert isinstance(manifest["build"], str)
    assert manifest["build"].isdigit()

    html = (out / "index.html").read_text(encoding="utf-8")
    config_pos = html.find("live_refresh_config.js")
    script_pos = html.find("live_refresh.js")
    assert config_pos != -1
    assert script_pos != -1
    assert config_pos < script_pos


def test_consecutive_builds_produce_different_build_ids(tmp_path: Path) -> None:
    out1, warnings1 = _build(tmp_path, out_name="out1")
    out2, warnings2 = _build(tmp_path, out_name="out2")
    assert warnings1 == ""
    assert warnings2 == ""

    build1 = json.loads((out1 / "_static" / "live_refresh.json").read_text(encoding="utf-8"))["build"]
    build2 = json.loads((out2 / "_static" / "live_refresh.json").read_text(encoding="utf-8"))["build"]
    assert build1 != build2


def test_custom_config_reaches_generated_assets(tmp_path: Path) -> None:
    conf = (
        "live_refresh_poll_interval = 30\n"
        "live_refresh_quiet_period = 5\n"
        'live_refresh_busy_selectors = [".my-modal"]\n'
        'live_refresh_build_id = "sha-deadbeef"\n'
    )
    out, warnings = _build(tmp_path, conf)
    assert warnings == ""
    static = out / "_static"

    config_js = (static / "live_refresh_config.js").read_text(encoding="utf-8")
    assert '"pollMs": 30000' in config_js
    assert '"quietMs": 5000' in config_js
    assert '"busySelectors": [".my-modal"]' in config_js

    manifest = json.loads((static / "live_refresh.json").read_text(encoding="utf-8"))
    assert manifest == {"build": "sha-deadbeef"}


def test_disabled_extension_emits_no_assets(tmp_path: Path) -> None:
    out, warnings = _build(tmp_path, "live_refresh_enabled = False\n")
    assert warnings == ""
    static = out / "_static"

    assert not (static / "live_refresh.js").exists()
    assert not (static / "live_refresh_config.js").exists()
    assert not (static / "live_refresh.json").exists()

    html = (out / "index.html").read_text(encoding="utf-8")
    assert "live_refresh.js" not in html
    assert "live_refresh_config.js" not in html


def test_dirhtml_and_singlehtml_builders_are_supported(tmp_path: Path) -> None:
    for builder in ("dirhtml", "singlehtml"):
        out, warnings = _build(tmp_path, builder=builder, out_name=f"out-{builder}")
        assert warnings == ""
        assert (out / "_static" / "live_refresh.js").is_file()
        assert (out / "_static" / "live_refresh_config.js").is_file()
        assert (out / "_static" / "live_refresh.json").is_file()


def test_non_html_and_excluded_html_builders_skip_live_refresh(tmp_path: Path) -> None:
    text_out, _ = _build(tmp_path, builder="text", out_name="text-out")
    assert not (text_out / "_static" / "live_refresh.json").exists()

    for builder in ("epub", "json"):
        out, _ = _build(tmp_path, builder=builder, out_name=f"{builder}-out")
        assert not (out / "_static" / "live_refresh.js").exists()
        assert not (out / "_static" / "live_refresh_config.js").exists()
        assert not (out / "_static" / "live_refresh.json").exists()


def test_config_js_escapes_script_closing_sequences(tmp_path: Path) -> None:
    out, warnings = _build(tmp_path, 'live_refresh_busy_selectors = ["[data-x=\\"</script>\\"]"]\n')
    assert warnings == ""
    config_js = (out / "_static" / "live_refresh_config.js").read_text(encoding="utf-8")
    assert "</script>" not in config_js
    assert "\\u003c/script>" in config_js


def test_install_assets_does_not_duplicate_static_paths(tmp_path: Path) -> None:
    generated = tmp_path / "doctrees" / "_sphinx_live_refresh_static"
    added_js: list[str] = []
    app = SimpleNamespace(
        doctreedir=str(tmp_path / "doctrees"),
        builder=SimpleNamespace(format="html", name="html"),
        config=SimpleNamespace(
            live_refresh_enabled=True,
            live_refresh_poll_interval=60,
            live_refresh_quiet_period=10,
            live_refresh_busy_selectors=["dialog[open]"],
            live_refresh_build_id=None,
            html_static_path=[str(sphinx_live_refresh.STATIC_DIR), str(generated)],
        ),
        add_js_file=added_js.append,
    )
    sphinx_live_refresh._install_assets(app)
    assert app.config.html_static_path == [str(sphinx_live_refresh.STATIC_DIR), str(generated)]
    assert added_js == ["live_refresh_config.js", "live_refresh.js"]


@pytest.mark.parametrize("bad_conf", ["live_refresh_poll_interval = 0\n", 'live_refresh_poll_interval = "60"\n'])
def test_invalid_config_fails_fast_with_extension_error(tmp_path: Path, bad_conf: str) -> None:
    with pytest.raises(ExtensionError, match="sphinx-live-refresh"):
        _build(tmp_path, bad_conf)


def test_build_finished_skips_manifest_on_exception(tmp_path: Path) -> None:
    app = SimpleNamespace(
        outdir=str(tmp_path),
        builder=SimpleNamespace(format="html", name="html"),
        config=SimpleNamespace(
            live_refresh_enabled=True,
            live_refresh_poll_interval=60,
            live_refresh_quiet_period=10,
            live_refresh_busy_selectors=["dialog[open]"],
            live_refresh_build_id="ok",
        ),
    )
    sphinx_live_refresh._publish_manifest(app, RuntimeError("boom"))
    assert not (tmp_path / "_static" / "live_refresh.json").exists()


def test_setup_declares_version_and_parallel_safety() -> None:
    registered_values: list[str] = []
    connected_events: list[str] = []

    class FakeApp:
        def add_config_value(self, name, default, rebuild, types=()):
            registered_values.append(name)

        def connect(self, event, callback):
            connected_events.append(event)

    meta = sphinx_live_refresh.setup(FakeApp())
    assert meta == {
        "version": sphinx_live_refresh.__version__,
        "parallel_read_safe": True,
        "parallel_write_safe": True,
    }
    assert "live_refresh_enabled" in registered_values
    assert "config-inited" in connected_events
    assert "builder-inited" in connected_events
    assert "build-finished" in connected_events
