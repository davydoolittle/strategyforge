"""
P7.11 systemic crash-risk panel: ten stress indicators (nine published, one computed here), each in a
green / yellow / red zone by fixed conventional thresholds, and (P7.11 (3)) a
0-100 composite. Context only: no strategy reads it, and nothing here names an
instrument to buy or sell. Weights and thresholds are conventions, not fitted.

The ten, in display order (series 1-9 stored by market_context.py in `context`; 10 computed here):

  1 t10y2y    10-year minus 2-year Treasury yield, %       FRED T10Y2Y, daily
  2 cape      Shiller cyclically adjusted P/E              Shiller ie_data.xls, monthly
  3 breadth   6-month % change of the RSP / SPY close ratio  Alpaca RSP, Tiingo SPY, daily
  4 neworder  new orders, nondefense capital goods ex aircraft, year-on-year %   FRED NEWORDER, monthly
  5 hy_oas    high-yield bond spread, %                    FRED BAMLH0A0HYM2, daily (FRED: 3 years only)
  6 funding   two sources: 3-month financial commercial paper minus 3-month T-bill
              (FRED DCPF3M - DTB3, daily, from 1997) is primary and the history; SOFR - EFFR
              (FRED, daily, from 2018-04) is the fallback when it is stale. See funding_pick().
  7 stlfsi4   St. Louis Fed financial stress index         FRED STLFSI4, weekly
  8 vix       VIX close                                    CBOE, daily
  9 sahm      Sahm rule, real-time                         FRED SAHMREALTIME, monthly
 10 breadth200  % of today's S&P 100 members closing above their 200-day SMA (P7.12; table
              breadth_sp100, with the % above the 50-day), daily from the tracker's Alpaca bars.
              Today's members are used for the whole history, so the past is survivor-biased.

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
    "funding": ("Funding spread", "DCPF3M - DTB3 (fallback SOFR - EFFR)", "high_bad", (0.15, 0.35), (0.0, 1.0), 1, 0, 10, "%"),
    "stlfsi4": ("St. Louis Fed stress index", "STLFSI4", "high_bad", (0.0, 1.0), (-1.5, 5.0), 2, 7, 21, ""),
    "vix": ("VIX", "VIXCLS / CBOE VIX", "high_bad", (18.0, 28.0), (10.0, 60.0), 1, 0, 10, ""),
    "sahm": ("Sahm rule", "SAHMREALTIME", "high_bad", (0.30, 0.50), (0.0, 1.5), 2, 38, 100, ""),
    "breadth200": ("Breadth: % above 200-day", "S&P 100 members > 200-day SMA", "low_bad", (60.0, 40.0),
                   (85.0, 10.0), 1, 0, 10, "%"),
}
ORDER = list(INDICATORS)
BREADTH_SESSIONS = 126
NEWORDER_PCT = (0.40, 0.20)            # green above the 40th percentile, red below the 20th
NEWORDER_ANCHOR_PCT = (0.90, 0.05)
UNINVERT_DAYS = 90
BREADTH_MIN_MEMBERS = 80     # a day counts once >= 80 of today's members have the SMA's history
NARROW_HIGH, NARROW_BREADTH, WASHOUT = 0.03, 50.0, 20.0
CHANGE_SESSIONS, FWD_SESSIONS = 20, 126


def ensure_tables(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS crash_composite (
        date TEXT PRIMARY KEY, score REAL, label TEXT, n_series INTEGER, missing TEXT, points TEXT)""")
    conn.execute("CREATE TABLE IF NOT EXISTS crash_calibration (id INTEGER PRIMARY KEY CHECK (id = 1),"
                 " computed_on TEXT, json TEXT)")
    conn.commit()


# ------------------------------------------------------------- series ---

def raw(conn):
    """{key: [(observation date, value)]} for the ten, oldest first."""
    out = {k: M.series(conn, k) for k in ("t10y2y", "cape", "hy_oas", "stlfsi4", "vix", "sahm")}
    cp, tb = dict(M.series(conn, "dcpf3m")), dict(M.series(conn, "dtb3"))
    out["funding"] = sorted((d, cp[d] - tb[d]) for d in cp if d in tb)          # DCPF3M - DTB3
    out["funding_sofr"] = sofr_effr(conn)                                         # SOFR - EFFR
    out["neworder"] = yoy(M.series(conn, "neworder"))
    out["breadth"] = breadth(conn)
    out["breadth200"], out["breadth50"] = stored_breadth(conn)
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


