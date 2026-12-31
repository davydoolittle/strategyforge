"""
StrategyForge P18.6 (V2_PROMPT 8n, RESEARCH_BACKLOG B17): the POC-retest study
(poc_events.py, B16 rules unchanged in bars) on B14's Nasdaq 5-minute SIP bars
in stocks.db: QQQ, AAPL, GOOGL, MSFT, NVDA, AMZN.

Ranges, breakouts and setups stay inside one regular session. H9 compares
against the symbol's B14 "all" VWAP events. That makes 54 tests, at
alpha = 0.05 / 372. Results go to forge.db `poc_tests_nasdaq`.

  python poc_nasdaq.py --run
  python poc_nasdaq.py --report
"""

import argparse
import os
import sqlite3
import sys
from datetime import datetime, timezone

import poc_events as P
import stocks
import vwap_events as V
import vwap_nasdaq as N

SYMBOLS = N.SYMBOLS
ALPHA = 0.05 / 372
DB_PATH = os.environ.get("FORGE_DB", "/data/forge.db")


def session_firsts(ts):
    out, cur, f = [], None, 0
    for i, t in enumerate(ts):
        s = V.session_start(t, "rth")
        if s != cur:
            cur, f = s, i
        out.append(f)
    return out


def study(sconn, log=print):
    out = []
    lo, hi = V.ts_of(N.WINDOW[0]), V.ts_of(N.WINDOW[1])
    with N.five_minute_bars():
        for sym in SYMBOLS:
            ts, o, h, l, c, v = N.load(sconn, sym)
            ev, sb = P.scan(ts, o, h, l, c, v, lo, hi, first=session_firsts(ts))
            vw = V.scan(ts, o, h, l, c, v, "rth", lo, hi)[0]
            for e in vw:
                e["anchor"] = "utc"           # one anchor: pooled() keeps every event
            out += P.tests_for(sym, ev, V.benchmark(ts, c, sb), vw, alpha=ALPHA)
            log(f"{sym}: {len(ev)} POC retests ({sum(e['ordinal'] == 1 for e in ev)} first,"
                f" {sum(e['d'] > 0 for e in ev)} long), {len(set(sb))} setup bars, {len(vw)} VWAP events")
    return out


def gate(rows):
    """B17 (as B14): QQQ's H8 passes, and at least 3 of the 5 stocks show H8 with the same sign there."""
    out = {}
    for sym, hy, hz, res, ok in rows:
        if sym == "QQQ" and hy == "H8" and ok:
            out[hz] = sum(1 for s2, h2, z2, r2, _ in rows if s2 != "QQQ" and h2 == "H8" and z2 == hz
                          and r2["stat"] is not None and r2["stat"] > 0) >= 3
    return out


def run(conn, sconn, log=print):
    res = study(sconn, log)
    conn.execute("CREATE TABLE IF NOT EXISTS poc_tests_nasdaq AS SELECT * FROM poc_tests WHERE 0")
    at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("DELETE FROM poc_tests_nasdaq")
    conn.executemany("INSERT INTO poc_tests_nasdaq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     [(s, hy, hz, r["n1"], r["n2"], r["mean1"], r["mean2"], r["stat"], r["df"], r["p"], ALPHA,
                       int(ok), at) for s, hy, hz, r, ok in res])
    conn.commit()
    return res


def print_table(conn):
    print(f"{'symbol':6s} {'hyp':4s} {'h':>3s} {'n1':>6s} {'n2':>7s} {'mean1 bp':>9s} {'mean2 bp':>9s}"
          f" {'stat':>7s} {'p':>9s}  pass")
    bp = (lambda x: f"{1e4 * x:9.2f}" if x is not None else f"{'-':>9s}")
    for s, hy, hz, n1, n2, m1, m2, st, pv, ok in conn.execute(
            "SELECT pair, hypothesis, horizon, n1, n2, mean1, mean2, stat, p, passed FROM poc_tests_nasdaq"
            " ORDER BY CAST(SUBSTR(hypothesis, 2) AS INTEGER), pair, horizon"):
        print(f"{s:6s} {hy:4s} {hz:3d} {n1:6d} {n2 if n2 is not None else '-':>7} {bp(m1)} {bp(m2)}"
              f" {'-' if st is None else f'{st:+.3f}':>7s} {'-' if pv is None else f'{pv:.2e}':>9}"
              f"  {'PASS' if ok else 'fail'}")
    print(f"\nalpha = 0.05 / 372 = {ALPHA:.6f}. H8, H10 one-sided (the stated direction), H9 two-sided.")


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
        print(f"gate (B17): {gate(res) or 'no QQQ H8 pass'}")
    else:
        conn = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    print_table(conn)


if __name__ == "__main__":
    sys.exit(main_cli())
