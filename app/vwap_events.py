"""
StrategyForge Phase 18, P18.2 (V2_PROMPT 8n): the VWAP event ledger on 15m
BTC-USD and ETH-USD, and the 42 declared tests. Every definition is the one
declared in docs/RESEARCH_BACKLOG.md B12 before any data was fetched; this
module implements them and changes none.

  Anchors   utc: 00:00 UTC; us: 09:30 America/New_York (13:30 / 14:30 UTC)
  VWAP      typical price x volume over the session through the bar; sigma
            the volume-weighted s.d. of typical price; bands at 1 and 2 sigma
  ATR(14)   Wilder, continuous across sessions
  Trend     16th+ bar of the session, >= 12 of the last 16 closes on one side
            of VWAP, <= 2 crossings among them
  Event     armed in trend d -> the far extreme reaches >= 1.0 ATR beyond
            VWAP -> on a later bar the near extreme comes within 0.15 ATR of
            VWAP: near-miss (did not reach), touch (reached, closed on the
            trend side), penetration (closed beyond); aborted by an opposite
            trend state; a session start resets everything
  Outcomes  entry at the event bar's close, no costs: d x return at +4, +8,
            +16 bars; MFE / MAE over 16 bars in ATR; VWAP held (no close on
            the wrong side within 16 bars, in-session bars only). A horizon
            is dropped when a stored bar is missing inside it (Coinbase
            outages: 43 and 45 of 70,000 bars)

Tests: 7 hypotheses x 3 horizons x 2 pairs = 42, Bonferroni alpha 0.05 / 42.
Welch tests use Student's t with Welch-Satterthwaite degrees of freedom; H1
uses a z with both standard errors; H7 Spearman's rho with a two-sided
normal approximation. De-clustering at horizon h: in time order, an event is
kept only if no kept event of the same pair opened within the previous h bars.

The ledger is written to `vwap_events` (one row per event, both anchors) and
the test table to `vwap_tests`; both are derived and rebuilt on each run.

  python vwap_events.py --run          # build the ledger and the tests, print the table
  python vwap_events.py --report       # print the stored table, read-only
  python vwap_events.py --run --upday  # P18.2b (B13): long events on up-so-far days, table vwap_tests_upday
"""

import argparse
import json
import math
import os
import sqlite3
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

DB_PATH = os.environ.get("FORGE_DB", "/data/forge.db")
PAIRS = ("BTC-USD", "ETH-USD")
BAR = 900
WINDOW = ("2025-01-01T00:00:00", "2026-12-29T23:45:00")      # event bars (B12), fixed
ATR_N = 14
TREND_BARS, TREND_SIDE, TREND_CROSS = 16, 12, 2
EXTEND_ATR, ZONE_ATR = 1.0, 0.15
HORIZONS = (4, 8, 16)
MFE_BARS = 16
ALPHA = 0.05 / 42
NY = ZoneInfo("America/New_York")
HYPOTHESES = {
    "H1": "continuation after an event > the unconditional trend-direction return",
    "H2": "first retest > later retests",
    "H3": "declining pullback volume > rising",
    "H4": "slow pullbacks > fast",
    "H5": "near-misses > touches (tested for '>=')",
    "H6": "US-anchor events > UTC-anchor events",
    "H7": "crossings at arming predict the return (Spearman, two-sided)",
}


def ts_of(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())


# ------------------------------------------------------------------ data ---

def load(conn, pair):
    """(ts, open, high, low, close, volume) lists of every closed 15m bar."""
    rows = conn.execute("SELECT ts, open, high, low, close, volume FROM candles_15m WHERE pair=? ORDER BY ts",
                        (pair,)).fetchall()
    if rows:
        newest = rows[-1][0]
        rows = [r for r in rows if r[0] + BAR <= newest]               # the newest bar may be forming
    return [list(x) for x in zip(*rows)] if rows else [[], [], [], [], [], []]