def members(conn):
    """Today's S&P 100 members (tracker.py's table); [] before the tracker has run."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='sp100_members'").fetchone():
        return []
    return [r[0] for r in conn.execute("SELECT symbol FROM sp100_members WHERE active=1 ORDER BY symbol")]


def compute_breadth(conn, syms=None):
    """[(day, n200, above200, n50, above50)] from each member's daily closes: a member
    counts for an SMA on a day once it has that many closes up to and including the day."""
    syms = members(conn) if syms is None else syms
    tally = {}
    for sym in syms:
        closes = [(M._day(t), c) for t, c in conn.execute(
            "SELECT ts, close FROM candles WHERE pair=? AND close > 0 ORDER BY ts", (sym,))]
        run200 = run50 = 0.0
        for i, (d, c) in enumerate(closes):
            run200 += c
            run50 += c
            if i >= 200:
                run200 -= closes[i - 200][1]
            if i >= 50:
                run50 -= closes[i - 50][1]
            t = tally.setdefault(d, [0, 0, 0, 0])
            if i >= 199:
                t[0] += 1
                t[1] += c > run200 / 200
            if i >= 49:
                t[2] += 1
                t[3] += c > run50 / 50
    return [(d, *tally[d]) for d in sorted(tally)]


def ensure_breadth_table(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS breadth_sp100 (
        date TEXT PRIMARY KEY, n200 INTEGER, above200 INTEGER, pct200 REAL, n50 INTEGER, above50 INTEGER,
        pct50 REAL)""")


def store_breadth(conn, rows):
    ensure_breadth_table(conn)
    recs = [(d.isoformat(), n2, a2, 100.0 * a2 / n2 if n2 >= BREADTH_MIN_MEMBERS else None,
             n5, a5, 100.0 * a5 / n5 if n5 >= BREADTH_MIN_MEMBERS else None) for d, n2, a2, n5, a5 in rows]
    conn.execute("DELETE FROM breadth_sp100")
    for i in range(0, len(recs), 500):
        conn.executemany("INSERT INTO breadth_sp100 VALUES (?, ?, ?, ?, ?, ?, ?)", recs[i:i + 500])
        conn.commit()


def stored_breadth(conn):
    """([(day, % above 200-day)], [(day, % above 50-day)]) from breadth_sp100, oldest first."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='breadth_sp100'").fetchone():
        return [], []
    rows = conn.execute("SELECT date, pct200, pct50 FROM breadth_sp100 ORDER BY date").fetchall()
    return ([(date.fromisoformat(d), a) for d, a, _ in rows if a is not None],
            [(date.fromisoformat(d), b) for d, _, b in rows if b is not None])


def breadth_extras(data, spy, day):
    """The breadth gauge's extras: % above the 50-day, the 20-session change and the two badges."""
    b2 = [(d, v) for d, v in data["breadth200"] if d <= day]
    b5 = [(d, v) for d, v in data["breadth50"] if d <= day]
    if not b2:
        return {}
    v = b2[-1][1]
    ch = v - b2[-1 - CHANGE_SESSIONS][1] if len(b2) > CHANGE_SESSIONS else None
    s = [c for d, c in spy if d <= day][-252:]
    near_high = bool(s) and s[-1] >= (1 - NARROW_HIGH) * max(s)
    return {"pct50": b5[-1][1] if b5 else None, "change_20": ch,
            "narrow_rally": near_high and v < NARROW_BREADTH, "washout": v < WASHOUT,
            "spy_off_high": (1 - s[-1] / max(s)) if s else None}


def breadth_record(series, spy, below, rearm=None):
    """Each first entry below `below` (after REARM_SESSIONS sessions without one), with SPY's
    worst fall over the next 12 months and its 6-month forward return."""
    rearm = REARM_SESSIONS if rearm is None else rearm
    days = [d for d, _ in spy]
    out, last_i, prev = [], None, None
    for i, (d, v) in enumerate(series):
        hit = v < below
        if hit and (prev is None or prev >= below) and (last_i is None or i - last_i >= rearm):
            dd, complete = max_drawdown_after(spy, d)
            k = bisect_right(days, d) - 1
            fwd = spy[k + FWD_SESSIONS][1] / spy[k][1] - 1 if 0 <= k and k + FWD_SESSIONS < len(spy) else None
            out.append({"date": d.isoformat(), "value": v, "drawdown_12m": dd, "fwd_6m": fwd,
                        "already_down": drawdown_before(spy, d),
                        "class": ("pending" if not complete else "hit" if dd >= HIT else
                                  "partial" if dd >= PARTIAL else "false alarm")})
        if hit:
            last_i = i
        prev = v
    return out


