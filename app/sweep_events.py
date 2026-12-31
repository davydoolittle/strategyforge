"""
StrategyForge P19.1 (V2_PROMPT 8o, RESEARCH_BACKLOG B18): the liquidity-sweep
event ledger. Every rule below was declared in B18 before computing.

There are 16 series: crypto 1h (BTC, ETH, SOL, XRP), 15m (BTC, ETH) and the ten
research ETFs as daily bars from snapshot etf-2026-10-30. N is 20 or 50, and
outcomes are measured at +4, +8 and +16 bars.

A **sweep** (long) is a bar whose low <= L - 0.1 ATR, where L is the lowest low of
the prior N bars, and whose close > L. A **breakout** has the same low and a close
<= L. Both are mirrored for highs. A bar triggering both sides is dropped.

The hypotheses H1-H7 are tested as declared (see tests_for and h6_tests):
590 tests at p < 0.05 / 590.

  python sweep_events.py --run       # compute, then write sweep_events and sweep_tests
  python sweep_events.py --report    # print the stored table, read-only
"""

import argparse
import math
import sqlite3
import statistics
import sys
from datetime import datetime, timezone

import engine
import vwap_events as V

DB_PATH = V.DB_PATH
CRYPTO = ("BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD")
M15 = ("BTC-USD", "ETH-USD")
ETFS = ("SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "IEF", "GLD", "DBC", "UUP")
SNAPSHOT = "etf-2026-10-30"
CRYPTO_END = "2026-12-29T23:59:00"
M15_START = "2025-01-01T00:00:00"
NS = (20, 50)
HORIZONS = (4, 8, 16)
MIN_DEPTH, EQUAL_ATR, EQUAL_GAP = 0.1, 0.2, 3
SHIFT_BARS, MFE_BARS = 4, 16
N_TESTS = 6 * 16 * 2 * 3 + 14
ALPHA = 0.05 / N_TESTS


# ------------------------------------------------------------------ data ---

def series_list(conn):
    """[(name, tf, ts, o, h, l, c, bar_seconds or None for daily, lo, hi)]"""
    out = []
    hi = V.ts_of(CRYPTO_END)
    for p in CRYPTO:
        rows = conn.execute("SELECT ts, open, high, low, close FROM candles WHERE pair=? ORDER BY ts", (p,)).fetchall()
        rows = rows[:-1]                                   # the newest bar may be forming
        ts, o, h, l, c = [list(x) for x in zip(*rows)]
        out.append((p, "1h", ts, o, h, l, c, 3600, flat_start(ts, h, l, c), hi))
    for p in M15:
        ts, o, h, l, c, _ = V.load(conn, p)
        out.append((p, "15m", ts, o, h, l, c, 900, V.ts_of(M15_START), hi))
    for s in ETFS:
        ts, o, h, l, c, _ = engine.load_candles(conn, s, 2 ** 40, 86400, None, SNAPSHOT)
        out.append((s, "1d", list(ts), list(o), list(h), list(l), list(c), None, 0, 2 ** 40))
    return out


def flat_start(ts, h, l, c, days=30):
    """B18 amendment (declared before any result): a crypto series' window starts 30 days after its
    last zero-ATR bar. XRP-USD's 2021-2023 Coinbase suspension is stored as flat placeholder bars."""
    a = V.atr(h, l, c)
    z = [i for i in range(len(a)) if a[i] is not None and a[i] <= 0]
    return ts[z[-1]] + days * 86400 if z else 0


def daily_trend_intraday(ts, c, n=50):
    """{UTC day: +1/-1/None} for the day's PREVIOUS completed day: close vs its n-day SMA."""
    days, closes = [], []
    for t, x in zip(ts, c):
        d = t // 86400
        if days and days[-1] == d:
            closes[-1] = x
        else:
            days.append(d)
            closes.append(x)
    out = {}
    for k in range(1, len(days)):
        j = k - 1
        out[days[k]] = None if j + 1 < n else (1 if closes[j] > sum(closes[j - n + 1:j + 1]) / n else
                                               -1 if closes[j] < sum(closes[j - n + 1:j + 1]) / n else None)
    return out


def trend_at(ts, c, daily):
    """Per bar: the HTF trend, +1 / -1 / None."""
    if daily:
        out, run = [None] * len(c), 0.0
        for i in range(len(c)):
            if i >= 201:
                sma = sum(c[i - 200:i]) / 200
                out[i] = 1 if c[i - 1] > sma else -1 if c[i - 1] < sma else None
        return out
    t = daily_trend_intraday(ts, c)
    return [t.get(x // 86400) for x in ts]


# ---------------------------------------------------------------- events ---

def scan(ts, o, h, l, c, bar, lo, hi, N):
    """(events, mu {h: mean h-bar return over every window bar}). Events are sweeps and breakouts."""
    n = len(c)
    a = V.atr(h, l, c)
    trend = trend_at(ts, c, bar is None)

    def cont(i, k):
        return i + k < n and (bar is None or ts[i + k] - ts[i] == k * bar)

    piv_h = [False] * n
    piv_l = [False] * n
    for j in range(1, n - 1):
        piv_h[j] = h[j] > h[j - 1] and h[j] > h[j + 1]
        piv_l[j] = l[j] < l[j - 1] and l[j] < l[j + 1]
    last_ph, last_pl = [None] * n, [None] * n          # most recent pivot j <= i-2
    ph = pl = None
    for i in range(n):
        if i - 2 >= 0 and piv_h[i - 2]:
            ph = i - 2
        if i - 2 >= 0 and piv_l[i - 2]:
            pl = i - 2
        last_ph[i], last_pl[i] = ph, pl

    events = []
    for i in range(N, n):
        if not (lo <= ts[i] <= hi) or a[i - 1] is None or a[i - 1] <= 0:      # ATR 0: a flat run, no threshold
            continue
        if bar is not None and ts[i] - ts[i - N] != N * bar:
            continue                                    # the N-bar window spans a gap
        A = a[i - 1]
        wl, wh = l[i - N:i], h[i - N:i]
        L, Hh = min(wl), max(wh)
        low_side = l[i] <= L - MIN_DEPTH * A
        high_side = h[i] >= Hh + MIN_DEPTH * A
        if low_side == high_side:
            continue                                    # neither, or both sides: dropped
        if low_side:
            d, lvl = 1, L
            jl = i - N + max(k for k, x in enumerate(wl) if x == L)
            kind = "sweep" if c[i] > L else "break"
            depth = (L - l[i]) / A
            equal = any(abs(j - jl) >= EQUAL_GAP and l[j] - L <= EQUAL_ATR * A for j in range(i - N, i))
            ref = last_ph[i]
        else:
            d, lvl = -1, Hh
            jl = i - N + max(k for k, x in enumerate(wh) if x == Hh)
            kind = "sweep" if c[i] < Hh else "break"
            depth = (h[i] - Hh) / A
            equal = any(abs(j - jl) >= EQUAL_GAP and Hh - h[j] <= EQUAL_ATR * A for j in range(i - N, i))
            ref = last_pl[i]
        e = {"i": i, "ts": ts[i], "d": d, "kind": kind, "level": lvl, "depth_atr": depth,
             "speed_atr": (h[i] - l[i]) / A, "age": i - jl, "equal": int(equal), "trend": trend[i],
             "aligned": None if trend[i] is None else int(trend[i] == d)}
        for k in HORIZONS:
            e[f"ret_{k}"] = d * (c[i + k] / c[i] - 1) if cont(i, k) else None
            e[f"r4_{k}"] = d * (c[i + SHIFT_BARS + k] / c[i + SHIFT_BARS] - 1) if cont(i, SHIFT_BARS + k) else None
        if cont(i, MFE_BARS):
            rng = range(i + 1, i + MFE_BARS + 1)
            e["mfe_atr"] = max(d * ((h[j] if d > 0 else l[j]) - c[i]) for j in rng) / A
            e["mae_atr"] = max(d * (c[i] - (l[j] if d > 0 else h[j])) for j in rng) / A
        else:
            e["mfe_atr"] = e["mae_atr"] = None
        if ref is not None and cont(i, SHIFT_BARS):
            e["shift"] = int(any(d * (c[j] - (h[ref] if d > 0 else l[ref])) > 0 for j in range(i + 1, i + SHIFT_BARS + 1)))
        else:
            e["shift"] = None
        events.append(e)
    mu = {}
    for k in HORIZONS:
        r = [c[i + k] / c[i] - 1 for i in range(n) if lo <= ts[i] <= hi and cont(i, k)]
        mu[k] = statistics.mean(r) if r else 0.0
    return events, mu


# ----------------------------------------------------------------- tests ---

def decluster(events, k, key):
    kept, last = [], None
    for e in sorted(events, key=lambda e: e["i"]):
        if e.get(key) is None:
            continue
        if last is None or e["i"] - last >= k:
            kept.append(e)
            last = e["i"]
    return kept


def one_sample(x):
    out = {"n1": len(x), "n2": None, "mean1": statistics.mean(x) if x else None, "mean2": None,
           "stat": None, "df": None, "p": None}
    if len(x) >= 2:
        sd = statistics.stdev(x)
        if sd > 0:
            t = out["mean1"] / (sd / math.sqrt(len(x)))
            out.update(stat=t, df=len(x) - 1, p=V.t_upper(t, len(x) - 1))
    return out


def two_sided(res):
    return dict(res, p=2 * min(res["p"], 1 - res["p"])) if res["p"] is not None else res


def tests_for(events, mu):
    """[(hyp, h, result)] for one series and N: H1-H5 and H7 at three horizons (18 rows)."""
    rows = []
    sw = [e for e in events if e["kind"] == "sweep"]
    br = [e for e in events if e["kind"] == "break"]
    for k in HORIZONS:
        key = f"ret_{k}"
        ev = decluster(sw, k, key)
        rows.append(("H1", k, one_sample([e[key] - e["d"] * mu[k] for e in ev])))
        rows.append(("H2", k, V.welch([e[key] for e in ev if e["aligned"] == 1],
                                      [e[key] for e in ev if e["aligned"] == 0])))
        e3 = decluster([e for e in sw if e["shift"] is not None], k, f"r4_{k}")
        rows.append(("H3", k, V.welch([e[f"r4_{k}"] for e in e3 if e["shift"] == 1],
                                      [e[f"r4_{k}"] for e in e3 if e["shift"] == 0])))
        rows.append(("H4", k, V.welch([e[key] for e in ev if e["equal"]], [e[key] for e in ev if not e["equal"]])))
        rows.append(("H5", k, V.welch([e[key] for e in ev if e["depth_atr"] < 0.5 and e["speed_atr"] > 1.5],
                                      [e[key] for e in ev if e["depth_atr"] >= 0.5 and e["speed_atr"] <= 1.5])))
        rows.append(("H7", k, two_sided(V.welch([e[key] for e in ev], [e[key] for e in decluster(br, k, key)]))))
    return rows


def daily_bars_from_1h(ts, o, h, l, c):
    """UTC days with all 24 hourly bars: (day_ts, open, high, low, close)."""
    out, cur = [], None
    for t, a, b, x, y in zip(ts, o, h, l, c):
        d = t // 86400 * 86400
        if cur is None or cur[0] != d:
            if cur and cur[5] == 24:
                out.append(tuple(cur[:5]))
            cur = [d, a, b, x, y, 1]
        else:
            cur[2], cur[3], cur[4], cur[5] = max(cur[2], b), min(cur[3], x), y, cur[5] + 1
    if cur and cur[5] == 24:
        out.append(tuple(cur[:5]))
    return out


def h6_test(days, hi, lo=0):
    """CRT weekly on daily bars [(day_ts, o, h, l, c)]: the Tuesday sweep of Monday's low closing inside
    Monday's range -> Tuesday-to-Thursday return, against every week's Tuesday-to-Thursday return."""
    weeks = {}
    for d in days:
        if d[0] > hi or d[0] < lo:
            continue
        dt = datetime.fromtimestamp(d[0], timezone.utc)
        y, w, wd = dt.isocalendar()
        weeks.setdefault((y, w), {})[wd] = d
    ev, base = [], []
    for wk in weeks.values():
        if 2 in wk and 4 in wk:
            r = wk[4][4] / wk[2][4] - 1
            base.append(r)
            if 1 in wk:
                m, t = wk[1], wk[2]
                if t[3] < m[3] and m[3] < t[4] <= m[2]:
                    ev.append(r)
    return V.welch(ev, base)


def study(conn, log=print):
    """(events by (series, tf, N), [(series, tf, N, hyp, h, result, passed)]). Nothing is written."""
    allev, rows = {}, []
    for name, tf, ts, o, h, l, c, bar, lo, hi in series_list(conn):
        for N in NS:
            ev, mu = scan(ts, o, h, l, c, bar, lo, hi, N)
            allev[(name, tf, N)] = ev
            for hy, k, res in tests_for(ev, mu):
                rows.append((name, tf, N, hy, k, res))
            log(f"{name} {tf} N={N}: {sum(e['kind'] == 'sweep' for e in ev)} sweeps,"
                f" {sum(e['kind'] == 'break' for e in ev)} breakouts")
        if tf == "1h":
            rows.append((name, "1d", 0, "H6", 0, h6_test(daily_bars_from_1h(ts, o, h, l, c), hi, lo)))
        elif tf == "1d":
            rows.append((name, "1d", 0, "H6", 0, h6_test(list(zip(ts, o, h, l, c)), hi)))
    assert len(rows) == N_TESTS, len(rows)
    out = [r + (r[5]["p"] is not None and r[5]["p"] < ALPHA and (r[3] == "H7" or r[5]["stat"] > 0),) for r in rows]
    return allev, out


def gate(rows):
    """P19.2: H1 passes on >= 2 distinct symbols at one or more horizons (either N)."""
    syms = sorted({r[0] for r in rows if r[3] == "H1" and r[6]})
    return syms if len(syms) >= 2 else []


EV_COLS = ("series", "tf", "n", "ts", "d", "kind", "level", "depth_atr", "speed_atr", "age", "equal", "trend",
           "aligned", "shift", "ret_4", "ret_8", "ret_16", "r4_4", "r4_8", "r4_16", "mfe_atr", "mae_atr")


def run(conn, log=print):
    allev, rows = study(conn, log)                      # compute first, then write
    conn.execute(f"""CREATE TABLE IF NOT EXISTS sweep_events ({', '.join(
        c + (' TEXT' if c in ('series', 'tf', 'kind') else ' REAL') for c in EV_COLS)},
        PRIMARY KEY (series, tf, n, ts))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS sweep_tests (
        series TEXT, tf TEXT, n INTEGER, hypothesis TEXT, horizon INTEGER, n1 INTEGER, n2 INTEGER, mean1 REAL,
        mean2 REAL, stat REAL, df REAL, p REAL, alpha REAL, passed INTEGER, run_at TEXT,
        PRIMARY KEY (series, tf, n, hypothesis, horizon))""")
    conn.execute("DELETE FROM sweep_events")
    conn.execute("DELETE FROM sweep_tests")
    conn.commit()
    for (name, tf, N), ev in allev.items():
        recs = [(name, tf, N) + tuple(e.get(k) for k in EV_COLS[3:]) for e in ev]
        for j in range(0, len(recs), 2000):
            conn.executemany(f"INSERT INTO sweep_events VALUES ({', '.join('?' * len(EV_COLS))})", recs[j:j + 2000])
            conn.commit()
    at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn.executemany("INSERT INTO sweep_tests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     [(s, tf, N, hy, k, r["n1"], r["n2"], r["mean1"], r["mean2"], r["stat"], r["df"], r["p"],
                       ALPHA, int(ok), at) for s, tf, N, hy, k, r, ok in rows])
    conn.commit()
    return rows


def print_table(conn, only_low_p=None):
    q = ("SELECT series, tf, n, hypothesis, horizon, n1, n2, mean1, mean2, stat, p, passed FROM sweep_tests"
         + ("" if only_low_p is None else f" WHERE p < {float(only_low_p)}")
         + " ORDER BY hypothesis, series, tf, n, horizon")
    bp = (lambda x: f"{1e4 * x:9.2f}" if x is not None else f"{'-':>9s}")
    for s, tf, N, hy, k, n1, n2, m1, m2, st, pv, ok in conn.execute(q):
        print(f"{hy:3s} {s:8s} {tf:3s} N={N:<2d} h={k:<2d} n1={n1 if n1 is not None else '-':>5} "
              f"n2={n2 if n2 is not None else '-':>6} {bp(m1)} {bp(m2)} {'-' if st is None else f'{st:+.3f}':>7s}"
              f" {'-' if pv is None else f'{pv:.2e}':>9}  {'PASS' if ok else 'fail'}")
    print(f"\nalpha = 0.05 / {N_TESTS} = {ALPHA:.7f}. H7 two-sided; others one-sided in the stated direction.")


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", action="store_true")
    g.add_argument("--report", action="store_true")
    ap.add_argument("--db", default=DB_PATH)
    ap.add_argument("--below", type=float, help="report only rows with p below this")
    a = ap.parse_args(argv)
    if a.run:
        conn = sqlite3.connect(a.db, timeout=60)
        rows = run(conn)
        print(f"{sum(r[6] for r in rows)} of {len(rows)} pass; gate (P19.2): {gate(rows) or 'not met'}")
    else:
        conn = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    print_table(conn, a.below)


if __name__ == "__main__":
    sys.exit(main_cli())
