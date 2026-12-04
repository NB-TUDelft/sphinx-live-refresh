"""Behavior tests for the client-side live_refresh.js script via Node.js."""

from __future__ import annotations

import json
import shutil
import subprocess
from importlib.resources import files
from typing import Any

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is required for JS behavior tests")


def _run_js_scenario(scenario_code: str) -> dict[str, Any]:
    script_source = (files("sphinx_live_refresh") / "static" / "live_refresh.js").read_text(encoding="utf-8")
    harness = f"""
const vm = require('vm');
const SCRIPT_SOURCE = {json.dumps(script_source)};

function createEnv(options = {{}}) {{
  let now = options.startTime ?? 1_000_000;
  const intervals = [];
  const winListeners = new Map();
  const docListeners = new Map();
  const storage = new Map(Object.entries(options.initialStorage ?? {{}}));
  let reloadCount = 0;
  let scrollToCalls = [];
  const fetchCalls = [];
  const fetchQueue = [...(options.fetchResponses ?? [])];

  const env = {{
    now: () => now,
    advance(ms) {{ now += ms; }},
    tickIntervals() {{
      for (const item of intervals) {{
        item.fn();
      }}
    }},
    get intervals() {{ return intervals; }},
    get reloadCount() {{ return reloadCount; }},
    get scrollToCalls() {{ return scrollToCalls; }},
    get fetchCalls() {{ return fetchCalls; }},
    get storage() {{ return Object.fromEntries(storage.entries()); }},
    state: {{
      hidden: options.hidden ?? false,
      readyState: options.readyState ?? 'complete',
      scrollY: options.scrollY ?? 0,
      activeElement: options.activeElement ?? null,
      selection: options.selection ?? '',
      matchedSelectors: new Set(options.matchedSelectors ?? []),
      querySelectorThrows: options.querySelectorThrows ?? false,
    }},
    emitWindow(type) {{
      for (const fn of winListeners.get(type) ?? []) fn();
    }},
    emitDocument(type) {{
      for (const fn of docListeners.get(type) ?? []) fn();
    }},
    pushFetch(resp) {{
      fetchQueue.push(resp);
    }},
  }};

  const DateProxy = class extends Date {{
    static now() {{ return now; }}
  }};

  const documentObj = {{
    currentScript: options.scriptSrc === null ? null : {{ src: options.scriptSrc ?? 'https://example.org/book/_static/live_refresh.js?v=abc' }},
    get hidden() {{ return env.state.hidden; }},
    get readyState() {{ return env.state.readyState; }},
    get activeElement() {{ return env.state.activeElement; }},
    querySelector(sel) {{
      if (env.state.querySelectorThrows || sel.includes('[invalid')) throw new SyntaxError('bad selector');
      for (const item of env.state.matchedSelectors) {{
        if (sel.includes(item)) return {{ selector: item }};
      }}
      return null;
    }},
    addEventListener(type, fn) {{
      if (!docListeners.has(type)) docListeners.set(type, []);
      docListeners.get(type).push(fn);
    }},
  }};

  const windowObj = {{
    get scrollY() {{ return env.state.scrollY; }},
    scrollTo(x, y) {{ scrollToCalls.push([x, y]); }},
    getSelection() {{ return env.state.selection; }},
    addEventListener(type, fn) {{
      if (!winListeners.has(type)) winListeners.set(type, []);
      winListeners.get(type).push(fn);
    }},
    sphinxLiveRefreshConfig: options.config,
  }};

  const fetchFn = async (url, init) => {{
    fetchCalls.push({{ url: String(url), init }});
    const next = fetchQueue.shift();
    if (typeof next === 'function') return await next();
    if (next instanceof Error) throw next;
    if (!next) return {{ ok: false }};
    return next;
  }};
  windowObj.fetch = fetchFn;

  const sandbox = {{
    URL,
    Date: DateProxy,
    Math,
    String,
    Array,
    JSON,
    window: windowObj,
    document: documentObj,
    location: {{
      pathname: options.pathname ?? '/book/page.html',
      reload() {{ reloadCount += 1; }},
    }},
    sessionStorage: {{
      getItem(k) {{ return storage.has(k) ? storage.get(k) : null; }},
      setItem(k, v) {{ storage.set(k, String(v)); }},
      removeItem(k) {{ storage.delete(k); }},
    }},
    fetch: fetchFn,
    setInterval(fn, ms) {{
      intervals.push({{ fn, ms }});
      return intervals.length;
    }},
  }};

  env.run = () => {{
    vm.runInNewContext(SCRIPT_SOURCE, sandbox);
  }};

  return env;
}}

const flush = () => new Promise((r) => setImmediate(r));

(async () => {{
  const result = await (async () => {{
    {scenario_code}
  }})();
  process.stdout.write(JSON.stringify(result));
}})().catch((err) => {{
  console.error(err);
  process.exit(1);
}});
"""
    proc = subprocess.run(
        ["node", "-e", harness],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert proc.returncode == 0, f"node failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
    return json.loads(proc.stdout)


def test_reloads_after_quiet_period_and_saves_scroll_position() -> None:
    result = _run_js_scenario(
        """
        const env = createEnv({
          scrollY: 420,
          fetchResponses: [
            { ok: true, json: async () => ({ build: '100' }) },
            { ok: true, json: async () => ({ build: '100' }) },
            { ok: true, json: async () => ({ build: '200' }) },
          ],
        });
        env.run();
        await flush();
        const afterInitial = { fetches: env.fetchCalls.length, reloads: env.reloadCount };

        env.advance(60_000);
        env.emitWindow('scroll');
        env.tickIntervals();
        await flush();
        const afterSameBuild = { fetches: env.fetchCalls.length, reloads: env.reloadCount };

        env.advance(60_000);
        env.emitWindow('keydown');
        env.tickIntervals();
        await flush();
        const whileActive = { fetches: env.fetchCalls.length, reloads: env.reloadCount };

        env.advance(5_000);
        env.tickIntervals();
        const stillWithinQuiet = { reloads: env.reloadCount };

        env.advance(5_000);
        env.tickIntervals();
        const afterQuiet = {
          reloads: env.reloadCount,
          storage: env.storage,
          firstUrl: env.fetchCalls[0].url,
        };
        return { afterInitial, afterSameBuild, whileActive, stillWithinQuiet, afterQuiet };
        """
    )
    assert result["afterInitial"] == {"fetches": 1, "reloads": 0}
    assert result["afterSameBuild"] == {"fetches": 2, "reloads": 0}
    assert result["whileActive"] == {"fetches": 3, "reloads": 0}
    assert result["stillWithinQuiet"] == {"reloads": 0}
    assert result["afterQuiet"]["reloads"] == 1
    assert result["afterQuiet"]["firstUrl"] == "https://example.org/book/_static/live_refresh.json"
    saved = json.loads(result["afterQuiet"]["storage"]["live-refresh:/book/page.html"])
    assert saved["y"] == 420


def test_defers_while_busy_and_reloads_when_free() -> None:
    result = _run_js_scenario(
        """
        const env = createEnv({
          activeElement: { matches: (q) => q.includes('input') },
          fetchResponses: [
            { ok: true, json: async () => ({ build: '1' }) },
            { ok: true, json: async () => ({ build: '2' }) },
          ],
        });
        env.run();
        await flush();

        env.advance(60_000);
        env.tickIntervals();
        await flush();
        const whileTyping = env.reloadCount;

        env.state.activeElement = null;
        env.state.matchedSelectors.add('.thebe-cell');
        env.tickIntervals();
        const whileThebe = env.reloadCount;

        env.state.matchedSelectors.clear();
        env.state.selection = 'highlighted text';
        env.tickIntervals();
        const whileSelected = env.reloadCount;

        env.state.selection = '';
        env.tickIntervals();
        const onceFree = env.reloadCount;

        return { whileTyping, whileThebe, whileSelected, onceFree };
        """
    )
    assert result == {"whileTyping": 0, "whileThebe": 0, "whileSelected": 0, "onceFree": 1}


def test_hidden_tab_reloads_immediately_on_visibility_change() -> None:
    result = _run_js_scenario(
        """
        const env = createEnv({
          activeElement: { matches: () => true },
          fetchResponses: [
            { ok: true, json: async () => ({ build: '1' }) },
            { ok: true, json: async () => ({ build: '2' }) },
          ],
        });
        env.run();
        await flush();

        env.advance(60_000);
        env.tickIntervals();
        await flush();
        const whileVisibleBusy = env.reloadCount;

        env.state.hidden = true;
        env.emitDocument('visibilitychange');
        const afterHidden = env.reloadCount;

        return { whileVisibleBusy, afterHidden };
        """
    )
    assert result == {"whileVisibleBusy": 0, "afterHidden": 1}


def test_restores_recent_scroll_and_ignores_stale_scroll() -> None:
    result = _run_js_scenario(
        """
        const fresh = createEnv({
          startTime: 200_000,
          initialStorage: {
            'live-refresh:/book/page.html': JSON.stringify({ y: 750, at: 190_000 }),
          },
          fetchResponses: [{ ok: true, json: async () => ({ build: '1' }) }],
        });
        fresh.run();

        const stale = createEnv({
          startTime: 200_000,
          initialStorage: {
            'live-refresh:/book/page.html': JSON.stringify({ y: 750, at: 100_000 }),
          },
          fetchResponses: [{ ok: true, json: async () => ({ build: '1' }) }],
        });
        stale.run();

        return {
          freshScroll: fresh.scrollToCalls,
          freshStorage: fresh.storage,
          staleScroll: stale.scrollToCalls,
          staleStorage: stale.storage,
        };
        """
    )
    assert result["freshScroll"] == [[0, 750]]
    assert result["freshStorage"] == {}
    assert result["staleScroll"] == []
    assert result["staleStorage"] == {}


def test_restores_scroll_on_load_event_and_checks_on_tab_return() -> None:
    result = _run_js_scenario(
        """
        const env = createEnv({
          startTime: 200_000,
          readyState: 'loading',
          initialStorage: {
            'live-refresh:/book/page.html': JSON.stringify({ y: 512, at: 195_000 }),
          },
          fetchResponses: [
            { ok: true, json: async () => ({ build: '1' }) },
            { ok: true, json: async () => ({ build: '2' }) },
          ],
        });
        env.run();
        await flush();
        const beforeLoad = [...env.scrollToCalls];

        env.emitWindow('load');
        const afterLoad = [...env.scrollToCalls];

        env.state.hidden = true;
        env.advance(10_000);
        env.state.hidden = false;
        env.emitDocument('visibilitychange');
        await flush();
        const beforeDebounce = env.fetchCalls.length;

        env.advance(10_000);
        env.emitDocument('visibilitychange');
        await flush();
        const afterDebounce = { fetches: env.fetchCalls.length, reloads: env.reloadCount };

        return { beforeLoad, afterLoad, beforeDebounce, afterDebounce };
        """
    )
    assert result == {
        "beforeLoad": [],
        "afterLoad": [[0, 512]],
        "beforeDebounce": 1,
        "afterDebounce": {"fetches": 2, "reloads": 1},
    }


def test_skips_file_protocol_and_respects_custom_config() -> None:
    result = _run_js_scenario(
        """
        const local = createEnv({
          scriptSrc: 'file:///home/user/book/_static/live_refresh.js',
          fetchResponses: [{ ok: true, json: async () => ({ build: '1' }) }],
        });
        local.run();
        await flush();

        const custom = createEnv({
          config: { pollMs: 1_500, quietMs: 0, busySelectors: ['.custom-busy'] },
          matchedSelectors: ['.thebe-cell'],
          fetchResponses: [
            { ok: true, json: async () => ({ build: 'a' }) },
            { ok: true, json: async () => ({ build: 'b' }) },
          ],
        });
        custom.run();
        await flush();

        custom.advance(1_500);
        custom.tickIntervals();
        await flush();

        return {
          localFetches: local.fetchCalls.length,
          localIntervals: local.intervals.length,
          customTickMs: custom.intervals[0].ms,
          customReloads: custom.reloadCount,
        };
        """
    )
    assert result == {
        "localFetches": 0,
        "localIntervals": 0,
        "customTickMs": 1_500,
        "customReloads": 1,
    }


def test_invalid_selector_does_not_disable_other_busy_selectors() -> None:
    result = _run_js_scenario(
        """
        const env = createEnv({
          config: { pollMs: 1_000, quietMs: 0, busySelectors: ['[invalid', '.thebe-cell'] },
          matchedSelectors: ['.thebe-cell'],
          fetchResponses: [
            { ok: true, json: async () => ({ build: '1' }) },
            { ok: true, json: async () => ({ build: '2' }) },
          ],
        });
        env.run();
        await flush();

        env.advance(1_000);
        env.tickIntervals();
        await flush();
        const whileThebeWithBadSelector = env.reloadCount;

        env.state.matchedSelectors.clear();
        env.state.activeElement = { isContentEditable: true };
        env.tickIntervals();
        const whileContentEditable = env.reloadCount;

        env.state.activeElement = null;
        env.tickIntervals();
        const onceClear = env.reloadCount;

        return { whileThebeWithBadSelector, whileContentEditable, onceClear };
        """
    )
    assert result == {"whileThebeWithBadSelector": 0, "whileContentEditable": 0, "onceClear": 1}


def test_prevents_overlapping_fetches_and_survives_errors() -> None:
    result = _run_js_scenario(
        """
        let releaseFirst;
        const env = createEnv({
          config: { pollMs: 1_000, quietMs: 0, busySelectors: ['[invalid'] },
          querySelectorThrows: true,
          fetchResponses: [
            () => new Promise((resolve) => {
              releaseFirst = () => resolve({ ok: true, json: async () => ({ build: '1' }) });
            }),
            new Error('offline'),
            { ok: false },
            { ok: true, json: async () => ({ build: '2' }) },
          ],
        });
        env.run();
        env.advance(5_000);
        env.tickIntervals();
        const whileInFlight = env.fetchCalls.length;

        releaseFirst();
        await flush();

        env.advance(1_000);
        env.tickIntervals();
        await flush();

        env.advance(1_000);
        env.tickIntervals();
        await flush();

        env.advance(1_000);
        env.tickIntervals();
        await flush();

        return {
          whileInFlight,
          totalFetches: env.fetchCalls.length,
          reloads: env.reloadCount,
        };
        """
    )
    assert result == {"whileInFlight": 1, "totalFetches": 4, "reloads": 1}