def atr(h, l, c, n=ATR_N):
    out = [None] * len(c)
    tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))]
    if len(c) < n:
        return out
    a = sum(tr[:n]) / n
    out[n - 1] = a
    for i in range(n, len(c)):
        a = (a * (n - 1) + tr[i]) / n
        out[i] = a
    return out


def us_anchor(day):
    """Unix ts of 09:30 New York on a calendar date."""
    return int(datetime(day.year, day.month, day.day, 9, 30, tzinfo=NY).timestamp())


def session_start(ts, anchor):
    if anchor == "utc":
        return ts // 86400 * 86400
    if anchor == "rth":                     # P18.4: stock bars, regular hours only; the session is the day
        return us_anchor(datetime.fromtimestamp(ts, timezone.utc).astimezone(NY).date())
    d = datetime.fromtimestamp(ts, timezone.utc).date()
    for k in (1, 0, -1):
        a = us_anchor(d + timedelta(days=k))
        if a <= ts:
            return a
    raise AssertionError("no anchor")


def vwap_series(ts, h, l, c, v, anchor):
    """Per bar: (session start, index in session, vwap, sigma); vwap None while volume is 0."""
    out, cur, pv, vv, p2v, k = [], None, 0.0, 0.0, 0.0, -1
    for i in range(len(ts)):
        s = session_start(ts[i], anchor)
        if s != cur:
            cur, pv, vv, p2v, k = s, 0.0, 0.0, 0.0, -1
        k += 1
        tp = (h[i] + l[i] + c[i]) / 3
        pv += tp * v[i]
        vv += v[i]
        p2v += tp * tp * v[i]
        if vv > 0:
            m = pv / vv
            out.append((s, k, m, math.sqrt(max(p2v / vv - m * m, 0.0))))
        else:
            out.append((s, k, None, None))
    return out


def side(close, vw):
    return 0 if vw is None or close == vw else (1 if close > vw else -1)


def trend_state(sides):
    """(direction or 0, crossings) for the last TREND_BARS sides of the session."""
    nz = [x for x in sides if x]
    cross = sum(1 for a, b in zip(nz, nz[1:]) if a != b)
    up, dn = sides.count(1), sides.count(-1)
    if cross <= TREND_CROSS and up >= TREND_SIDE:
        return 1, cross
    if cross <= TREND_CROSS and dn >= TREND_SIDE:
        return -1, cross
    return 0, cross


# ---------------------------------------------------------------- events ---

def continuous(ts, i, h):
    return i + h < len(ts) and ts[i + h] - ts[i] == h * BAR


def outcomes(ts, h, l, c, sess, i, d, a):
    out = {}
    for k in HORIZONS:
        out[f"ret_{k}"] = d * (c[i + k] / c[i] - 1) if continuous(ts, i, k) else None
    if continuous(ts, i, MFE_BARS):
        far = [h[j] if d > 0 else l[j] for j in range(i + 1, i + MFE_BARS + 1)]
        near = [l[j] if d > 0 else h[j] for j in range(i + 1, i + MFE_BARS + 1)]
        out["mfe_atr"] = max(d * (x - c[i]) for x in far) / a
        out["mae_atr"] = max(d * (c[i] - x) for x in near) / a
    else:
        out["mfe_atr"] = out["mae_atr"] = None
    held = True
    for j in range(i + 1, min(i + MFE_BARS + 1, len(ts))):
        if sess[j][0] != sess[i][0] or ts[j] - ts[i] > MFE_BARS * BAR:
            break
        if sess[j][2] is not None and d * (c[j] - sess[j][2]) < 0:
            held = False
            break
    out["vwap_held"] = int(held)
    return out


