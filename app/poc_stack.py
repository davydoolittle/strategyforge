"""
StrategyForge P18.7 (V2_PROMPT 8n, RESEARCH_BACKLOG B19): the historical POC
stack on 15m BTC-USD and ETH-USD. The owner's amendment, declared before computing.

**Completed consolidations** use B16's range rule (poc_events.range_lengths). A
range completes at bar e when L[e] >= 16 and bar e+1 does not extend the same
window. It is kept only if it starts after the previous kept range ended. Its POC
and range volume come from B16's fixed-range profile.

**Level set at bar t:** the POCs of the last 12 ranges whose completion was known
before t (e + 1 <= t - 1).

**Event:** an armed POC (a close at least 1 ATR away since it entered, or since its
last touch) that bar t comes within 0.15 ATR of. Direction is the side of the
previous close. One event per bar goes to the nearest POC; every touched POC disarms.

The tests are H11a, H11b and H12 at three horizons on both pairs (18 tests),
alpha = 0.05 / 390. They are written beside B16's rows in `poc_tests`; the
events go to `poc_stack_events`.

  python poc_stack.py --run
  python poc_stack.py --report
"""

import argparse
import sqlite3
import statistics
import sys
from datetime import datetime, timezone

import poc_events as P
import sweep_events as SW
import vwap_events as V

DB_PATH = V.DB_PATH
PAIRS = V.PAIRS
STACK = 12
OLD_BARS = 96
ARM_ATR, TOUCH_ATR = 1.0, 0.15
ALPHA = 0.05 / 390
HYPS = ("H11a", "H11b", "H12")


def consolidations(L, h, l, v):
    """[(start, end, poc, range volume)]: completed, non-overlapping ranges in time order."""
    out, last_end = [], -1
    n = len(L)
    for e in range(n):
        if L[e] >= P.MIN_RANGE and (e + 1 >= n or L[e + 1] != L[e] + 1):
            s = e - L[e] + 1
            if s > last_end:
                out.append((s, e, P.profile(h, l, v, s, e)[0], sum(v[s:e + 1])))
                last_end = e
    return out


def scan(ts, o, h, l, c, v, lo=None, hi=None):
    """(events, mu {h: mean h-bar return over the window's bars})."""
    at, ax = V.atr(h, l, c), P.adx(h, l, c)
    L = P.range_lengths(ts, h, l, ax, at)
    cons = consolidations(L, h, l, v)
    lo = V.ts_of(V.WINDOW[0]) if lo is None else lo
    hi = V.ts_of(V.WINDOW[1]) if hi is None else hi
    stack, k, events = [], 0, []
    for t in range(1, len(ts)):
        while k < len(cons) and cons[k][1] + 2 <= t:        # completion known at e+1's close, used from e+2
            s, e, poc, vol = cons[k]
            stack.append({"poc": poc, "vol": vol, "e": e, "armed": False, "touches": 0})
            stack = stack[-STACK:]
            k += 1
        A = at[t]
        if A is None or A <= 0 or not stack:
            continue
        touched = [p for p in stack if p["armed"] and l[t] <= p["poc"] + TOUCH_ATR * A and h[t] >= p["poc"] - TOUCH_ATR * A]
        if touched:
            best = min(touched, key=lambda p: (abs(c[t] - p["poc"]), -p["e"]))
            d = 1 if c[t - 1] > best["poc"] else -1 if c[t - 1] < best["poc"] else 0
            for p in touched:
                p["armed"] = False
                p["touches"] += 1
            if d and lo <= ts[t] <= hi:
                by_e = sorted(stack, key=lambda p: -p["e"])
                by_v = sorted(stack, key=lambda p: (-p["vol"], -p["e"]))
                ev = {"i": t, "ts": ts[t], "d": d, "poc": best["poc"], "age": t - best["e"],
                      "recency_rank": by_e.index(best) + 1, "volume_rank": by_v.index(best) + 1,
                      "ordinal": best["touches"], "stack_size": len(stack), "atr": A, "close": c[t]}
                for hz in V.HORIZONS:
                    ev[f"ret_{hz}"] = d * (c[t + hz] / c[t] - 1) if V.continuous(ts, t, hz) else None
                events.append(ev)
        for p in stack:
            if not p["armed"] and abs(c[t] - p["poc"]) >= ARM_ATR * A:
                p["armed"] = True
    mu = {}
    for hz in V.HORIZONS:
        r = [c[i + hz] / c[i] - 1 for i in range(len(ts)) if lo <= ts[i] <= hi and V.continuous(ts, i, hz)]
        mu[hz] = statistics.mean(r) if r else 0.0
    return events, mu


