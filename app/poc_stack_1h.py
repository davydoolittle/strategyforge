"""
StrategyForge P18.10 (V2_PROMPT 8n, RESEARCH_BACKLOG B22): B19's historical POC
stack (poc_stack.py, rules unchanged) on SOL-USD and XRP-USD 1h bars from
forge.db `candles`.

Each pair's window starts 30 days after its last zero-ATR bar (B18's flat-bar
rule), and event bars end 2026-12-29 23:59 UTC.

The tests are H11a, H11b and H12 x 3 horizons x 2 pairs = 18, at
alpha = 0.05 / 552. Results go to `poc_tests_1h_stack`, and events to
`poc_stack_events_1h`.

  python poc_stack_1h.py --run
  python poc_stack_1h.py --report
"""

import argparse
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, timezone

import poc_stack as S
import sweep_events as SW
import vwap_events as V

PAIRS = ("SOL-USD", "XRP-USD")
END = "2026-12-29T23:59:00"
ALPHA = 0.05 / 552
DB_PATH = V.DB_PATH


@contextmanager
def hourly_bars():
    old = V.BAR
    V.BAR = 3600
    try:
        yield
    finally:
        V.BAR = old


def load(conn, pair):
    rows = conn.execute("SELECT ts, open, high, low, close, volume FROM candles WHERE pair=? ORDER BY ts",
                        (pair,)).fetchall()[:-1]                     # the newest bar may be forming
    return [list(x) for x in zip(*rows)]


def study(conn, log=print):
    allev, out = {}, []
    with hourly_bars():
        for pair in PAIRS:
            ts, o, h, l, c, v = load(conn, pair)
            lo = SW.flat_start(ts, h, l, c)
            ev, mu = S.scan(ts, o, h, l, c, v, lo=lo, hi=V.ts_of(END))
            allev[pair] = ev
            out += [(pair, hy, hz, r, r["p"] is not None and r["p"] < ALPHA and (hy == "H11b" or r["stat"] > 0))
                    for hy, hz, r in S.tests_for(ev, mu)]
            log(f"{pair}: window from {datetime.fromtimestamp(lo, timezone.utc):%Y-%m-%d}, {len(ev)} POC-stack touches"
                f" ({sum(e['age'] > S.OLD_BARS for e in ev)} older than {S.OLD_BARS} bars)")
    return allev, out


def run(conn, log=print):
    allev, rows = study(conn, log)                                    # compute first, then write
    cols = S.EV_COLS
    conn.execute(f"""CREATE TABLE IF NOT EXISTS poc_stack_events_1h (
        {', '.join(c + (' TEXT' if c == 'pair' else ' REAL') for c in cols)}, PRIMARY KEY (pair, ts))""")
    conn.execute("CREATE TABLE IF NOT EXISTS poc_tests_1h_stack AS SELECT * FROM poc_tests WHERE 0")
    conn.execute("DELETE FROM poc_stack_events_1h")
    conn.execute("DELETE FROM poc_tests_1h_stack")
    for pair, ev in allev.items():
        conn.executemany(f"INSERT INTO poc_stack_events_1h VALUES ({', '.join('?' * len(cols))})",
                         [tuple([pair] + [e[k] for k in cols[1:]]) for e in ev])
    at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn.executemany("INSERT INTO poc_tests_1h_stack VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     [(s, hy, hz, r["n1"], r["n2"], r["mean1"], r["mean2"], r["stat"], r["df"], r["p"], ALPHA,
                       int(ok), at) for s, hy, hz, r, ok in rows])
    conn.commit()
    return rows


def print_table(conn):
    bp = (lambda x: f"{1e4 * x:9.2f}" if x is not None else f"{'-':>9s}")
    for p, hy, hz, n1, n2, m1, m2, st, pv, ok in conn.execute(
            "SELECT pair, hypothesis, horizon, n1, n2, mean1, mean2, stat, p, passed FROM poc_tests_1h_stack"
            " ORDER BY hypothesis, pair, horizon"):
        print(f"{p:8s} {hy:5s} {hz:3d} {n1:6d} {n2 if n2 is not None else '-':>6} {bp(m1)} {bp(m2)}"
              f" {'-' if st is None else f'{st:+.3f}':>7s} {'-' if pv is None else f'{pv:.2e}':>9}"
              f"  {'PASS' if ok else 'fail'}")
    print(f"\nalpha = 0.05 / 552 = {ALPHA:.7f}. H11a, H12 one-sided; H11b two-sided. Means are excess over signed drift.")


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", action="store_true")
    g.add_argument("--report", action="store_true")
    ap.add_argument("--db", default=DB_PATH)
    a = ap.parse_args(argv)
    if a.run:
        run(sqlite3.connect(a.db, timeout=60))
    print_table(sqlite3.connect(f"file:{a.db}?mode=ro", uri=True))


if __name__ == "__main__":
    sys.exit(main_cli())
