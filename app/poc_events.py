"""
StrategyForge P18.5 (V2_PROMPT 8n, RESEARCH_BACKLOG B16): the volume-profile
POC-retest event study on 15m BTC-USD and ETH-USD. This is the owner's second
anchor, declared before computing.

- **Range:** a mechanical consolidation. The longest window of at least 16 bars,
  ending within the last 96 bars, with ADX(14) < 20 on every bar and a width
  under 3 ATR.
- **Profile:** a fixed-range volume profile in 20 bps bins; the POC and a 70 %
  value area.
- **Breakout:** two closes at least 1 ATR beyond the edge of the range at t-2.
- **Event:** a return to within 0.15 ATR of the POC.

Tests H8-H10 run at three horizons on both pairs (18 tests); alpha is
0.05 / 318. Returns, de-clustering and the Welch / z statistics come from
vwap_events.py, unchanged.

  python poc_events.py --run        # compute, then write poc_events and poc_tests
  python poc_events.py --report     # print the stored table, read-only
"""

import argparse
import math
import sqlite3
import statistics
import sys
from datetime import datetime, timezone

import vwap_events as V

DB_PATH = V.DB_PATH
PAIRS = V.PAIRS
ADX_N, ADX_MAX = 14, 20.0
MIN_RANGE, LOOKBACK = 16, 96
WIDTH_ATR = 3.0
BIN_BPS = 0.002
VALUE_AREA = 0.70
BREAK_ATR, HOLD_CLOSES = 1.0, 2
ZONE_ATR, REARM_ATR = 0.15, 1.0
SETUP_LIFE = 96
ALPHA = 0.05 / 318
HYPOTHESES = {
    "H8": "continuation after a POC retest > the setup's own continuation (H1 construction)",
    "H9": "POC retest vs VWAP touch (two-sided)",
    "H10": "first POC retest > later ones",
}


def adx(h, l, c, n=ADX_N):
    """Wilder's ADX(n); None until defined."""
    m = len(c)
    out = [None] * m
    if m < 2 * n + 1:
        return out
    tr, pdm, ndm = [0.0] * m, [0.0] * m, [0.0] * m
    for i in range(1, m):
        tr[i] = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
        up, dn = h[i] - h[i - 1], l[i - 1] - l[i]
        pdm[i] = up if up > dn and up > 0 else 0.0
        ndm[i] = dn if dn > up and dn > 0 else 0.0
    st, sp, sn = sum(tr[1:n + 1]), sum(pdm[1:n + 1]), sum(ndm[1:n + 1])
    dx = [None] * m

    def _dx(st, sp, sn):
        if st <= 0:
            return 0.0
        p, q = 100 * sp / st, 100 * sn / st
        return 100 * abs(p - q) / (p + q) if p + q > 0 else 0.0
    dx[n] = _dx(st, sp, sn)
    for i in range(n + 1, m):
        st, sp, sn = st - st / n + tr[i], sp - sp / n + pdm[i], sn - sn / n + ndm[i]
        dx[i] = _dx(st, sp, sn)
    a = sum(dx[n:2 * n]) / n
    out[2 * n - 1] = a
    for i in range(2 * n, m):
        a = (a * (n - 1) + dx[i]) / n
        out[i] = a
    return out


def range_lengths(ts, h, l, ax, at):
    """L[e]: the length of the longest qualifying window ending at e (0 if none); windows never span a gap."""
    L = [0] * len(ts)
    for e in range(len(ts)):
        if ax[e] is None or at[e] is None or ax[e] >= ADX_MAX:
            continue
        lim = WIDTH_ATR * at[e]
        hi, lo, s = h[e], l[e], e
        while s - 1 >= 0 and ax[s - 1] is not None and ax[s - 1] < ADX_MAX and ts[s] - ts[s - 1] == V.BAR:
            nh, nl = max(hi, h[s - 1]), min(lo, l[s - 1])
            if nh - nl >= lim:
                break
            hi, lo, s = nh, nl, s - 1
        if hi - lo < lim and e - s + 1 >= MIN_RANGE:
            L[e] = e - s + 1
    return L


