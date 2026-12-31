"""
StrategyForge P18.9 (V2_PROMPT 8n, RESEARCH_BACKLOG B21): B19's historical POC
stack (poc_stack.py, rules unchanged) on B14's Nasdaq 5-minute SIP bars in
stocks.db: QQQ, AAPL, GOOGL, MSFT, NVDA and AMZN.

Ranges never span the overnight gap, because the range rule breaks at a missing
bar. The 12-POC level set carries across sessions. Outcomes past the close are
dropped.

The tests are H11a, H11b and H12 x 3 horizons x 6 symbols = 54, at
alpha = 0.05 / 534. Results go to forge.db `poc_tests_nasdaq_stack`, and events
to `poc_stack_events_nasdaq`.

  python poc_stack_nasdaq.py --run
  python poc_stack_nasdaq.py --report
"""

import argparse
import sqlite3
import sys
from datetime import datetime, timezone

import poc_stack as S
import stocks
import vwap_events as V
import vwap_nasdaq as N

SYMBOLS = N.SYMBOLS
ALPHA = 0.05 / 534
DB_PATH = V.DB_PATH


def study(sconn, log=print):
    allev, out = {}, []
    lo, hi = V.ts_of(N.WINDOW[0]), V.ts_of(N.WINDOW[1])
    with N.five_minute_bars():
        for sym in SYMBOLS:
            ts, o, h, l, c, v = N.load(sconn, sym)
            ev, mu = S.scan(ts, o, h, l, c, v, lo=lo, hi=hi)
            allev[sym] = ev
            out += [(sym, hy, hz, r, r["p"] is not None and r["p"] < ALPHA and (hy == "H11b" or r["stat"] > 0))
                    for hy, hz, r in S.tests_for(ev, mu)]
            log(f"{sym}: {len(ts)} bars, {len(ev)} POC-stack touches"
                f" ({sum(e['age'] > S.OLD_BARS for e in ev)} older than {S.OLD_BARS} bars)")
    return allev, out


def run(conn, sconn, log=print):
    allev, rows = study(sconn, log)                                   # compute first, then write
    cols = S.EV_COLS
    conn.execute(f"""CREATE TABLE IF NOT EXISTS poc_stack_events_nasdaq (
        {', '.join(c + (' TEXT' if c == 'pair' else ' REAL') for c in cols)}, PRIMARY KEY (pair, ts))""")
    conn.execute("CREATE TABLE IF NOT EXISTS poc_tests_nasdaq_stack AS SELECT * FROM poc_tests WHERE 0")
    conn.execute("DELETE FROM poc_stack_events_nasdaq")
    conn.execute("DELETE FROM poc_tests_nasdaq_stack")
    conn.commit()
    for sym, ev in allev.items():
        recs = [tuple([sym] + [e[k] for k in cols[1:]]) for e in ev]
        for j in range(0, len(recs), 2000):
            conn.executemany(f"INSERT INTO poc_stack_events_nasdaq VALUES ({', '.join('?' * len(cols))})", recs[j:j + 2000])
            conn.commit()
    at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn.executemany("INSERT INTO poc_tests_nasdaq_stack VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     [(s, hy, hz, r["n1"], r["n2"], r["mean1"], r["mean2"], r["stat"], r["df"], r["p"], ALPHA,
                       int(ok), at) for s, hy, hz, r, ok in rows])
    conn.commit()
    return rows


def print_table(conn):
    bp = (lambda x: f"{1e4 * x:9.2f}" if x is not None else f"{'-':>9s}")
    for p, hy, hz, n1, n2, m1, m2, st, pv, ok in conn.execute(
            "SELECT pair, hypothesis, horizon, n1, n2, mean1, mean2, stat, p, passed FROM poc_tests_nasdaq_stack"
            " ORDER BY hypothesis, pair, horizon"):
        print(f"{p:6s} {hy:5s} {hz:3d} {n1:6d} {n2 if n2 is not None else '-':>6} {bp(m1)} {bp(m2)}"
              f" {'-' if st is None else f'{st:+.3f}':>7s} {'-' if pv is None else f'{pv:.2e}':>9}"
              f"  {'PASS' if ok else 'fail'}")
    print(f"\nalpha = 0.05 / 534 = {ALPHA:.7f}. H11a, H12 one-sided; H11b two-sided. Means are excess over signed drift.")


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", action="store_true")
    g.add_argument("--report", action="store_true")
    ap.add_argument("--db", default=DB_PATH)
    ap.add_argument("--stocks-db")
    a = ap.parse_args(argv)
    if a.run:
        run(sqlite3.connect(a.db, timeout=60), stocks.connect(a.stocks_db, ro=True))
    print_table(sqlite3.connect(f"file:{a.db}?mode=ro", uri=True))


if __name__ == "__main__":
    sys.exit(main_cli())
