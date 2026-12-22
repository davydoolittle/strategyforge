"""
StrategyForge engine-native forward signals (P4.6), in place of TradingView alerts.

The collector starts this right after each hourly candle top-up has committed
(main.candle_pass -> JobRunner.trigger("live_signals", pairs)), never on its
own timer, and only for the pairs whose top-up succeeded. That chaining, plus
paper.last_closed_bar, means it never reads a half-written or still-forming
bar: the 2026-12-17 and 12-19 false disagreements came from judging a bar
before it had closed.

For every strategy marked forward_test (not retired) on those pairs:
  1. bars     the strategy's bars after the last one it logged, through the
              newest CLOSED bar (one with a later candle). The first run, or a
              gap of more than CATCHUP_BARS, starts at the newest closed bar.
  2. engine   engine.backtest with the stored cfg, pinned exactly as paper.py
              pins it, from the IS start through that bar. Entries are the
              bars where the Pine export calls strategy.entry()/alert(); an
              exit is a closed trade whose exit bar is that bar.
  3. log      every evaluated bar goes into signals_log BEFORE anything is
              posted: kind 'none' (no signal), 'entry' or 'exit'. One row per
              (strategy, bar, kind), so no bar is ever posted twice.
  4. post     each new entry or exit is POSTed to davesbridge's webhook as the
              JSON the Pine alert sends, plus source "engine", code_hash, bar
              and (exits) position/reason, and late=true for a catch-up bar.
              Three tries; then status 'failed' and an ntfy push. A row is
              marked 'posting' before the request, so a crash mid-request is
              never re-sent: it stays 'posting' for a human to look at.

Bridge settings: /data/bridge.env (BRIDGE_ENV overrides the path), never the
repo. Keys: BRIDGE_URL (the webhook URL), BRIDGE_SECRET and BRIDGE_SECRET_IN,
which says where davesbridge expects the secret: "json:<field>" (added to the
payload), "header:<Name>" or "query:<param>". Without BRIDGE_URL nothing is
posted: signals are logged as 'not_configured'. The secret is never stored
in signals_log or printed.

davesbridge stays DRY_RUN; this module only sends it the signal, as
TradingView did. Nothing here places an order.

Usage
  python live_signals.py --pairs ETH-USD,BTC-USD     # as the collector runs it
  python live_signals.py --dry                       # evaluate and print, write nothing
"""

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import engine
import lineage
import paper
import windows as W

DB_PATH = os.environ.get("FORGE_DB", "/data/forge.db")
BRIDGE_ENV = os.environ.get("BRIDGE_ENV", os.path.join(os.path.dirname(DB_PATH), "bridge.env"))
CATCHUP_BARS = 48
TRIES = 3
BACKOFF_S = (2, 5)          # waits between the three tries
APP_DIR = os.path.dirname(os.path.abspath(__file__))


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def ensure_tables(conn, temp=False):
    """temp: a TEMP copy, for --dry on a read-only connection with no table yet."""
    if temp and conn.execute("SELECT 1 FROM sqlite_master WHERE name='signals_log'").fetchone():
        return
    conn.execute(f"""CREATE {'TEMP ' if temp else ''}TABLE IF NOT EXISTS signals_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        strategy_id INTEGER NOT NULL,
        bar_ts INTEGER NOT NULL,          -- open time of the evaluated (closed) bar
        kind TEXT NOT NULL,               -- none / entry / exit
        side TEXT,                        -- entry: long/short; exit: the side closed
        price REAL,                       -- entry: bar close; exit: engine exit price
        reason TEXT,                      -- exit: stop / trail / target / opposite
        payload TEXT,                     -- the JSON posted (without the secret)
        code_hash TEXT,
        evaluated_at TEXT NOT NULL,
        post_status TEXT NOT NULL,        -- no_signal / pending / posting / posted / failed / not_configured
        attempts INTEGER NOT NULL DEFAULT 0,
        response TEXT,
        posted_at TEXT,
        UNIQUE (strategy_id, bar_ts, kind))""")
    conn.commit()


# ------------------------------------------------------------ code hash ---

def git_blob_hash(path):
    """git's object id for the file (sha1 of "blob <len>\\0" + bytes): the same
    hash `git hash-object` gives, without needing git in the image."""
    with open(path, "rb") as f:
        data = f.read()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def code_hash(family):
    """engine.py and the family's file, as 'engine:<12>+<family>:<12>'."""
    return (f"engine:{git_blob_hash(os.path.join(APP_DIR, 'engine.py'))[:12]}"
            f"+{family}:{git_blob_hash(os.path.join(APP_DIR, 'strategies', family + '.py'))[:12]}")


