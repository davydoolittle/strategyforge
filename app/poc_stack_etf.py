"""
StrategyForge P18.8 (V2_PROMPT 8n, RESEARCH_BACKLOG B20): B19's historical POC
stack (poc_stack.py, rules unchanged) on the ten research ETFs. It uses daily
bars from snapshot etf-2026-10-30, counted in trading days: each ETF runs on a
trading-day index, so weekends and holidays are not gaps, and the stored events
carry their real dates.

The tests are H11a, H11b and H12 x 3 horizons x 10 ETFs = 90, at alpha = 0.05 / 480.
Results go to `poc_tests_etf`, and events to `poc_stack_events_etf`.

  python poc_stack_etf.py --run
  python poc_stack_etf.py --report
"""

import argparse
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, timezone

import engine
import poc_stack as S
import vwap_events as V

ETFS = ("SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "IEF", "GLD", "DBC", "UUP")
SNAPSHOT = "etf-2026-10-30"
DAY = 86400
BASE = 10 ** 9 // DAY * DAY
ALPHA = 0.05 / 480
DB_PATH = V.DB_PATH


@contextmanager
def trading_days():
    old = V.BAR
    V.BAR = DAY
    try:
        yield
    finally:
        V.BAR = old


def load(conn, sym):
    ts, o, h, l, c, v = engine.load_candles(conn, sym, 2 ** 40, DAY, None, SNAPSHOT)
    return list(ts), list(o), list(h), list(l), list(c), list(v)


def study(conn, log=print):
    allev, out = {}, []
    with trading_days():
        for sym in ETFS:
            real, o, h, l, c, v = load(conn, sym)
            idx = [BASE + k * DAY for k in range(len(real))]          # trading-day index: no gaps
            ev, mu = S.scan(idx, o, h, l, c, v, lo=idx[0], hi=idx[-1])
            for e in ev:
                e["date"] = datetime.fromtimestamp(real[e["i"]], timezone.utc).date().isoformat()
            allev[sym] = ev
            out += [(sym, hy, hz, r, r["p"] is not None and r["p"] < ALPHA and (hy == "H11b" or r["stat"] > 0))
                    for hy, hz, r in S.tests_for(ev, mu)]
            log(f"{sym}: {len(real)} days, {len(ev)} POC-stack touches"
                f" ({sum(e['age'] > S.OLD_BARS for e in ev)} older than {S.OLD_BARS} days)")
    return allev, out


COLS = ("symbol", "date", "d", "poc", "age", "recency_rank", "volume_rank", "ordinal", "stack_size", "atr", "close",
        "ret_4", "ret_8", "ret_16")


def run(conn, log=print):
    allev, rows = study(conn, log)                                    # compute first, then write
    conn.execute(f"""CREATE TABLE IF NOT EXISTS poc_stack_events_etf (
        {', '.join(c + (' TEXT' if c in ('symbol', 'date') else ' REAL') for c in COLS)}, PRIMARY KEY (symbol, date))""")
    conn.execute("CREATE TABLE IF NOT EXISTS poc_tests_etf AS SELECT * FROM poc_tests WHERE 0")
    conn.execute("DELETE FROM poc_stack_events_etf")
    conn.execute("DELETE FROM poc_tests_etf")
    for sym, ev in allev.items():
        conn.executemany(f"INSERT INTO poc_stack_events_etf VALUES ({', '.join('?' * len(COLS))})",
                         [tuple([sym] + [e[k] for k in COLS[1:]]) for e in ev])
    at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn.executemany("INSERT INTO poc_tests_etf VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     [(s, hy, hz, r["n1"], r["n2"], r["mean1"], r["mean2"], r["stat"], r["df"], r["p"], ALPHA,
                       int(ok), at) for s, hy, hz, r, ok in rows])
    conn.commit()
    return rows


def print_table(conn):
    bp = (lambda x: f"{1e4 * x:9.2f}" if x is not None else f"{'-':>9s}")
    for p, hy, hz, n1, n2, m1, m2, st, pv, ok in conn.execute(
            "SELECT pair, hypothesis, horizon, n1, n2, mean1, mean2, stat, p, passed FROM poc_tests_etf"
            " ORDER BY hypothesis, pair, horizon"):
        print(f"{p:5s} {hy:5s} {hz:3d} {n1:6d} {n2 if n2 is not None else '-':>6} {bp(m1)} {bp(m2)}"
              f" {'-' if st is None else f'{st:+.3f}':>7s} {'-' if pv is None else f'{pv:.2e}':>9}"
              f"  {'PASS' if ok else 'fail'}")
    print(f"\nalpha = 0.05 / 480 = {ALPHA:.6f}. H11a, H12 one-sided; H11b two-sided. Means are excess over signed drift.")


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