def range_at(L, t, first=0):
    """(start, end) of the range at bar t: the longest window ending in [t-95, t], ties to the latest end.
    first: the earliest allowed end (P18.6: the session's first bar)."""
    best = None
    for e in range(max(0, first, t - LOOKBACK + 1), t + 1):
        if L[e] and (best is None or L[e] >= best[1] - best[0] + 1):
            best = (e - L[e] + 1, e)
    return best


def profile(h, l, v, s, e):
    """(POC, VAL, VAH) of the fixed-range profile over bars s..e."""
    lo, hi = min(l[s:e + 1]), max(h[s:e + 1])
    w = BIN_BPS * lo
    nb = max(1, int(math.floor((hi - lo) / w)) + 1)
    vol = [0.0] * nb
    for j in range(s, e + 1):
        a, b = l[j], h[j]
        if b <= a:
            vol[min(nb - 1, int((a - lo) / w))] += v[j]
            continue
        k0, k1 = int((a - lo) / w), min(nb - 1, int((b - lo) / w))
        for k in range(k0, k1 + 1):
            ov = min(b, lo + (k + 1) * w) - max(a, lo + k * w)
            if ov > 0:
                vol[k] += v[j] * ov / (b - a)
    mid = (lo + hi) / 2
    centre = lambda k: lo + (k + 0.5) * w
    top = max(vol)
    poc = min((k for k in range(nb) if vol[k] == top), key=lambda k: (abs(centre(k) - mid), k))
    a = b = poc
    tot, acc = sum(vol), vol[poc]
    while tot > 0 and acc < VALUE_AREA * tot and (a > 0 or b < nb - 1):
        up = vol[b + 1] if b < nb - 1 else -1
        dn = vol[a - 1] if a > 0 else -1
        if up >= dn:
            b += 1
            acc += vol[b]
        else:
            a -= 1
            acc += vol[a]
    return centre(poc), lo + a * w, lo + (b + 1) * w


def outcomes(ts, h, l, c, i, d, a, poc):
    out = {}
    for k in V.HORIZONS:
        out[f"ret_{k}"] = d * (c[i + k] / c[i] - 1) if V.continuous(ts, i, k) else None
    if V.continuous(ts, i, V.MFE_BARS):
        rng = range(i + 1, i + V.MFE_BARS + 1)
        out["mfe_atr"] = max(d * ((h[j] if d > 0 else l[j]) - c[i]) for j in rng) / a
        out["mae_atr"] = max(d * (c[i] - (l[j] if d > 0 else h[j])) for j in rng) / a
    else:
        out["mfe_atr"] = out["mae_atr"] = None
    held = True
    for j in range(i + 1, min(i + V.MFE_BARS + 1, len(ts))):
        if ts[j] - ts[i] > V.MFE_BARS * V.BAR:
            break
        if d * (c[j] - poc) < 0:
            held = False
            break
    out["poc_held"] = int(held)
    return out


