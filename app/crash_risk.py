"""
P7.11 systemic crash-risk panel: nine published stress indicators, each in a
green / yellow / red zone by fixed conventional thresholds, and (P7.11 (3)) a
0-100 composite. Context only: no strategy reads it, and nothing here names an
instrument to buy or sell. Weights and thresholds are conventions, not fitted.

The nine, in display order (series stored by market_context.py in `context`):

  1 t10y2y    10-year minus 2-year Treasury yield, %       FRED T10Y2Y, daily
  2 cape      Shiller cyclically adjusted P/E              Shiller ie_data.xls, monthly
  3 breadth   6-month % change of the RSP / SPY close ratio  Alpaca RSP, Tiingo SPY, daily
  4 neworder  new orders, nondefense capital goods ex aircraft, year-on-year %   FRED NEWORDER, monthly
  5 hy_oas    high-yield bond spread, %                    FRED BAMLH0A0HYM2, daily (FRED: 3 years only)
  6 funding   3-month financial commercial paper minus 3-month T-bill, %   FRED DCPF3M - DTB3, daily
              (SOFR - EFFR shown alongside where it exists)
  7 stlfsi4   St. Louis Fed financial stress index         FRED STLFSI4, weekly
  8 vix       VIX close                                    CBOE, daily
  9 sahm      Sahm rule, real-time                         FRED SAHMREALTIME, monthly

As-of rule: a value counts on a day only once it was published. Daily series
count from their own date; weekly STLFSI4 from 7 days after its week; the
monthly ones from their month's first day plus a fixed release lag (CAPE 35
days, NEWORDER 58, SAHM 38). The lags are conventions, shown on screen. A value
older than its MAX_AGE is treated as missing.

  python crash_risk.py         # zones today; composite history (P7.11 (3))
"""

import json
import sqlite3
from bisect import bisect_right
from datetime import date, timedelta

import market_context as M

# key: (title, series id, direction, (green|yellow edge, yellow|red edge), (green anchor, red anchor),
#       weight, release lag days, max age days, unit)
# direction "low_bad": lower is worse (yield curve, breadth, new orders). Anchors are where the green
# zone starts (0 points) and where the red zone tops out (100 points); conventions, shown on screen.
INDICATORS = {
    "t10y2y": ("Yield curve (10y - 2y)", "T10Y2Y", "low_bad", (0.50, 0.0), (2.5, -1.0), 2, 0, 10, "%"),
    "cape": ("Shiller CAPE", "Shiller ie_data.xls", "high_bad", (22.0, 32.0), (10.0, 45.0), 1, 35, 80, ""),
    "breadth": ("Breadth (RSP vs SPY, 6 months)", "RSP/SPY", "low_bad", (-1.0, -4.0), (5.0, -12.0), 1, 0, 10, "%"),
    "neworder": ("Capital goods orders, year on year", "NEWORDER", "low_bad", (None, None), (None, None), 1, 58, 100, "%"),
    "hy_oas": ("High-yield bond spread", "BAMLH0A0HYM2", "high_bad", (3.5, 5.0), (2.5, 10.0), 2, 0, 10, "%"),
    "funding": ("Funding spread (CP - T-bill)", "DCPF3M - DTB3", "high_bad", (0.15, 0.35), (0.0, 1.0), 1, 0, 10, "%"),
    "stlfsi4": ("St. Louis Fed stress index", "STLFSI4", "high_bad", (0.0, 1.0), (-1.5, 5.0), 2, 7, 21, ""),
    "vix": ("VIX", "VIXCLS / CBOE VIX", "high_bad", (18.0, 28.0), (10.0, 60.0), 1, 0, 10, ""),
    "sahm": ("Sahm rule", "SAHMREALTIME", "high_bad", (0.30, 0.50), (0.0, 1.5), 2, 38, 100, ""),
}
ORDER = list(INDICATORS)
BREADTH_SESSIONS = 126
NEWORDER_PCT = (0.40, 0.20)            # green above the 40th percentile, red below the 20th
NEWORDER_ANCHOR_PCT = (0.90, 0.05)
UNINVERT_DAYS = 90