def scan(ts, o, h, l, c, v, anchor, lo=None, hi=None):
    """(events, trend bars) for one pair and anchor. Trend bars: [(i, d)] in trend state."""
    a = atr(h, l, c)
    sess = vwap_series(ts, h, l, c, v, anchor)
    lo = ts_of(WINDOW[0]) if lo is None else lo
    hi = ts_of(WINDOW[1]) if hi is None else hi
    events, trend_bars = [], []
    state, d = "idle", 0
    sides, cur = [], None
    for i in range(len(ts)):
        s, k, vw, sg = sess[i]
        if s != cur:
            cur, sides, state, ordinals = s, [], "idle", {1: 0, -1: 0}
        sides.append(side(c[i], vw))
        if vw is None or a[i] is None:
            continue
        T, cross = trend_state(sides[-TREND_BARS:]) if k >= TREND_BARS - 1 else (0, None)
        in_window = lo <= ts[i] <= hi
        if T and in_window:
            trend_bars.append((i, T))
        if state != "idle" and T == -d:
            state = "idle"
        far = h[i] if d > 0 else l[i]
        near = l[i] if d > 0 else h[i]
        if state == "extended" and i > mx_i and d * (near - vw) <= ZONE_ATR * a[i]:
            dist = d * (near - vw) / a[i]
            kind = "near_miss" if dist > 0 else ("touch" if d * (c[i] - vw) >= 0 else "penetration")
            bars_back = i - mx_i
            pull = v[mx_i + 1:i + 1]
            imp = v[ext_start:mx_i + 1]
            ordinals[d] += 1
            if in_window:
                ev = {"ts": ts[i], "anchor": anchor, "side": "long" if d > 0 else "short", "d": d, "type": kind,
                      "distance_atr": mx, "bars_to_return": bars_back,
                      "vol_ratio": (sum(pull) / len(pull)) / (sum(imp) / len(imp)) if imp and sum(imp) > 0 else None,
                      "ordinal": ordinals[d], "penetration_atr": max(0.0, -dist), "speed_atr": (mx - dist) / bars_back,
                      "hour_utc": datetime.fromtimestamp(ts[i], timezone.utc).hour, "crossings": arm_cross,
                      "vwap": vw, "sigma": sg, "atr": a[i], "close": c[i], "i": i}
                ev.update(outcomes(ts, h, l, c, sess, i, d, a[i]))
                events.append(ev)
            state = "idle"
            continue
        if state == "idle" and T:
            state, d, arm_cross, last_in = "armed", T, cross, i
            far = h[i] if d > 0 else l[i]
            near = l[i] if d > 0 else h[i]
        if state == "armed":
            if d * (near - vw) <= ZONE_ATR * a[i]:
                last_in = i
            if d * (far - vw) >= EXTEND_ATR * a[i]:
                state, mx, mx_i = "extended", d * (far - vw) / a[i], i
                ext_start = min(last_in + 1, i)
        elif state == "extended":
            x = d * (far - vw) / a[i]
            if x > mx:
                mx, mx_i = x, i
    return events, trend_bars


# ----------------------------------------------------------------- stats ---

def _betacf(a, b, x):
    qab, qap, qam = a + b, a + 1, a - 1
    cc, dd = 1.0, 1 - qab * x / qap
    dd = 1 / (dd if abs(dd) > 1e-300 else 1e-300)
    hh = dd
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        dd = 1 + aa * dd
        dd = 1 / (dd if abs(dd) > 1e-300 else 1e-300)
        cc = 1 + aa / cc if abs(1 + aa / cc) > 1e-300 else 1e-300
        hh *= dd * cc
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        dd = 1 + aa * dd
        dd = 1 / (dd if abs(dd) > 1e-300 else 1e-300)
        cc = 1 + aa / cc if abs(1 + aa / cc) > 1e-300 else 1e-300
        delta = dd * cc
        hh *= delta
        if abs(delta - 1) < 1e-12:
            break
    return hh


def t_upper(t, df):
    """P(T > t) for Student's t with df degrees of freedom."""
    x = df / (df + t * t)
    lb = math.lgamma(df / 2 + 0.5) - math.lgamma(df / 2) - math.lgamma(0.5)
    bt = math.exp(lb + (df / 2) * math.log(x) + 0.5 * math.log1p(-x))
    ib = bt * _betacf(df / 2, 0.5, x) / (df / 2) if x < (df / 2 + 1) / (df / 2 + 0.5 + 1) else \
        1 - bt * _betacf(0.5, df / 2, 1 - x) / 0.5
    tail = ib / 2
    return tail if t > 0 else 1 - tail