def scan(ts, o, h, l, c, v, lo=None, hi=None, first=None):
    """(events, setup bars [(i, d)]) for one pair.
    first (P18.6, stocks): per bar, the index of its session's first bar. When given, a setup ends at the
    session's close and a breakout's range must end in its own session. None (crypto): no sessions."""
    at, ax = V.atr(h, l, c), adx(h, l, c)
    L = range_lengths(ts, h, l, ax, at)
    lo = V.ts_of(V.WINDOW[0]) if lo is None else lo
    hi = V.ts_of(V.WINDOW[1]) if hi is None else hi
    events, setup_bars, S = [], [], None
    for t in range(len(ts)):
        if at[t] is None:
            continue
        in_window = lo <= ts[t] <= hi
        if S is not None:
            d, poc = S["d"], S["poc"]
            if t > S["t0"] + SETUP_LIFE or (first is not None and first[t] != first[S["t0"]]):
                S = None
            else:
                if in_window:
                    setup_bars.append((t, d))
                far = h[t] if d > 0 else l[t]
                near = l[t] if d > 0 else h[t]
                S["far"] = max(S["far"], d * (far - S["edge"]))
                x = d * (far - poc) / at[t]
                if x > S["mx"]:
                    S["mx"], S["mx_i"] = x, t
                if S["armed"] and d * (near - poc) <= ZONE_ATR * at[t]:
                    dist = d * (near - poc) / at[t]
                    kind = "near_miss" if dist > 0 else ("touch" if d * (c[t] - poc) >= 0 else "penetration")
                    S["ordinal"] += 1
                    mi = S["mx_i"]
                    pull, imp = v[mi + 1:t + 1], v[S["leg"]:mi + 1]
                    if in_window:
                        ev = {"ts": ts[t], "anchor": "poc", "side": "long" if d > 0 else "short", "d": d,
                              "type": kind, "ordinal": S["ordinal"], "penetration_atr": max(0.0, -dist),
                              "bars_since_break": t - S["t0"], "bars_to_return": t - mi,
                              "vol_ratio": (sum(pull) / len(pull)) / (sum(imp) / len(imp))
                              if pull and imp and sum(imp) > 0 else None,
                              "speed_atr": (S["mx"] - dist) / max(1, t - mi),
                              "hour_utc": datetime.fromtimestamp(ts[t], timezone.utc).hour,
                              "range_bars": S["dur"], "impulse_atr": S["far"] / at[t],
                              "poc": poc, "val": S["val"], "vah": S["vah"], "atr": at[t], "close": c[t], "i": t}
                        ev.update(outcomes(ts, h, l, c, t, d, at[t], poc))
                        events.append(ev)
                    S["armed"], S["mx"], S["mx_i"], S["leg"] = False, -math.inf, t, t
                elif not S["armed"] and d * (c[t] - poc) >= REARM_ATR * at[t]:
                    S["armed"] = True
                if d * (c[t] - S["opp"]) < 0:              # a close beyond the opposite edge ends it
                    S = None
                continue
        if t < 2 or at[t - 1] is None or ts[t] - ts[t - 2] != 2 * V.BAR:
            continue
        R = range_at(L, t - 2, 0 if first is None else first[t])
        if R is None:
            continue
        s, e = R
        rh, rl = max(h[s:e + 1]), min(l[s:e + 1])
        for d, edge, opp in ((1, rh, rl), (-1, rl, rh)):
            if all(d * (c[j] - edge) >= BREAK_ATR * at[j] for j in (t - 1, t)):
                poc, val, vah = profile(h, l, v, s, e)
                far = max(d * ((h[j] if d > 0 else l[j]) - edge) for j in (t - 1, t))
                mx_i = max((t - 1, t), key=lambda j: d * ((h[j] if d > 0 else l[j]) - poc))
                S = {"d": d, "t0": t, "edge": edge, "opp": opp, "poc": poc, "val": val, "vah": vah,
                     "dur": e - s + 1, "far": far, "armed": True, "ordinal": 0, "leg": t - 1,
                     "mx_i": mx_i, "mx": d * ((h[mx_i] if d > 0 else l[mx_i]) - poc) / at[t]}
                break
    return events, setup_bars


def two_sided(res):
    if res["p"] is not None:
        res = dict(res, p=2 * min(res["p"], 1 - res["p"]))
    return res


def tests_for(pair, events, bench, vwap_events, alpha=None):
    rows = []
    vpool = V.pooled(vwap_events)
    for hz in V.HORIZONS:
        k = f"ret_{hz}"
        ev = V.decluster(events, hz)
        r, b = [e[k] for e in ev], bench[hz]
        sub = b[::hz]
        res = {"n1": len(r), "n2": len(b), "mean1": statistics.mean(r) if r else None,
               "mean2": statistics.mean(b) if b else None, "stat": None, "df": None, "p": None}
        if len(r) >= 2 and len(sub) >= 2:
            se = math.sqrt(statistics.variance(r) / len(r) + statistics.variance(sub) / len(sub))
            z = (res["mean1"] - res["mean2"]) / se if se else 0.0
            res.update(stat=z, p=V.z_upper(z))
        rows.append(("H8", hz, res))
        rows.append(("H9", hz, two_sided(V.welch(r, [e[k] for e in V.decluster(vpool, hz)]))))
        rows.append(("H10", hz, V.welch([e[k] for e in ev if e["ordinal"] == 1],
                                        [e[k] for e in ev if e["ordinal"] >= 2])))
    alpha = ALPHA if alpha is None else alpha
    return [(pair, hy, hz, res, res["p"] is not None and res["p"] < alpha and (hy == "H9" or res["stat"] > 0))
            for hy, hz, res in rows]


