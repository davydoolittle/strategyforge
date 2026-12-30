"""
StrategyForge Phase 18, P18.1 (V2_PROMPT 8n): 15-minute Coinbase Exchange
candles for BTC-USD and ETH-USD, in their own table so nothing that reads the
hourly `candles` table changes.

  candles_15m (pair, ts, open, high, low, close, volume)
    ts is the bar's OPEN time, unix seconds UTC; volume is Coinbase's own
    traded volume in the base currency. The newest bar may still be forming:
    readers use only bars with ts + 900 <= the newest stored ts.

Backfill walks backwards from the oldest stored bar (or now) to BACKFILL_DAYS
ago in 300-bar calls (75 hours), committing each call's rows: a run killed
halfway resumes from where it stopped (V2_PROMPT §10.9). The top-up re-fetches
from two bars before the newest stored bar to now, replacing the forming bar.
The collector runs the top-up hourly (job `candles_15m`).

  python candles_15m.py --backfill [--days 730] [--db PATH]
  python candles_15m.py --topup
  python candles_15m.py --report
"""

import argparse
import json
import os
import sqlite3
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

DB_PATH = os.environ.get("FORGE_DB", "/data/forge.db")
PAIRS = ("BTC-USD", "ETH-USD")
BAR_S = 900
PER_CALL = 300
BACKFILL_DAYS = 730
PAUSE_S = 0.25                 # Coinbase public limit is about 10 requests a second
URL = "https://api.exchange.coinbase.com/products/{pair}/candles?granularity=900&start={start}&end={end}"


def ensure_tables(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS candles_15m (
        pair TEXT NOT NULL, ts INTEGER NOT NULL,
        open REAL, high REAL, low REAL, close REAL, volume REAL,
        PRIMARY KEY (pair, ts))""")
    conn.commit()


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def http_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "strategyforge/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def fetch(pair, start_ts, end_ts, get=http_json):
    """Rows [time, low, high, open, close, volume] for bars opening in [start, end]."""
    rows = get(URL.format(pair=pair, start=iso(start_ts), end=iso(end_ts)))
    if not isinstance(rows, list):
        raise RuntimeError(f"Coinbase: unexpected reply {str(rows)[:200]}")
    return rows


def store(conn, pair, rows):
    conn.executemany("INSERT OR REPLACE INTO candles_15m VALUES (?, ?, ?, ?, ?, ?, ?)",
                     [(pair, int(r[0]), r[3], r[2], r[1], r[4], r[5]) for r in rows])
    conn.commit()
    return len(rows)


def span(conn, pair):
    return conn.execute("SELECT MIN(ts), MAX(ts), COUNT(*) FROM candles_15m WHERE pair=?", (pair,)).fetchone()


def backfill(conn, pair, days=BACKFILL_DAYS, now=None, get=http_json, sleep=time.sleep, log=print):
    now = int(now or time.time()) // BAR_S * BAR_S
    target = now - days * 86400
    oldest = span(conn, pair)[0]
    cursor = oldest if oldest is not None else now + BAR_S
    n, empty = 0, 0
    while cursor > target:
        start = max(cursor - PER_CALL * BAR_S, target)
        rows = fetch(pair, start, cursor - BAR_S, get)
        n += store(conn, pair, rows)
        empty = empty + 1 if not rows else 0
        if empty >= 3:
            log(f"[{pair}] no bars before {iso(cursor)}: history exhausted")
            break
        cursor = start
        sleep(PAUSE_S)
    lo, hi, cnt = span(conn, pair)
    log(f"[{pair}] 15m backfill: {n} rows written; table now {cnt} bars, {iso(lo) if lo else '-'} to {iso(hi) if hi else '-'}")
    return n


def topup(conn, pair, now=None, get=http_json, sleep=time.sleep, log=print):
    now = int(now or time.time())
    newest = span(conn, pair)[1]
    if newest is None:
        log(f"[{pair}] no 15m history: run --backfill first")
        return 0
    cursor, n = newest - 2 * BAR_S, 0
    while cursor <= now:
        end = min(cursor + (PER_CALL - 1) * BAR_S, now)
        n += store(conn, pair, fetch(pair, cursor, end, get))
        cursor = end + BAR_S
        sleep(PAUSE_S)
    log(f"[{pair}] 15m top-up: {n} rows")
    return n


def gaps(conn, pair):
    """(missing bars, largest gap in bars) between the oldest and newest stored bar."""
    ts = [t for (t,) in conn.execute("SELECT ts FROM candles_15m WHERE pair=? ORDER BY ts", (pair,))]
    if len(ts) < 2:
        return 0, 0
    diffs = [(b - a) // BAR_S - 1 for a, b in zip(ts, ts[1:])]
    return sum(diffs), max(diffs)


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--backfill", action="store_true")
    g.add_argument("--topup", action="store_true")
    g.add_argument("--report", action="store_true")
    ap.add_argument("--days", type=int, default=BACKFILL_DAYS)
    ap.add_argument("--db", default=DB_PATH)
    a = ap.parse_args(argv)
    conn = sqlite3.connect(a.db, timeout=60)
    ensure_tables(conn)
    failed = 0
    for pair in PAIRS:
        try:
            if a.backfill:
                backfill(conn, pair, a.days)
            elif a.topup:
                topup(conn, pair)
            lo, hi, cnt = span(conn, pair)
            miss, big = gaps(conn, pair)
            print(f"[{pair}] {cnt} bars, {iso(lo) if lo else '-'} to {iso(hi) if hi else '-'};"
                  f" {miss} bars missing inside the span (largest gap {big} bars; Coinbase returns no bar for an outage or a minute with no trades)")
        except Exception as e:  # noqa: BLE001 — one pair failing must not stop the other
            failed += 1
            print(f"[{pair}] ERROR {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main_cli())
