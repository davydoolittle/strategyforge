"""
StrategyForge system status strip (P7.9): is everything running? Read-only,
computed on every dashboard load (web.py /api/status). Six pills, each with a
colour, a label, a line of text and how old its reading is:

  collector     the collector's heartbeat (main.py writes it at the end of
                every loop pass): green if younger than 2x the loop's sleep,
                yellow under 15 minutes, red otherwise ("stopped or stalled
                since <time>")
  candles       the newest hourly candle across the crypto pairs (main.PAIRS),
                by its open time: green <= 75 min, yellow <= 3 h, red otherwise
  live signals  the last live_signals.py evaluation (signals_log), with the
                count of signals posted to davesbridge in the last 7 days:
                green <= 75 min, yellow <= 3 h, red otherwise
  davesbridge   GET BRIDGE_HEALTH_URL (3 s timeout, cached 60 s by web.py):
                green if it answers 200 with JSON, red if not. Its dry_run and
                kill_switch values are shown as text: "DRY RUN ON" is amber,
                never green, because live trading is off by design
  equities      nothing polls Alpaca intraday: the newest daily stock bar
                (Alpaca, via the tracker and filings jobs). Judged only during
                US market hours (09:30-16:00 New York, Monday-Friday): green
                if it is from the previous weekday or later, yellow one
                weekday older, red beyond; outside those hours grey,
                "market closed, last <date>". Exchange holidays are not
                known here, so the day after one can show yellow
  dashboard     web.py's own start time and code hash: green while it answers

Code hashes: neither container has the git history (the image copies app/
only), so the hash is code_version.code_hash, a digest of every app/*.py,
the same files the stale-code banner compares.

If any pill is red the page shows one line: "<item> looks down - check:
docker ps / docker logs strategyforge". Text only; nothing here restarts
anything.
"""

import json
import time
import urllib.request
from datetime import datetime, timedelta, timezone

BRIDGE_HEALTH_URL = "https://bridge.davesbridge.xyz/health"
BRIDGE_TIMEOUT_S = 3
BRIDGE_CACHE_S = 60
STALL_S = 15 * 60
FRESH_S, LATE_S = 75 * 60, 3 * 3600


def _age(now, ts):
    return None if ts is None else max(0, int(now - ts))


def fmt_age(s):
    if s is None:
        return "never"
    if s < 90:
        return f"{s}s ago"
    if s < 90 * 60:
        return f"{s // 60} min ago"
    if s < 48 * 3600:
        return f"{s / 3600:.1f} h ago"
    return f"{s / 86400:.1f} days ago"