COLS = ("pair", "ts", "side", "type", "ordinal", "penetration_atr", "bars_since_break", "bars_to_return",
        "vol_ratio", "speed_atr", "hour_utc", "range_bars", "impulse_atr", "poc", "val", "vah", "atr", "close",
        "ret_4", "ret_8", "ret_16", "mfe_atr", "mae_atr", "poc_held")


def study(conn, log=print):
    """(events by pair, the 18 test rows). Nothing is written."""
    allev, tests = {}, []
    for pair in PAIRS:
        ts, o, h, l, c, v = V.load(conn, pair)
        ev, sb = scan(ts, o, h, l, c, v)
        vw = []
        for anchor in ("utc", "us"):
            vw += V.scan(ts, o, h, l, c, v, anchor)[0]
        tests += tests_for(pair, ev, V.benchmark(ts, c, sb), vw)
        allev[pair] = ev
        log(f"{pair}: {len(ev)} POC retests ({sum(e['ordinal'] == 1 for e in ev)} first,"
            f" {sum(e['d'] > 0 for e in ev)} long), {len(set(sb))} setup bars")
    return allev, tests


def run(conn, log=print):
    allev, tests = study(conn, log)
    conn.execute(f"""CREATE TABLE IF NOT EXISTS poc_events (
        {', '.join(c + (' TEXT' if c in ('pair', 'side', 'type') else ' REAL') for c in COLS)},
        PRIMARY KEY (pair, ts))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS poc_tests (
        pair TEXT, hypothesis TEXT, horizon INTEGER, n1 INTEGER, n2 INTEGER, mean1 REAL, mean2 REAL,
        stat REAL, df REAL, p REAL, alpha REAL, passed INTEGER, run_at TEXT,
        PRIMARY KEY (pair, hypothesis, horizon))""")
    at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("DELETE FROM poc_events")
    conn.execute("DELETE FROM poc_tests")
    for pair, ev in allev.items():
        rows = [tuple([pair] + [e.get(k) for k in COLS[1:]]) for e in ev]
        for i in range(0, len(rows), 1000):
            conn.executemany(f"INSERT INTO poc_events VALUES ({', '.join('?' * len(COLS))})", rows[i:i + 1000])
    conn.executemany("INSERT INTO poc_tests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     [(p, hy, hz, r["n1"], r["n2"], r["mean1"], r["mean2"], r["stat"], r["df"], r["p"], ALPHA,
                       int(ok), at) for p, hy, hz, r, ok in tests])
    conn.commit()
    return tests


def print_table(conn):
    print(f"{'pair':8s} {'hyp':4s} {'h':>3s} {'n1':>6s} {'n2':>7s} {'mean1 bp':>9s} {'mean2 bp':>9s}"
          f" {'stat':>7s} {'p':>9s}  pass")
    bp = (lambda x: f"{1e4 * x:9.2f}" if x is not None else f"{'-':>9s}")
    for p, hy, hz, n1, n2, m1, m2, st, pv, ok in conn.execute(
            "SELECT pair, hypothesis, horizon, n1, n2, mean1, mean2, stat, p, passed FROM poc_tests"
            " ORDER BY CAST(SUBSTR(hypothesis, 2) AS INTEGER), pair, horizon"):
        print(f"{p:8s} {hy:4s} {hz:3d} {n1:6d} {n2 if n2 is not None else '-':>7} {bp(m1)} {bp(m2)}"
              f" {'-' if st is None else f'{st:+.3f}':>7s} {'-' if pv is None else f'{pv:.2e}':>9}"
              f"  {'PASS' if ok else 'fail'}")
    print(f"\nalpha = 0.05 / 318 = {ALPHA:.6f}. H8, H10 one-sided (the stated direction), H9 two-sided.")


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", action="store_true")
    g.add_argument("--report", action="store_true")
    ap.add_argument("--db", default=DB_PATH)
    a = ap.parse_args(argv)
    if a.run:
        conn = sqlite3.connect(a.db, timeout=60)
        tests = run(conn)
        gate = {hz for _, hy, hz, _, ok in tests if hy == "H8" and ok}
        both = [hz for hz in sorted(gate) if all(ok for p, hy, h2, _, ok in tests if hy == "H8" and h2 == hz)]
        print(f"gate (B16): {'OPEN at h=' + str(both) if both else 'not met'}")
    else:
        conn = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    print_table(conn)


if __name__ == "__main__":
    sys.exit(main_cli())
