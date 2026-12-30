"""
StrategyForge P18.4 (V2_PROMPT 8n, RESEARCH_BACKLOG B14): the VWAP event study
on Nasdaq. It runs vwap_events.py's B12 / B13 code unchanged, on 5-minute SIP
bars for QQQ, AAPL, GOOGL, MSFT, NVDA and AMZN from stocks.db.

The differences from the crypto study are the ones B14 declares:
- the bar is 300 seconds;
- one anchor, the regular session (09:30 New York to the close);
- H6 is not tested;
- two event sets: "all" (B12) and "upday" (B13: long events above the 09:30 open);
- alpha = 0.05 / 300, Bonferroni over every VWAP test so far.

Results go to forge.db `vwap_tests_nasdaq` (216 rows); the bars stay in stocks.db.
The gate is described in B14: a pass on QQQ's H1 in either set, with the same
sign on at least 3 of the 5 stocks, earns a registration proposal, not a build.

  python vwap_nasdaq.py --run
  python vwap_nasdaq.py --report
"""

import argparse
import os
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, timezone

import stocks
import vwap_events as V

SYMBOLS = ("QQQ", "AAPL", "GOOGL", "MSFT", "NVDA", "AMZN")
WINDOW = ("2016-01-04T00:00:00", "2026-12-29T23:59:00")
ALPHA = 0.05 / 300
BAR_S = 300
DB_PATH = os.environ.get("FORGE_DB", "/data/forge.db")


@contextmanager
def five_minute_bars():
    old = V.BAR
    V.BAR = BAR_S
    try:
        yield
    finally:
        V.BAR = old


def load(sconn, symbol):
    rows = sconn.execute("SELECT ts, open, high, low, close, volume FROM eq_bars_5m WHERE symbol=? ORDER BY ts",
                         (symbol,)).fetchall()
    return [list(x) for x in zip(*rows)] if rows else [[], [], [], [], [], []]


def study(sconn, log=print):
    """[(symbol, set, hyp, h, result, passed)] for all 216 tests; nothing written."""
    out = []
    lo, hi = V.ts_of(WINDOW[0]), V.ts_of(WINDOW[1])
    with five_minute_bars():
        for sym in SYMBOLS:
            ts, o, h, l, c, v = load(sconn, sym)
            ev, tb = V.scan(ts, o, h, l, c, v, "rth", lo, hi)
            for e in ev:
                e["anchor"] = "utc"           # pooled() and H6 treat a single anchor as one sample
            up_ev, up_tb = V.up_day_filter(ts, o, h, l, c, v, "rth", ev, tb)
            for name, evs, bars in (("all", ev, tb), ("upday", up_ev, up_tb)):
                rows = V.tests_for(sym, evs, V.benchmark(ts, c, bars), alpha=ALPHA)
                out += [(sym, name, hy, hz, r, ok) for _, hy, hz, r, ok in rows if hy != "H6"]
            log(f"{sym}: {len(ts)} bars, {len(ev)} events ({sum(e['d'] > 0 for e in ev)} long),"
                f" {len(up_ev)} long events on up-so-far days")
    return out


def run(conn, sconn, log=print):
    res = study(sconn, log)
    conn.execute("""CREATE TABLE IF NOT EXISTS vwap_tests_nasdaq (
        symbol TEXT, event_set TEXT, hypothesis TEXT, horizon INTEGER, n1 INTEGER, n2 INTEGER, mean1 REAL,
        mean2 REAL, stat REAL, df REAL, p REAL, alpha REAL, passed INTEGER, run_at TEXT,
        PRIMARY KEY (symbol, event_set, hypothesis, horizon))""")
    at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("DELETE FROM vwap_tests_nasdaq")
    conn.executemany("INSERT INTO vwap_tests_nasdaq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     [(s, n, hy, hz, r["n1"], r["n2"], r["mean1"], r["mean2"], r["stat"], r["df"], r["p"], ALPHA,
                       int(ok), at) for s, n, hy, hz, r, ok in res])
    conn.commit()
    return res


def gate(rows):
    """B14: QQQ's H1 passes in a set, and at least 3 of the 5 stocks show H1 with the same sign there."""
    out = {}
    for name in ("all", "upday"):
        q = [r for r in rows if r[0] == "QQQ" and r[1] == name and r[2] == "H1" and r[5]]
        for _, _, _, hz, res, _ in q:
            same = sum(1 for r in rows if r[0] != "QQQ" and r[1] == name and r[2] == "H1" and r[3] == hz
                       and r[4]["stat"] is not None and r[4]["stat"] > 0)
            out[(name, hz)] = same >= 3
    return out


def print_table(conn):
    print(f"{'symbol':6s} {'set':6s} {'hyp':4s} {'h':>3s} {'n1':>6s} {'n2':>7s} {'mean1 bp':>9s} {'mean2 bp':>9s}"
          f" {'stat':>7s} {'p':>9s}  pass")
    bp = (lambda x: f"{1e4 * x:9.2f}" if x is not None else f"{'-':>9s}")
    for s, n, hy, hz, n1, n2, m1, m2, st, pv, ok in conn.execute(
            "SELECT symbol, event_set, hypothesis, horizon, n1, n2, mean1, mean2, stat, p, passed FROM vwap_tests_nasdaq"
            " ORDER BY event_set, hypothesis, symbol, horizon"):
        print(f"{s:6s} {n:6s} {hy:4s} {hz:3d} {n1 if n1 is not None else '-':>6} {n2 if n2 is not None else '-':>7}"
              f" {bp(m1)} {bp(m2)} {'-' if st is None else f'{st:+.3f}':>7s} {'-' if pv is None else f'{pv:.2e}':>9}"
              f"  {'PASS' if ok else 'fail'}")
    print(f"\nalpha = 0.05 / 300 = {ALPHA:.6f}. H1-H5 one-sided (the stated direction), H7 two-sided; H6 not tested.")


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", action="store_true")
    g.add_argument("--report", action="store_true")
    ap.add_argument("--db", default=DB_PATH)
    ap.add_argument("--stocks-db")
    a = ap.parse_args(argv)
    if a.run:
        conn = sqlite3.connect(a.db, timeout=60)
        res = run(conn, stocks.connect(a.stocks_db, ro=True))
        print(f"gate (B14): {gate(res) or 'no QQQ H1 pass in either set'}")
    else:
        conn = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    print_table(conn)


if __name__ == "__main__":
    sys.exit(main_cli())