def z_upper(z):
    return 0.5 * math.erfc(z / math.sqrt(2))


def welch(a, b):
    """dict n1, n2, mean1, mean2, t, df, p (one-sided, mean1 > mean2)."""
    out = {"n1": len(a), "n2": len(b), "mean1": statistics.mean(a) if a else None,
           "mean2": statistics.mean(b) if b else None, "stat": None, "df": None, "p": None}
    if len(a) < 2 or len(b) < 2:
        return out
    v1, v2 = statistics.variance(a) / len(a), statistics.variance(b) / len(b)
    if v1 + v2 == 0:
        return out
    t = (out["mean1"] - out["mean2"]) / math.sqrt(v1 + v2)
    df = (v1 + v2) ** 2 / (v1 ** 2 / (len(a) - 1) + v2 ** 2 / (len(b) - 1))
    out.update(stat=t, df=df, p=t_upper(t, df))
    return out


def ranks(x):
    order = sorted(range(len(x)), key=lambda k: x[k])
    r = [0.0] * len(x)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(x, y):
    if len(x) < 3:
        return None, None
    rx, ry = ranks(x), ranks(y)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    rho = num / den if den else 0.0
    z = rho * math.sqrt(len(x) - 1)
    return rho, math.erfc(abs(z) / math.sqrt(2))


def decluster(events, h):
    """Time order; keep an event only if no kept event opened within the previous h bars."""
    kept, last = [], None
    for e in sorted(events, key=lambda e: e["ts"]):
        if e.get(f"ret_{h}") is None:
            continue
        if last is None or e["ts"] - last >= h * BAR:
            kept.append(e)
            last = e["ts"]
    return kept


def pooled(events):
    """Both anchors' events with one row per (bar, direction): the UTC row where both exist."""
    seen, out = set(), []
    for e in sorted(events, key=lambda e: (e["ts"], e["anchor"] != "utc")):
        key = (e["ts"], e["d"])
        if key not in seen:
            seen.add(key)
            out.append(e)
    return out


def tests_for(pair, events, bench, alpha=None):
    """The 21 rows for one pair. bench: {h: [d x ret_h] in time order over deduplicated trend bars}."""
    rows = []
    pool = pooled(events)
    both = {(e["ts"], e["d"]) for e in events if e["anchor"] == "utc"} & \
           {(e["ts"], e["d"]) for e in events if e["anchor"] == "us"}
    med = statistics.median([e["speed_atr"] for e in pool]) if pool else 0     # H4: the pair's median speed
    for h in HORIZONS:
        k = f"ret_{h}"
        ev = decluster(pool, h)
        r = [e[k] for e in ev]
        b = bench[h]
        sub = b[::h]
        res = {"n1": len(r), "n2": len(b), "mean1": statistics.mean(r) if r else None,
               "mean2": statistics.mean(b) if b else None, "stat": None, "df": None, "p": None}
        if len(r) >= 2 and len(sub) >= 2:
            se = math.sqrt(statistics.variance(r) / len(r) + statistics.variance(sub) / len(sub))
            z = (res["mean1"] - res["mean2"]) / se if se else 0.0
            res.update(stat=z, p=z_upper(z))
        rows.append(("H1", h, res))
        rows.append(("H2", h, welch([e[k] for e in ev if e["ordinal"] == 1], [e[k] for e in ev if e["ordinal"] >= 2])))
        rows.append(("H3", h, welch([e[k] for e in ev if e["vol_ratio"] is not None and e["vol_ratio"] < 1],
                                    [e[k] for e in ev if e["vol_ratio"] is not None and e["vol_ratio"] >= 1])))
        rows.append(("H4", h, welch([e[k] for e in ev if e["speed_atr"] < med], [e[k] for e in ev if e["speed_atr"] >= med])))
        rows.append(("H5", h, welch([e[k] for e in ev if e["type"] == "near_miss"], [e[k] for e in ev if e["type"] == "touch"])))
        us = decluster([e for e in events if e["anchor"] == "us" and (e["ts"], e["d"]) not in both], h)
        ut = decluster([e for e in events if e["anchor"] == "utc" and (e["ts"], e["d"]) not in both], h)
        rows.append(("H6", h, welch([e[k] for e in us], [e[k] for e in ut])))
        rho, p = spearman([e["crossings"] for e in ev], r)
        rows.append(("H7", h, {"n1": len(ev), "n2": None, "mean1": None, "mean2": None, "stat": rho, "df": None, "p": p}))
    alpha = ALPHA if alpha is None else alpha
    return [(pair, hyp, h, res, res["p"] is not None and res["p"] < alpha and (hyp == "H7" or res["stat"] > 0))
            for hyp, h, res in rows]