# ------------------------------------------------------------- evaluate ---

def forward_strategies(conn, pairs=None):
    lineage.ensure_forward_test_column(conn)
    out = []
    for (name,) in conn.execute("SELECT name FROM strategies WHERE forward_test=1 AND status != 'retired'"
                                " ORDER BY id").fetchall():
        s = paper.strategy_by_name(conn, name)
        if s and (pairs is None or s["pair"] in pairs):
            out.append(s)
    return out


def bars_to_evaluate(conn, strat, closed):
    """Bar open times after the last logged bar through closed (at most
    CATCHUP_BARS of them); just [closed] the first time."""
    if closed is None:
        return []
    tf_s = W.tf_seconds(strat["tf"])
    last = conn.execute("SELECT MAX(bar_ts) FROM signals_log WHERE strategy_id=?", (strat["id"],)).fetchone()[0]
    if last is None or closed - last > CATCHUP_BARS * tf_s:
        return [closed] if last is None or closed > last else []
    return list(range(last + tf_s, closed + 1, tf_s))


def evaluate(conn, strat, bars, closed):
    """{bar_ts: [signal dicts]} for the given bars, from one engine run through closed."""
    if not bars:
        return {}
    tf_s = W.tf_seconds(strat["tf"])
    is_start = W.for_candidate(conn, strat["candidate_id"])[0]
    cfg = W.pin_cfg(strat["cfg"], is_start, tf_s)
    r = engine.backtest(conn, strat["pair"], cfg, is_start, paper._iso(closed), tf_s)
    out = {b: [] for b in bars}
    for t in r["trades"]:
        if t["exit_ts"] in out:
            out[t["exit_ts"]].append({"kind": "exit", "side": t["dir"], "price": t["exit"], "reason": t["reason"]})
    for e in r["entries"]:
        if e["ts"] in out:
            out[e["ts"]].append({"kind": "entry", "side": e["side"], "price": e["close"], "reason": None})
    return out


