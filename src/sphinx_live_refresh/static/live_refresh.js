// Reloads an open page quietly once a new build is published,
// then scrolls back to where the reader was.
//
// The page reads _static/live_refresh.json (a few bytes) periodically while
// visible. The first answer is the build the page came from; a different one
// later means a new build is online. The page then waits until the reader has
// left it alone for a few seconds, is not typing in a field, has no text
// selected, and no busy selector matches (e.g. open dialogs or active Thebe
// cells), and reloads. A hidden tab reloads at once.
(() => {
  const source = document.currentScript?.src;
  if (!source || !window.fetch) return;
  const url = new URL('live_refresh.json', source);
  if (url.protocol !== 'http:' && url.protocol !== 'https:') return;

  const cfg = window.sphinxLiveRefreshConfig || {};
  const POLL = typeof cfg.pollMs === 'number' && Number.isFinite(cfg.pollMs) && cfg.pollMs >= 1_000
    ? cfg.pollMs
    : 60_000;
  const QUIET = typeof cfg.quietMs === 'number' && Number.isFinite(cfg.quietMs) && cfg.quietMs >= 0
    ? cfg.quietMs
    : 10_000;
  const BUSY_SELECTORS = Array.isArray(cfg.busySelectors)
    ? cfg.busySelectors.filter((s) => typeof s === 'string' && s.trim() !== '')
    : ['dialog[open]', '.thebe-cell', '.thebelab-cell', '.thebe-controls'];
  const VISIBILITY_DEBOUNCE = Math.min(15_000, POLL);
  const KEY = `live-refresh:${location.pathname}`;

  // Back where the reader was after our own reload.
  try {
    const saved = JSON.parse(sessionStorage.getItem(KEY) || 'null');
    sessionStorage.removeItem(KEY);
    if (
      saved &&
      typeof saved.y === 'number' &&
      Number.isFinite(saved.y) &&
      typeof saved.at === 'number' &&
      Number.isFinite(saved.at) &&
      Date.now() - saved.at < 60_000
    ) {
      const back = () => window.scrollTo(0, saved.y);
      if (document.readyState === 'complete') back();
      else window.addEventListener('load', back, { once: true });
    }
  } catch {}

  let base = null;
  let pending = false;
  let inFlight = false;
  let lastInput = Date.now();
  let lastCheck = 0;

  const markInput = () => {
    lastInput = Date.now();
  };
  for (const type of ['scroll', 'wheel', 'keydown', 'pointerdown', 'touchstart']) {
    window.addEventListener(type, markInput, { passive: true, capture: true });
  }

  const busy = () => {
    const el = document.activeElement;
    if (
      el?.isContentEditable ||
      el?.matches?.('input, textarea, select, [contenteditable]:not([contenteditable="false"])')
    ) {
      return true;
    }
    for (const selector of BUSY_SELECTORS) {
      try {
        if (document.querySelector(selector)) return true;
      } catch {}
    }
    return String(window.getSelection?.() ?? '') !== '';
  };

  const reloadWhenQuiet = () => {
    if (!pending) return;
    if (!document.hidden && (Date.now() - lastInput < QUIET || busy())) return;
    try {
      sessionStorage.setItem(KEY, JSON.stringify({ y: window.scrollY, at: Date.now() }));
    } catch {}
    location.reload();
  };

  const check = async () => {
    if (pending || inFlight || document.hidden) return;
    inFlight = true;
    lastCheck = Date.now();
    let build;
    try {
      const res = await fetch(url, { cache: 'no-cache' });
      if (!res.ok) return;
      build = (await res.json())?.build;
    } catch {
      return;
    } finally {
      inFlight = false;
    }
    if (typeof build !== 'string' || build.length === 0) return;
    if (base === null) base = build;
    else if (build !== base) {
      pending = true;
      reloadWhenQuiet();
    }
  };

  const TICK = Math.min(2_000, POLL);
  setInterval(() => {
    reloadWhenQuiet();
    if (Date.now() - lastCheck >= POLL) check();
  }, TICK);

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      reloadWhenQuiet();
    } else if (Date.now() - lastCheck >= VISIBILITY_DEBOUNCE) {
      check();
    }
  });

  check();
})();