def benchmark(ts, c, trend_bars):
    """{h: [d x ret_h]} over trend bars deduplicated by (bar, direction), time order."""
    uniq = sorted(set(trend_bars))
    return {h: [d * (c[i + h] / c[i] - 1) for i, d in uniq if continuous(ts, i, h)] for h in HORIZONS}


# --------------------------------------------- P18.2b: up-so-far days (B13) ---

ALPHA_UPDAY = 0.05 / 84


def session_opens(ts, o, h, l, c, v, anchor):
    """Per bar: the open of its session's first bar."""
    out, cur, op = [], None, None
    for i, (s0, _, _, _) in enumerate(vwap_series(ts, h, l, c, v, anchor)):
        if s0 != cur:
            cur, op = s0, o[i]
        out.append(op)
    return out


def up_day_filter(ts, o, h, l, c, v, anchor, events, trend_bars):
    """B13: long events and up trend bars whose close is above the session open."""
    op = session_opens(ts, o, h, l, c, v, anchor)
    return ([e for e in events if e["d"] == 1 and e["close"] > op[e["i"]]],
            [(i, d) for i, d in trend_bars if d == 1 and c[i] > op[i]])


def run_upday(conn, log=print):
    """B13 on the same bars: the 42 tests into vwap_tests_upday (F28's vwap_tests stays)."""
    conn.execute("CREATE TABLE IF NOT EXISTS vwap_tests_upday AS SELECT * FROM vwap_tests WHERE 0")
    tests = []
    for pair in PAIRS:
        ts, o, h, l, c, v = load(conn, pair)
        evs, tb = [], []
        for anchor in ("utc", "us"):
            e, t = scan(ts, o, h, l, c, v, anchor)
            e, t = up_day_filter(ts, o, h, l, c, v, anchor, e, t)
            evs += e
            tb += t
        tests += tests_for(pair, evs, benchmark(ts, c, tb), alpha=ALPHA_UPDAY)
        log(f"{pair}: {len(evs)} long events on up-so-far days ({sum(e['anchor'] == 'utc' for e in evs)} UTC,"
            f" {sum(e['anchor'] == 'us' for e in evs)} US), {len(set(tb))} benchmark bars")
    at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("DELETE FROM vwap_tests_upday")
    conn.executemany("INSERT INTO vwap_tests_upday VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     [(p, hy, h, r["n1"], r["n2"], r["mean1"], r["mean2"], r["stat"], r["df"], r["p"], ALPHA_UPDAY,
                       int(ok), at) for p, hy, h, r, ok in tests])
    conn.commit()


# --------------------------------------------------------------- storage ---

COLS = ("pair", "ts", "anchor", "side", "type", "distance_atr", "bars_to_return", "vol_ratio", "ordinal",
        "penetration_atr", "speed_atr", "hour_utc", "crossings", "vwap", "sigma", "atr", "close",
        "ret_4", "ret_8", "ret_16", "mfe_atr", "mae_atr", "vwap_held")