def utc(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def pill(key, label, state, text, age=None, extra=None):
    return {"key": key, "label": label, "state": state, "text": text, "age_s": age, "age": fmt_age(age),
            "extra": extra or []}


def by_age(age, green=FRESH_S, yellow=LATE_S):
    if age is None:
        return "red"
    return "green" if age <= green else "yellow" if age <= yellow else "red"


def has_table(conn, name):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE name=?", (name,)).fetchone() is not None


# ---------------------------------------------------------------- pills ---

def collector(conn, now, loop_sleep_s):
    if not has_table(conn, "heartbeat") or not (row := conn.execute(
            "SELECT ts, loop_count, code_hash, started_at FROM heartbeat WHERE role='collector'").fetchone()):
        return pill("status_collector", "Collector", "red",
                    "no heartbeat yet: the collector predates P7.9 or has never run (rebuild it)")
    ts, n, chash, started = row
    age = _age(now, ts)
    state = "green" if age < 2 * loop_sleep_s else "yellow" if age < STALL_S else "red"
    text = (f"loop {n:,} since {utc(started)}, code {chash}" if state != "red"
            else f"stopped or stalled since {utc(ts)}")
    return pill("status_collector", "Collector", state, text, age)


def candles(conn, now, pairs):
    if not has_table(conn, "candles"):
        return pill("status_candles", "Candles", "red", "no candles table")
    q = ",".join("?" * len(pairs))
    rows = conn.execute(f"SELECT pair, MAX(ts) FROM candles WHERE pair IN ({q}) GROUP BY pair", list(pairs)).fetchall()
    if not rows:
        return pill("status_candles", "Candles", "red", "no crypto candles stored")
    ts = max(t for _, t in rows)
    behind = sorted(p for p, t in rows if t < ts)
    text = f"newest hourly bar opens {utc(ts)}" + (f"; behind: {', '.join(behind)}" if behind else "")
    return pill("status_candles", "Candles", by_age(_age(now, ts)), text, _age(now, ts))


def live_signals(conn, now):
    if not has_table(conn, "signals_log"):
        return pill("status_live_signals", "Live signals", "red", "no evaluation yet (live_signals.py has not run)")
    last = conn.execute("SELECT MAX(evaluated_at) FROM signals_log").fetchone()[0]
    since = datetime.fromtimestamp(now - 7 * 86400, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    posted = conn.execute("SELECT COUNT(*) FROM signals_log WHERE post_status='posted' AND posted_at>=?",
                          (since,)).fetchone()[0]
    failed = conn.execute("SELECT COUNT(*) FROM signals_log WHERE post_status IN ('failed', 'not_configured',"
                          " 'posting') AND evaluated_at>=?", (since,)).fetchone()[0]
    ts = datetime.strptime(last, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp() if last else None
    age = _age(now, ts)
    text = f"last evaluation {utc(ts)}" if ts else "no evaluation yet"
    extra = [{"text": f"{posted} posted in 7 days", "tone": "plain"}]
    if failed:
        extra.append({"text": f"{failed} not delivered in 7 days", "tone": "bad"})
    return pill("status_live_signals", "Live signals", by_age(age), text, age, extra)


def fetch_bridge(url=BRIDGE_HEALTH_URL, timeout=BRIDGE_TIMEOUT_S, opener=None):
    """{'ok', 'status', 'body' or 'error'}; never raises."""
    opener = opener or (lambda req, t: urllib.request.urlopen(req, timeout=t))
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "strategyforge-dashboard/1.0",
                                                   "Accept": "application/json"})
        with opener(req, timeout) as r:
            raw = r.read(4096)
            try:
                body = json.loads(raw)
            except ValueError:
                return {"ok": False, "status": r.status, "error": "answered, but not with JSON"}
            return {"ok": r.status == 200 and isinstance(body, dict), "status": r.status, "body": body}
    except Exception as e:  # noqa: BLE001 — shown on the pill
        return {"ok": False, "status": getattr(e, "code", None), "error": str(e)[:160]}


def bridge(result, fetched_at, now):
    age = _age(now, fetched_at)
    if not result.get("ok"):
        why = result.get("error") or f"HTTP {result.get('status')}"
        return pill("status_bridge", "davesbridge", "red", f"unreachable: {why}", age)
    b = result["body"]
    extra = []
    dry, kill = b.get("dry_run"), b.get("kill_switch")
    if dry is True:
        extra.append({"text": "DRY RUN ON", "tone": "amber"})
    elif dry is False:
        extra.append({"text": "DRY RUN OFF: live orders possible", "tone": "bad"})
    else:
        extra.append({"text": "dry_run not reported", "tone": "muted"})
    if kill is not None:
        extra.append({"text": f"kill switch {'ON' if kill else 'off'}", "tone": "amber" if kill else "plain"})
    text = f"health {result['status']}" + (f", status {b['status']}" if "status" in b else "")
    return pill("status_bridge", "davesbridge", "green", text, age, extra)


def new_york(now):
    """Wall-clock New York time without tz data: EST, or EDT from the second
    Sunday of March 02:00 to the first Sunday of November 02:00 (US rule since 2007)."""
    t = datetime.fromtimestamp(now, tz=timezone.utc)

    def nth_sunday(month, n):
        d = datetime(t.year, month, 1)
        return d + timedelta(days=(6 - d.weekday()) % 7 + 7 * (n - 1))

    start = nth_sunday(3, 2) + timedelta(hours=2 + 5)       # 02:00 EST = 07:00 UTC
    end = nth_sunday(11, 1) + timedelta(hours=2 + 4)        # 02:00 EDT = 06:00 UTC
    naive = t.replace(tzinfo=None)
    return naive + timedelta(hours=-4 if start <= naive < end else -5)


def market_open(now):
    ny = new_york(now)
    return ny.weekday() < 5 and (9, 30) <= (ny.hour, ny.minute) < (16, 0)


def prev_weekday(d):
    d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def equities(conn, now, crypto_pairs):
    if not has_table(conn, "candles"):
        return pill("status_equities", "Equities", "grey", "no bars")
    q = ",".join("?" * len(crypto_pairs))
    ts = conn.execute(f"SELECT MAX(ts) FROM candles WHERE pair NOT IN ({q}) AND pair NOT LIKE '%-USD'",
                      list(crypto_pairs)).fetchone()[0]
    last = datetime.fromtimestamp(ts, tz=timezone.utc).date() if ts else None
    shown = f"last daily bar {last.isoformat()}" if last else "no daily stock bars"
    if not market_open(now):
        return pill("status_equities", "Equities", "grey", f"market closed, {shown}", _age(now, ts))
    want = prev_weekday(new_york(now).date())
    if last is None:
        state = "red"
    elif last >= want:
        state = "green"
    else:
        state = "yellow" if last >= prev_weekday(want) else "red"
    return pill("status_equities", "Equities", state, f"{shown} (expected {want.isoformat()} or later)",
                _age(now, ts))


def dashboard(started, chash, now):
    return pill("status_dashboard", "Dashboard", "green", f"web.py up since {utc(started)}, code {chash}",
                _age(now, started))


def banner(pills):
    red = [p["label"] for p in pills if p["state"] == "red"]
    return [f"{label} looks down — check: docker ps / docker logs strategyforge" for label in red]


def panel(conn, now, *, loop_sleep_s, pairs, bridge_result, bridge_fetched_at, web_started, web_hash):
    pills = [collector(conn, now, loop_sleep_s), candles(conn, now, pairs), live_signals(conn, now),
             bridge(bridge_result, bridge_fetched_at, now), equities(conn, now, pairs),
             dashboard(web_started, web_hash, now)]
    return {"now": int(now), "pills": pills, "banner": banner(pills)}


def cached_bridge(cache, now=None, fetch=fetch_bridge, lock=None):
    """cache: dict holding 'result' and 'at'. Refetched when older than BRIDGE_CACHE_S."""
    now = time.time() if now is None else now
    if lock is not None:
        lock.acquire()
    try:
        if cache.get("at") is None or now - cache["at"] >= BRIDGE_CACHE_S:
            cache["result"], cache["at"] = fetch(), now
        return cache["result"], cache["at"]
    finally:
        if lock is not None:
            lock.release()