def ensure_tables(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS crash_composite (
        date TEXT PRIMARY KEY, score REAL, label TEXT, n_series INTEGER, missing TEXT, points TEXT)""")
    conn.commit()


# ------------------------------------------------------------- series ---

def raw(conn):
    """{key: [(observation date, value)]} for the nine, oldest first."""
    out = {k: M.series(conn, k) for k in ("t10y2y", "cape", "hy_oas", "stlfsi4", "vix", "sahm")}
    cp, tb = dict(M.series(conn, "dcpf3m")), dict(M.series(conn, "dtb3"))
    out["funding"] = sorted((d, cp[d] - tb[d]) for d in cp if d in tb)
    out["neworder"] = yoy(M.series(conn, "neworder"))
    out["breadth"] = breadth(conn)
    return out


def yoy(monthly):
    """Year-on-year % change of a monthly series."""
    by = {(d.year, d.month): v for d, v in monthly}
    return [(d, 100.0 * (v / by[(d.year - 1, d.month)] - 1)) for d, v in monthly
            if (d.year - 1, d.month) in by and by[(d.year - 1, d.month)]]


def breadth(conn):
    """6-month (126-session) % change of the RSP / SPY close ratio."""
    def closes(sym):
        return {M._day(t): c for t, c in conn.execute(
            "SELECT ts, close FROM candles WHERE pair=? AND close > 0 ORDER BY ts", (sym,))}
    r, s = closes("RSP"), closes("SPY")
    days = sorted(d for d in r if d in s)
    ratio = [(d, r[d] / s[d]) for d in days]
    return [(ratio[i][0], 100.0 * (ratio[i][1] / ratio[i - BREADTH_SESSIONS][1] - 1))
            for i in range(BREADTH_SESSIONS, len(ratio))]


def sofr_effr(conn):
    a, b = dict(M.series(conn, "sofr")), dict(M.series(conn, "effr"))
    return sorted((d, a[d] - b[d]) for d in a if d in b)


def neworder_zones(hist):
    """(edges, anchors) from NEWORDER YoY's own history: green above the 40th
    percentile, red below the 20th; anchors at the 90th and 5th."""
    v = sorted(x for _, x in hist)
    if len(v) < 20:
        return (None, None), (None, None)
    q = lambda p: v[min(len(v) - 1, int(p * len(v)))]   # noqa: E731
    return (q(NEWORDER_PCT[0]), q(NEWORDER_PCT[1])), (q(NEWORDER_ANCHOR_PCT[0]), q(NEWORDER_ANCHOR_PCT[1]))


def spec(key, hist=None):
    """(title, series id, direction, edges, anchors, weight, lag, max age, unit), NEWORDER's edges filled in."""
    s = list(INDICATORS[key])
    if key == "neworder":
        s[3], s[4] = neworder_zones(hist or [])
    return tuple(s)


def usable(key, obs):
    """The day an observation dated obs was published (its as-of date)."""
    lag = INDICATORS[key][6]
    return obs + timedelta(days=lag)


def as_of(hist, key, day):
    """(value, observation date, published date) of the latest observation
    published on or before day and not older than MAX_AGE; else (None, None, None)."""
    pub = [usable(key, d) for d, _ in hist]
    k = bisect_right(pub, day) - 1
    if k < 0:
        return None, None, None
    obs, v = hist[k]
    if (day - pub[k]).days > INDICATORS[key][7]:
        return None, obs, pub[k]
    return v, obs, pub[k]


# -------------------------------------------------------------- zones ---

def zone(key, value, sp):
    """'green' / 'yellow' / 'red' by the fixed edges."""
    if value is None or sp[3][0] is None:
        return None
    g, r = sp[3]
    if sp[2] == "high_bad":
        if key == "sahm":
            return "green" if value < g else ("yellow" if value < r else "red")     # red at >= 0.50
        return "green" if value < g else ("yellow" if value <= r else "red")
    return "green" if value > g else ("yellow" if value >= r else "red")


def points(key, value, sp):
    """0-100: 0-33.3 across the green zone, 33.3-66.7 across yellow, 66.7-100
    across red, linear inside each, clamped at the anchors."""
    if value is None or sp[3][0] is None:
        return None
    (g, r), (a0, a1) = sp[3], sp[4]
    if sp[2] == "low_bad":                              # flip so that higher means worse
        value, g, r, a0, a1 = -value, -g, -r, -a0, -a1

    def lerp(x, x0, x1, y0, y1):
        if x1 == x0:
            return y1
        t = min(1.0, max(0.0, (x - x0) / (x1 - x0)))
        return y0 + t * (y1 - y0)
    if value < g:
        return lerp(value, a0, g, 0.0, 100 / 3)
    if value <= r:
        return lerp(value, g, r, 100 / 3, 200 / 3)
    return lerp(value, r, a1, 200 / 3, 100.0)


def uninverted(hist, day):
    """True if the yield curve crossed from below 0 to above 0 within the last 90 days."""
    recent = [(d, v) for d, v in hist if day - timedelta(days=UNINVERT_DAYS) <= d <= day]
    before = [v for d, v in hist if d < day - timedelta(days=UNINVERT_DAYS)][-1:]
    seq = before + [v for _, v in recent]
    return any(a < 0 <= b for a, b in zip(seq, seq[1:])) and bool(seq) and seq[-1] > 0


def gauges(conn, day=None, data=None):
    """Today's nine gauges: value, observation and published dates, zone, points."""
    day = day or date.today()
    data = data or raw(conn)
    out = []
    for k in ORDER:
        sp = spec(k, data[k] if k == "neworder" else None)
        v, obs, pub = as_of(data[k], k, day)
        g = {"key": k, "title": sp[0], "series_id": sp[1], "value": v, "obs_date": obs and obs.isoformat(),
             "published": pub and pub.isoformat(), "release_lag_days": sp[6], "zone": zone(k, v, sp),
             "points": points(k, v, sp), "weight": sp[5], "unit": sp[8], "edges": sp[3], "anchors": sp[4],
             "direction": sp[2], "stale": v is None and obs is not None}
        if k == "t10y2y":
            g["uninverted_90d"] = uninverted(data[k], day)
        if k == "funding":
            se = [(d, x) for d, x in sofr_effr(conn) if d <= day]
            g["sofr_effr"] = {"value": se[-1][1], "date": se[-1][0].isoformat()} if se else None
        out.append(g)
    return out


def run(conn):
    g = gauges(conn)
    zones = ", ".join(f"{x['key']} {x['zone'] or 'n/a'}" for x in g)
    return f"crash risk: {zones}"


if __name__ == "__main__":
    import main
    print(run(sqlite3.connect(main.DB_PATH, timeout=main.DB_TIMEOUT_S)))