def ensure_tables(conn):
    conn.execute(f"""CREATE TABLE IF NOT EXISTS vwap_events (
        {', '.join(c + (' TEXT' if c in ('pair', 'anchor', 'side', 'type') else ' REAL') for c in COLS)},
        PRIMARY KEY (pair, ts, anchor, side))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS vwap_tests (
        pair TEXT, hypothesis TEXT, horizon INTEGER, n1 INTEGER, n2 INTEGER, mean1 REAL, mean2 REAL,
        stat REAL, df REAL, p REAL, alpha REAL, passed INTEGER, run_at TEXT,
        PRIMARY KEY (pair, hypothesis, horizon))""")
    conn.commit()


def run(conn, log=print):
    """Compute everything for both pairs first, then replace the two tables."""
    all_events, all_tests, summary = [], [], {}
    for pair in PAIRS:
        ts, o, h, l, c, v = load(conn, pair)
        evs, tb = [], []
        for anchor in ("utc", "us"):
            e, t = scan(ts, o, h, l, c, v, anchor)
            evs += e
            tb += t
        for e in evs:
            e["pair"] = pair
        all_events += evs
        all_tests += tests_for(pair, evs, benchmark(ts, c, tb))
        summary[pair] = {"bars": len(ts), "events": len(evs), "trend_bars": len(set(tb))}
        log(f"{pair}: {len(ts)} bars, {len(evs)} events ({sum(e['anchor'] == 'utc' for e in evs)} UTC,"
            f" {sum(e['anchor'] == 'us' for e in evs)} US), {len(set(tb))} trend-state bars")
    at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("DELETE FROM vwap_events")
    rows = [tuple(e.get(k) for k in COLS) for e in all_events]
    for i in range(0, len(rows), 500):
        conn.executemany(f"INSERT INTO vwap_events VALUES ({', '.join('?' * len(COLS))})", rows[i:i + 500])
    conn.execute("DELETE FROM vwap_tests")
    conn.executemany("INSERT INTO vwap_tests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     [(p, hy, h, r["n1"], r["n2"], r["mean1"], r["mean2"], r["stat"], r["df"], r["p"], ALPHA,
                       int(ok), at) for p, hy, h, r, ok in all_tests])
    conn.commit()
    return summary


def print_table(conn, table="vwap_tests"):
    print(f"{'pair':8s} {'hyp':4s} {'h':>3s} {'n1':>6s} {'n2':>7s} {'mean1 bp':>9s} {'mean2 bp':>9s}"
          f" {'stat':>7s} {'p':>9s}  pass")
    for p, hy, h, n1, n2, m1, m2, st, df, pv, ok in conn.execute(
            f"SELECT pair, hypothesis, horizon, n1, n2, mean1, mean2, stat, df, p, passed FROM {table}"
            " ORDER BY hypothesis, pair, horizon"):
        bp = (lambda x: f"{1e4 * x:9.2f}" if x is not None else f"{'-':>9s}")
        print(f"{p:8s} {hy:4s} {h:3d} {n1 if n1 is not None else '-':>6} {n2 if n2 is not None else '-':>7}"
              f" {bp(m1)} {bp(m2)} {st if st is None else round(st, 3)!s:>7s} {pv if pv is None else f'{pv:.2e}':>9}"
              f"  {'PASS' if ok else 'fail'}")
    al = conn.execute(f"SELECT MAX(alpha) FROM {table}").fetchone()[0]
    print(f"\nalpha = {al:.6f}. H1-H6 one-sided (the stated direction), H7 two-sided.")


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", action="store_true")
    g.add_argument("--report", action="store_true")
    ap.add_argument("--upday", action="store_true", help="P18.2b / B13: long events on up-so-far days")
    ap.add_argument("--db", default=DB_PATH)
    a = ap.parse_args(argv)
    if a.run:
        conn = sqlite3.connect(a.db, timeout=60)
        ensure_tables(conn)
        run_upday(conn) if a.upday else run(conn)
    else:
        conn = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    print_table(conn, "vwap_tests_upday" if a.upday else "vwap_tests")


if __name__ == "__main__":
    sys.exit(main_cli())