def payload(strat, sig, bar_ts, closed, chash):
    """The Pine alert's JSON (pine_export.py), plus what only the engine knows."""
    tf_s = W.tf_seconds(strat["tf"])
    p = {"strategy": paper.NAME_PREFIX + strat["name"], "symbol": strat["pair"].replace("-", ""),
         "tf": paper.TV_PERIOD.get(tf_s, str(tf_s // 60)), "price": round(sig["price"], 8),
         "source": "engine", "code_hash": chash,
         "bar": datetime.fromtimestamp(bar_ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if sig["kind"] == "entry":
        p["side"] = sig["side"]
    else:
        p.update(side="exit", position=sig["side"], reason=sig["reason"])
    if bar_ts < closed:
        p["late"] = True
    return p


def log_rows(conn, strat, found, closed, configured, at=None):
    """signals_log rows for one strategy's evaluated bars (computed, not written)."""
    at = at or now_iso()
    chash = code_hash(strat["family"])
    rows = []
    for bar_ts, sigs in sorted(found.items()):
        if not sigs:
            rows.append((strat["id"], bar_ts, "none", None, None, None, None, chash, at, "no_signal"))
        # an opposite-signal exit and its new entry can share a bar: exit first
        for sig in sorted(sigs, key=lambda s: s["kind"] != "exit"):
            p = payload(strat, sig, bar_ts, closed, chash)
            rows.append((strat["id"], bar_ts, sig["kind"], sig["side"], sig["price"], sig["reason"],
                         json.dumps(p, sort_keys=True), chash, at, "pending" if configured else "not_configured"))
    return rows


def write_log(conn, rows):
    """INSERT OR IGNORE: a bar already logged keeps its first row."""
    conn.executemany("INSERT OR IGNORE INTO signals_log (strategy_id, bar_ts, kind, side, price, reason, payload,"
                     " code_hash, evaluated_at, post_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    conn.commit()


# ----------------------------------------------------------------- post ---

def read_bridge_env(path=None):
    path = path or BRIDGE_ENV
    out = {}
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        return {}
    return out


def build_request(cfg, body):
    """urllib Request for one post, with the secret where davesbridge wants it."""
    url, headers = cfg["BRIDGE_URL"], {"Content-Type": "application/json", "User-Agent": "strategyforge/1.0"}
    secret, where = cfg.get("BRIDGE_SECRET"), cfg.get("BRIDGE_SECRET_IN", "")
    if secret:
        kind, _, name = where.partition(":")
        if kind == "json" and name:
            body = {**body, name: secret}
        elif kind == "header" and name:
            headers[name] = secret
        elif kind == "query" and name:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode({name: secret})
        else:
            raise ValueError("BRIDGE_SECRET is set but BRIDGE_SECRET_IN is not json:<field>, header:<Name>"
                             " or query:<param>")
    return urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")


def send(cfg, body, opener=None, sleep=time.sleep):
    """(ok, attempts, response text). Three tries, waits BACKOFF_S between."""
    opener = opener or (lambda req: urllib.request.urlopen(req, timeout=15))
    last = ""
    for k in range(TRIES):
        try:
            with opener(build_request(cfg, body)) as resp:
                return True, k + 1, f"{resp.status} {resp.read(200).decode('utf-8', 'replace')}"
        except Exception as e:  # noqa: BLE001 — logged and retried
            last = str(e)[:200]
            if k < TRIES - 1:
                sleep(BACKOFF_S[k])
    return False, TRIES, last


def post_pending(conn, cfg, opener=None, sleep=time.sleep, push=None):
    """Post every 'pending' row, oldest first. Returns [(id, status)]."""
    push = push or ntfy
    out = []
    for rid, sid, bar_ts, kind, body in conn.execute(
            "SELECT id, strategy_id, bar_ts, kind, payload FROM signals_log WHERE post_status='pending'"
            " ORDER BY bar_ts, id").fetchall():
        conn.execute("UPDATE signals_log SET post_status='posting' WHERE id=? AND post_status='pending'", (rid,))
        conn.commit()
        ok, attempts, resp = send(cfg, json.loads(body), opener, sleep)
        status = "posted" if ok else "failed"
        conn.execute("UPDATE signals_log SET post_status=?, attempts=?, response=?, posted_at=? WHERE id=?",
                     (status, attempts, resp, now_iso() if ok else None, rid))
        conn.commit()
        if not ok:
            push(f"live_signals: could not post strategy #{sid} {kind} on bar "
                 f"{paper._iso(bar_ts)[:16]} to davesbridge after {attempts} tries: {resp}")
        out.append((rid, status))
    return out


def ntfy(msg):
    topic = os.environ.get("NTFY_TOPIC", "")
    print(("!! " if not topic else "") + msg, flush=True)
    if not topic:
        return False
    try:
        req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=msg.encode(),
                                     headers={"Title": "StrategyForge signals", "Priority": "high", "Tags": "warning"})
        with urllib.request.urlopen(req, timeout=10):
            return True
    except Exception as e:  # noqa: BLE001
        print(f"!! ntfy push failed: {e}", flush=True)
        return False


# ------------------------------------------------------------------ run ---

def run(conn, pairs=None, cfg=None, opener=None, sleep=time.sleep, push=None, dry=False, log=print):
    ensure_tables(conn, temp=dry)
    cfg = read_bridge_env() if cfg is None else cfg
    at = now_iso()
    configured = bool(cfg.get("BRIDGE_URL"))
    summary = []
    for s in forward_strategies(conn, pairs):
        tf_s = W.tf_seconds(s["tf"])
        closed = paper.last_closed_bar(conn, s["pair"], tf_s)
        bars = bars_to_evaluate(conn, s, closed)
        found = evaluate(conn, s, bars, closed)                 # compute first
        rows = log_rows(conn, s, found, closed, configured, at)
        n_sig = sum(1 for r in rows if r[2] != "none")
        log(f"#{s['id']} {s['name']} {s['pair']}: {len(bars)} bar(s) through "
            f"{paper._iso(closed)[:16] if closed else '-'}, {n_sig} signal(s)"
            + "".join(f"; {r[2]} {r[3]} on {paper._iso(r[1])[:16]}" for r in rows if r[2] != "none"))
        summary.append((s["id"], len(bars), n_sig))
        if not dry:
            write_log(conn, rows)
    if dry:
        return summary
    if configured:
        post_pending(conn, cfg, opener, sleep, push)
    elif conn.execute("SELECT 1 FROM signals_log WHERE post_status='not_configured' AND evaluated_at=?",
                      (at,)).fetchone():
        (push or ntfy)(f"live_signals: a signal was logged but not posted: no BRIDGE_URL in {BRIDGE_ENV}")
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pairs", help="comma-separated: the pairs whose candle top-up just committed")
    ap.add_argument("--dry", action="store_true", help="evaluate and print; write and post nothing")
    args = ap.parse_args()
    pairs = set(args.pairs.split(",")) if args.pairs else None
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro" if args.dry else DB_PATH, uri=args.dry, timeout=60)
    run(conn, pairs, dry=args.dry)
    conn.close()


if __name__ == "__main__":
    sys.exit(main())