def tests_for(events, mu):
    rows = []
    for hz in V.HORIZONS:
        key = f"ret_{hz}"
        ev = V.decluster(events, hz)
        x = lambda e: e[key] - e["d"] * mu[hz]               # noqa: E731
        old = [x(e) for e in ev if e["age"] > OLD_BARS]
        rows.append(("H11a", hz, SW.one_sample(old)))
        rows.append(("H11b", hz, SW.two_sided(V.welch(old, [x(e) for e in ev if e["recency_rank"] == 1]))))
        rows.append(("H12", hz, V.welch([x(e) for e in ev if e["volume_rank"] <= 6],
                                        [x(e) for e in ev if e["volume_rank"] >= 7])))
    return rows


def study(conn, log=print):
    allev, out = {}, []
    for pair in PAIRS:
        ts, o, h, l, c, v = V.load(conn, pair)
        ev, mu = scan(ts, o, h, l, c, v)
        allev[pair] = ev
        out += [(pair, hy, hz, r, r["p"] is not None and r["p"] < ALPHA and (hy == "H11b" or r["stat"] > 0))
                for hy, hz, r in tests_for(ev, mu)]
        log(f"{pair}: {len(ev)} POC-stack touches ({sum(e['age'] > OLD_BARS for e in ev)} older than {OLD_BARS} bars,"
            f" {sum(e['recency_rank'] == 1 for e in ev)} on the latest POC)")
    return allev, out


EV_COLS = ("pair", "ts", "d", "poc", "age", "recency_rank", "volume_rank", "ordinal", "stack_size", "atr", "close",
           "ret_4", "ret_8", "ret_16")


def run(conn, log=print):
    allev, rows = study(conn, log)                          # compute first, then write
    conn.execute(f"""CREATE TABLE IF NOT EXISTS poc_stack_events (
        {', '.join(c + (' TEXT' if c == 'pair' else ' REAL') for c in EV_COLS)}, PRIMARY KEY (pair, ts))""")
    conn.execute("DELETE FROM poc_stack_events")
    for pair, ev in allev.items():
        conn.executemany(f"INSERT INTO poc_stack_events VALUES ({', '.join('?' * len(EV_COLS))})",
                         [tuple([pair] + [e[k] for k in EV_COLS[1:]]) for e in ev])
    at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(f"DELETE FROM poc_tests WHERE hypothesis IN ({', '.join('?' * len(HYPS))})", HYPS)
    conn.executemany("INSERT INTO poc_tests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     [(p, hy, hz, r["n1"], r["n2"], r["mean1"], r["mean2"], r["stat"], r["df"], r["p"], ALPHA,
                       int(ok), at) for p, hy, hz, r, ok in rows])
    conn.commit()
    return rows


def print_table(conn):
    bp = (lambda x: f"{1e4 * x:9.2f}" if x is not None else f"{'-':>9s}")
    for p, hy, hz, n1, n2, m1, m2, st, pv, ok in conn.execute(
            f"SELECT pair, hypothesis, horizon, n1, n2, mean1, mean2, stat, p, passed FROM poc_tests"
            f" WHERE hypothesis IN ({', '.join('?' * len(HYPS))}) ORDER BY hypothesis, pair, horizon", HYPS):
        print(f"{p:8s} {hy:5s} {hz:3d} {n1:6d} {n2 if n2 is not None else '-':>6} {bp(m1)} {bp(m2)}"
              f" {'-' if st is None else f'{st:+.3f}':>7s} {'-' if pv is None else f'{pv:.2e}':>9}"
              f"  {'PASS' if ok else 'fail'}")
    print(f"\nalpha = 0.05 / 390 = {ALPHA:.6f}. H11a, H12 one-sided; H11b two-sided. Means are excess over signed drift.")


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", action="store_true")
    g.add_argument("--report", action="store_true")
    ap.add_argument("--db", default=DB_PATH)
    a = ap.parse_args(argv)
    if a.run:
        run(sqlite3.connect(a.db, timeout=60))
    conn = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    print_table(conn)


if __name__ == "__main__":
    sys.exit(main_cli())