def _median(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def breadth_summary(data, spy):
    red = breadth_record(data["breadth200"], spy, INDICATORS["breadth200"][3][1])
    wash = breadth_record(data["breadth200"], spy, WASHOUT)
    return {"start": data["breadth200"][0][0].isoformat() if data["breadth200"] else None,
            "red": red, "washout": wash,
            "median_fwd_6m_red": _median([r["fwd_6m"] for r in red]),
            "median_fwd_6m_washout": _median([r["fwd_6m"] for r in wash])}


def sofr_effr(conn):
    a, b = dict(M.series(conn, "sofr")), dict(M.series(conn, "effr"))
    return sorted((d, a[d] - b[d]) for d in a if d in b)


# Funding spread, two sources (owner's rule, 2026-12-13; primary swapped to
# commercial paper 2026-12-15, because SOFR - EFFR tracks repo plumbing, not
# bank credit, and stayed calm in March 2020):
#   today's value: DCPF3M - DTB3 when it is at most FRESH_TD trading days old;
#   otherwise SOFR - EFFR (from SPLICE) when at most STALE_TD trading days old;
#   otherwise DCPF3M - DTB3 if it is at most STALE_TD old; otherwise stale
#   (both older than STALE_TD) and left out of the score.
#   History: the same rule on every day; before SPLICE there is no fallback.
# Trading days follow the stored VIX calendar, plus weekdays after its last date.
SPLICE = date(2018, 4, 1)
FRESH_TD, STALE_TD = 3, 10


def trading_age(cal, obs, day):
    """Trading days after obs up to and including day."""
    n = bisect_right(cal, day) - bisect_right(cal, obs)
    d = max(obs, cal[-1]) if cal else obs
    while d < day:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def _latest(hist, dates, day):
    k = bisect_right(dates, day) - 1
    return hist[k] if k >= 0 else None


def funding_pick(day, sofr, cp, cal, sofr_dates=None, cp_dates=None):
    """{'value', 'source', 'sofr': {...}|None, 'cp': {...}|None} for day; value None when stale or absent."""
    sofr_dates = sofr_dates if sofr_dates is not None else [d for d, _ in sofr]
    cp_dates = cp_dates if cp_dates is not None else [d for d, _ in cp]

    def one(hist, dates, name):
        x = _latest(hist, dates, day)
        return None if x is None else {"value": x[1], "date": x[0], "age_td": trading_age(cal, x[0], day), "series": name}
    s = one(sofr, sofr_dates, "SOFR - EFFR") if day >= SPLICE else None
    c = one(cp, cp_dates, "DCPF3M - DTB3")
    if c and c["age_td"] <= FRESH_TD:
        use = c
    elif s and s["age_td"] <= STALE_TD:
        use = s
    elif c and c["age_td"] <= STALE_TD:
        use = c
    else:
        use = None
    return {"value": use and use["value"], "source": use and use["series"], "date": use and use["date"],
            "sofr": s, "cp": c}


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
    """Today's ten gauges: value, observation and published dates, zone, points."""
    day = day or date.today()
    data = data or raw(conn)
    out = []
    for k in ORDER:
        sp = spec(k, data[k] if k == "neworder" else None)
        if k == "funding":
            fp = funding_pick(day, data["funding_sofr"], data["funding"], [d for d, _ in data["vix"]])
            v, obs = fp["value"], fp["date"] or max([x["date"] for x in (fp["sofr"], fp["cp"]) if x], default=None)
            pub = obs
        else:
            v, obs, pub = as_of(data[k], k, day)
        g = {"key": k, "title": sp[0], "series_id": sp[1], "value": v, "obs_date": obs and obs.isoformat(),
             "published": pub and pub.isoformat(), "release_lag_days": sp[6], "zone": zone(k, v, sp),
             "points": points(k, v, sp), "weight": sp[5], "unit": sp[8], "edges": sp[3], "anchors": sp[4],
             "direction": sp[2], "stale": v is None and obs is not None}
        if k == "t10y2y":
            g["uninverted_90d"] = uninverted(data[k], day)
        if k == "breadth200":
            g.update(breadth_extras(data, spy_closes(conn), day))
        if k == "funding":
            iso = lambda x: x and {**x, "date": x["date"].isoformat()}   # noqa: E731
            g["source"] = fp["source"]
            g["sofr_effr"], g["cp_tbill"] = iso(fp["sofr"]), iso(fp["cp"])
            g["rule"] = (f"CP - T-bill when at most {FRESH_TD} trading days old, else SOFR - EFFR; "
                         f"stale only when both are older than {STALE_TD}")
        out.append(g)
    return out


# ---------------------------------------------------------- composite ---
#
# Each indicator's points (0-100, above) weighted 2x for hy_oas, stlfsi4,
# t10y2y and sahm, 1x for the rest; the weighted mean over the indicators
# published on that day, on every trading day where at least 7 of the 10 are.

MIN_SERIES = 7
LABELS = ((35, "normal"), (50, "elevated"), (65, "stress"))
CRASHES = (("2000-03-01", "2002-10-31", "2000-02 bust"), ("2007-10-01", "2009-03-31", "2008 crisis"),
           ("2020-02-01", "2020-04-30", "2020 Covid crash"), ("2022-01-01", "2022-10-31", "2022 bear market"))
ALARMS = (65, 50)
REARM_SESSIONS = 63          # a new alarm only after 3 months without one (convention)
DD_SESSIONS = 252            # drawdown measured over the following 12 months
HIT, PARTIAL = 0.20, 0.10
FOOTER = ("Weights and thresholds are conventions, not fitted; see the alarm table for how often this meter has "
          "been right.")


def label(score):
    for edge, name in LABELS:
        if score < edge or (name == "stress" and score <= edge):
            return name
    return "crisis range"


def composite_on(data, day, specs, pubs, fund=None):
    """fund: funding_pick(day, ...); computed here when not given."""
    if fund is None and "funding_sofr" in data:
        fund = funding_pick(day, data["funding_sofr"], data["funding"], [d for d, _ in data["vix"]])
    pts, missing = {}, []
    for k in ORDER:
        if k == "funding" and fund is not None:
            p = points(k, fund["value"], specs[k]) if fund["value"] is not None else None
            if p is None:
                missing.append(k)
            else:
                pts[k] = p
            continue
        hist = data.get(k, [])                          # a series not in data counts as missing
        kk = bisect_right(pubs.get(k, []), day) - 1
        if kk < 0 or (day - pubs[k][kk]).days > INDICATORS[k][7]:
            missing.append(k)
            continue
        p = points(k, hist[kk][1], specs[k])
        if p is None:
            missing.append(k)
        else:
            pts[k] = p
    if len(pts) < MIN_SERIES:
        return None, pts, missing
    w = sum(INDICATORS[k][5] for k in pts)
    return sum(INDICATORS[k][5] * p for k, p in pts.items()) / w, pts, missing


def history(conn, data=None):
    """[(day, score, label, missing, points)] on every trading day (VIX's
    calendar) with at least MIN_SERIES indicators published."""
    data = data or raw(conn)
    specs = {k: spec(k, data[k] if k == "neworder" else None) for k in ORDER}
    pubs = {k: [usable(k, d) for d, _ in data.get(k, [])] for k in ORDER}
    cal = [d for d, _ in data["vix"]]
    sofr, cp = data.get("funding_sofr", []), data["funding"]
    sd, cd = [d for d, _ in sofr], [d for d, _ in cp]
    out = []
    for day in cal:
        fund = funding_pick(day, sofr, cp, cal, sd, cd)
        sc, pts, missing = composite_on(data, day, specs, pubs, fund)
        if sc is not None:
            out.append((day, sc, label(sc), missing, pts))
    return out


def store(conn, hist):
    ensure_tables(conn)
    rows = [(d.isoformat(), sc, lb, len(ORDER) - len(miss), json.dumps(miss), json.dumps({k: round(v, 2) for k, v in pts.items()}))
            for d, sc, lb, miss, pts in hist]
    conn.execute("DELETE FROM crash_composite")
    for i in range(0, len(rows), 500):
        conn.executemany("INSERT INTO crash_composite VALUES (?, ?, ?, ?, ?, ?)", rows[i:i + 500])
        conn.commit()


# -------------------------------------------------------- calibration ---

def peaks(hist):
    """The composite's highest value and its date inside each crash window."""
    out = []
    for a, b, name in CRASHES:
        span = [(d, sc, miss) for d, sc, _, miss, _ in hist if a <= d.isoformat() <= b]
        if not span:
            out.append({"window": name, "from": a, "to": b, "peak": None})
            continue
        d, sc, miss = max(span, key=lambda x: x[1])
        out.append({"window": name, "from": a, "to": b, "peak": sc, "date": d.isoformat(), "missing": miss})
    return out


def spy_closes(conn):
    return [(M._day(t), c) for t, c in conn.execute(
        "SELECT ts, close FROM candles WHERE pair='SPY' AND close > 0 ORDER BY ts")]


def max_drawdown_after(spy, day, n=DD_SESSIONS):
    """Worst peak-to-trough fall of SPY within the n sessions starting at day's
    close; (drawdown, complete) where complete says n sessions exist."""
    days = [d for d, _ in spy]
    i = bisect_right(days, day) - 1
    if i < 0:
        return None, False
    window = [c for _, c in spy[i:i + n + 1]]
    peak, dd = window[0], 0.0
    for c in window:
        peak = max(peak, c)
        dd = min(dd, c / peak - 1)
    return -dd, len(window) > n


def drawdown_before(spy, day, n=DD_SESSIONS):
    """How far SPY already stood below its high of the previous n sessions at
    day's close (information beside the forward classification)."""
    days = [d for d, _ in spy]
    i = bisect_right(days, day) - 1
    if i < 0:
        return None
    w = [c for _, c in spy[max(0, i - n):i + 1]]
    return 1 - w[-1] / max(w)


def alarms(hist, spy, threshold):
    """Each episode where the composite first crossed above the threshold after
    at least REARM_SESSIONS sessions without an alarm, with SPY's drawdown."""
    out, last_alarm_i, prev = [], None, None
    for i, (d, sc, *_rest) in enumerate(hist):
        above = sc > threshold
        if above and (prev is None or prev <= threshold) and (last_alarm_i is None or i - last_alarm_i >= REARM_SESSIONS):
            dd, complete = max_drawdown_after(spy, d)
            kind = ("pending" if not complete else
                    "hit" if dd >= HIT else "partial" if dd >= PARTIAL else "false alarm")
            out.append({"date": d.isoformat(), "score": sc, "drawdown_12m": dd, "class": kind,
                        "already_down": drawdown_before(spy, d), "missing": list(_rest[1])})
        if above:
            last_alarm_i = i
        prev = sc
    return out


def calibration(conn, hist):
    spy = spy_closes(conn)
    return {"peaks": peaks(hist), "alarms": {str(t): alarms(hist, spy, t) for t in ALARMS},
            "first_day": hist[0][0].isoformat() if hist else None,
            "breadth200": breadth_summary(raw(conn), spy)}


# -------------------------------------------------------------- panel ---

GAPS = ("The high-yield spread (BAMLH0A0HYM2) exists here only from 2023-12, so the history runs without it; "
        "breadth (RSP/SPY) starts in 2016, and S&P 100 breadth (% above 200-day) in 2016-10, from today's members "
        "(survivor-biased). Days with 7 of 10 count.")


def panel(conn):
    """Read-only: the ten gauges today, the latest stored composite, the
    computed crash peaks and alarm tables (F26)."""
    have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    out = {"gauges": gauges(conn), "composite": None, "peaks": [], "alarms": {}, "footer": FOOTER, "gaps": GAPS,
           "labels": [[35, "normal"], [50, "elevated"], [65, "stress"], [100, "crisis range"]],
           "weights": {k: INDICATORS[k][5] for k in ORDER}}
    if "crash_composite" in have:
        r = conn.execute("SELECT date, score, label, n_series, missing FROM crash_composite"
                         " ORDER BY date DESC LIMIT 1").fetchone()
        if r:
            out["composite"] = {"date": r[0], "score": r[1], "label": r[2], "n_series": r[3],
                                "missing": json.loads(r[4])}
        out["since"] = conn.execute("SELECT MIN(date) FROM crash_composite").fetchone()[0]
    if "crash_calibration" in have:
        r = conn.execute("SELECT computed_on, json FROM crash_calibration WHERE id=1").fetchone()
        if r:
            cal = json.loads(r[1])
            out["peaks"] = [p for p in cal["peaks"] if p.get("peak") is not None]
            out["alarms"] = cal["alarms"]
            out["calibrated_on"] = r[0]
            out["breadth_record"] = cal.get("breadth200")
    if out["peaks"]:
        out["crash_range_low"] = min(p["peak"] for p in out["peaks"])
    return out


def run(conn):
    store_breadth(conn, compute_breadth(conn))      # P7.12: computed, then written; read back by raw()
    data = raw(conn)
    hist = history(conn, data)                     # compute first, then write
    cal = calibration(conn, hist)
    store(conn, hist)
    conn.execute("INSERT OR REPLACE INTO crash_calibration VALUES (1, ?, ?)",
                 (date.today().isoformat(), json.dumps(cal)))
    conn.commit()
    g = gauges(conn, data=data)
    zones = ", ".join(f"{x['key']} {x['zone'] or 'n/a'}" for x in g)
    last = hist[-1] if hist else None
    head = f"composite {last[1]:.0f}/100 ({last[2]}) on {last[0]}" if last else "composite: no day with 7 series"
    return f"crash risk: {head}; {zones}"


if __name__ == "__main__":
    import main
    print(run(sqlite3.connect(main.DB_PATH, timeout=main.DB_TIMEOUT_S)))
