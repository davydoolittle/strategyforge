"""
StrategyForge P18.4 (V2_PROMPT 8n, RESEARCH_BACKLOG B14): Alpaca 5-minute SIP
bars for the Nasdaq VWAP study, regular hours only, into stocks.db.

  eq_bars_5m (symbol, ts, open, high, low, close, volume)
    ts = the bar's OPEN time, unix seconds UTC; only bars opening 09:30-15:55
    New York are kept. feed=sip (consolidated volume from every US venue; the
    free plan serves it except the latest 15 minutes), adjustment=split.
  eq_bars_5m_done (symbol, month, n_bars, done_at)
    one row per fetched month, so a run killed halfway resumes (§10.9)

Months are fetched whole, oldest first, one transaction per month. The study
window is fixed in B14 (2016-01-04 to 2026-12-29); nothing tops this table up.

  python eq_bars_5m.py --fetch        # every missing month for the six symbols
  python eq_bars_5m.py --report
"""

import argparse
import json
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import equities
import stocks

SYMBOLS = ("QQQ", "AAPL", "GOOGL", "MSFT", "NVDA", "AMZN")
FIRST, LAST = date(2016, 1, 1), date(2026, 12, 29)
URL = "https://data.alpaca.markets/v2/stocks/bars"
NY = ZoneInfo("America/New_York")
PAUSE_S = 0.35                    # the free plan allows 200 requests a minute


def ensure_tables(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS eq_bars_5m (
        symbol TEXT NOT NULL, ts INTEGER NOT NULL, open REAL, high REAL, low REAL, close REAL, volume REAL,
        PRIMARY KEY (symbol, ts))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS eq_bars_5m_done (
        symbol TEXT NOT NULL, month TEXT NOT NULL, n_bars INTEGER, done_at TEXT, PRIMARY KEY (symbol, month))""")
    conn.commit()


def months():
    y, m = FIRST.year, FIRST.month
    while (y, m) <= (LAST.year, LAST.month):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def regular(ts):
    t = datetime.fromtimestamp(ts, timezone.utc).astimezone(NY)
    return (9, 30) <= (t.hour, t.minute) <= (15, 55)


def get_json(url, headers):
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
        return json.loads(r.read())


def fetch_month(symbol, y, m, headers, get=get_json, sleep=time.sleep):
    start = datetime(y, m, 1, tzinfo=timezone.utc)
    end = datetime(y + (m == 12), 1 if m == 12 else m + 1, 1, tzinfo=timezone.utc)
    end = min(end, datetime(LAST.year, LAST.month, LAST.day, 23, 59, tzinfo=timezone.utc))
    out, token = [], None
    while True:
        q = {"symbols": symbol, "timeframe": "5Min", "start": start.isoformat().replace("+00:00", "Z"),
             "end": end.isoformat().replace("+00:00", "Z"), "feed": "sip", "adjustment": "split", "limit": 10000}
        if token:
            q["page_token"] = token
        d = get(f"{URL}?{urllib.parse.urlencode(q)}", headers)
        for b in (d.get("bars") or {}).get(symbol, []):
            ts = int(datetime.fromisoformat(b["t"].replace("Z", "+00:00")).timestamp())
            if regular(ts):
                out.append((symbol, ts, b["o"], b["h"], b["l"], b["c"], b["v"]))
        token = d.get("next_page_token")
        sleep(PAUSE_S)
        if not token:
            return out


def fetch_all(conn, headers, get=get_json, sleep=time.sleep, log=print):
    done = set(conn.execute("SELECT symbol, month FROM eq_bars_5m_done").fetchall())
    todo = [(s, y, m) for s in SYMBOLS for y, m in months() if (s, f"{y}-{m:02d}") not in done]
    log(f"eq_bars_5m: {len(todo)} symbol-months to fetch")
    for k, (s, y, m) in enumerate(todo, 1):
        rows = fetch_month(s, y, m, headers, get, sleep)                  # compute first
        conn.executemany("INSERT OR REPLACE INTO eq_bars_5m VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
        conn.execute("INSERT OR REPLACE INTO eq_bars_5m_done VALUES (?, ?, ?, ?)",
                     (s, f"{y}-{m:02d}", len(rows), datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
        if k % 60 == 0:
            log(f"  {k} of {len(todo)}")
    return len(todo)


def report(conn):
    for s, n, lo, hi in conn.execute("SELECT symbol, COUNT(*), MIN(ts), MAX(ts) FROM eq_bars_5m GROUP BY symbol"):
        days = conn.execute("SELECT COUNT(DISTINCT ts / 86400) FROM eq_bars_5m WHERE symbol=?", (s,)).fetchone()[0]
        print(f"{s:6s} {n:8d} bars over {days} sessions ({n / days:.1f} a session),"
              f" {datetime.fromtimestamp(lo, timezone.utc):%Y-%m-%d} to {datetime.fromtimestamp(hi, timezone.utc):%Y-%m-%d}")


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--fetch", action="store_true")
    g.add_argument("--report", action="store_true")
    ap.add_argument("--db")
    a = ap.parse_args(argv)
    conn = stocks.connect(a.db)
    ensure_tables(conn)
    if a.fetch:
        fetch_all(conn, equities.load_credentials())
    report(conn)


if __name__ == "__main__":
    sys.exit(main_cli())
