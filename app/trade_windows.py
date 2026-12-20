"""
P9.5 trade windows on the Tracker: two rule-based screens (POSITION, SWING),
recomputed daily, with full per-ticker scoring stored per day. Display and
journal only: nothing here routes an order, and no strategy reads it.

Universe: the tracker's names (today's S&P 100 plus names added to the
watchlist) that have daily bars and SEC company facts, and a 50-session average
dollar volume of at least $20M. For POSITION, a company whose latest 10-K/10-Q
was filed more than 120 days ago is shown grey with that date, not ranked.

POSITION, all five required (rules from the owner, in the Lynch / Buffett
quality-value tradition):
  P1 growth   3 consecutive fiscal-year revenue increases, and 3-year revenue
              CAGR above the sector median; revenue down 2 years running excludes
  P2 margin   TTM net margin above the sector median and >= 3% (>= 10% for tech
              SIC 357x, 366x, 367x, 737x)
  P3 debt     total debt / TTM net income < 3 (net income <= 0 fails)
  P4 cash     TTM operating cash flow >= TTM net income
  P5 value    trailing P/E below its own 5-fiscal-year average and below the
              sector median
  Ranked by margin of pass (the smallest relative slack of the five), ties by
  FCF yield; top 10. Names meeting 4 are near-misses, shown grey with the
  failed rule named.

SWING, all five required (Minervini's Trend Template with O'Neil's volume
confirmation):
  S1 stack    close > 50-day > 150-day > 200-day average
  S2 slope    200-day average higher than 21 sessions ago
  S3 range    close >= 1.30 x 52-week low and >= 0.75 x 52-week high
  S4 RS       12-month return relative to SPY in the top 30% of the universe
  S5 volume   50-session up-day volume > down-day volume
  Ranked by relative strength; top 10. Method stop = max(last close - 7%, 50-day average).

Both: "earnings within 10 days" estimated from last year's 10-Q/10-K filing
dates (+-3 days); a window warning if more than 4 of the 10 share a 2-digit SIC
sector; every row carries its five values ("why listed") and its nearest-to-
failing rule ("what would remove it").

Trend arrows (amendment): for each failed rule of a near-miss, and for a listed
row's nearest-to-failing rule, the gap now against the gap at the comparison
point: price rules 5 sessions earlier; fundamental rules the state before the
latest quarterly filing; P/E both (price 5 sessions earlier, earnings before
the latest filing). Judged against the rule: the gap's slack rising is green,
falling red, a change within 1% of the gap grey. Sector medians and the RS cut
are held at today's values, so an arrow shows the company's own movement. A
projection ("about N sessions / quarters to pass") is shown only when the trend
is green and a straight line gives under 60 sessions or 2 quarters.

Scores are dated by the close they use (the last completed session), never by
the run date. Stored: tw_scores (one row per day, window, ticker, with the full
JSON) and tw_gaps (each rule's value, threshold and slack per day).

  python trade_windows.py            # score the latest close and store
"""

import json
import sqlite3
import statistics
from bisect import bisect_right
from datetime import date, datetime, timedelta, timezone

import fundamentals as F

DV_FLOOR = 20e6
DV_DAYS = 50
FUND_MAX_AGE_DAYS = 120
TECH_SIC = ("357", "366", "367", "737")
MARGIN_FLOOR, MARGIN_FLOOR_TECH = 0.03, 0.10
DEBT_NI_MAX = 3.0
TOP_N = 10
RS_TOP = 0.30
COMPARE_SESSIONS = 5
EARN_DAYS, EARN_SLACK = 10, 3
SECTOR_MAX = 4
FLAT = 0.01                     # a gap change within 1% of the gap is unchanged
MAX_SESSIONS, MAX_QUARTERS = 60, 2
BATCH_ROWS = 200

POSITION_RULES = ("P1", "P2", "P3", "P4", "P5")
SWING_RULES = ("S1", "S2", "S3", "S4", "S5")
RULE_TEXT = {
    "P1": "3 fiscal years of rising revenue and 3-year growth above the sector median",
    "P2": "net margin above the sector median and at least 3% (10% for tech)",
    "P3": "total debt below 3 years of net income",
    "P4": "operating cash flow at least net income",
    "P5": "P/E below its own 5-year average and below the sector median",
    "S1": "close above the 50-day, above the 150-day, above the 200-day average",
    "S2": "200-day average higher than 21 sessions ago",
    "S3": "at least 30% above the 52-week low and within 25% of the 52-week high",
    "S4": "12-month strength against SPY in the top 30%",
    "S5": "more volume on up days than down days over 50 sessions",
}
CADENCE = {"P1": "filing", "P2": "filing", "P3": "filing", "P4": "filing", "P5": "both",
           "S1": "price", "S2": "price", "S3": "price", "S4": "price", "S5": "price"}


def ensure_tables(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS tw_scores (
        as_of TEXT NOT NULL, window TEXT NOT NULL, ticker TEXT NOT NULL,
        rank INTEGER, near_miss INTEGER, eligible INTEGER, passed INTEGER, score_json TEXT,
        PRIMARY KEY (as_of, window, ticker))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS tw_gaps (
        as_of TEXT NOT NULL, window TEXT NOT NULL, ticker TEXT NOT NULL, rule TEXT NOT NULL,
        value REAL, threshold REAL, slack REAL, cmp_slack REAL, cmp_date TEXT, arrow TEXT,
        PRIMARY KEY (as_of, window, ticker, rule))""")
    conn.commit()


# ------------------------------------------------------------------ data ---

def bars(conn, symbol):
    """[(date, open, high, low, close, volume)] oldest first."""
    rows = conn.execute("SELECT ts, open, high, low, close, volume FROM candles WHERE pair=? AND session='us_equity'"
                        " AND close > 0 ORDER BY ts", (symbol,)).fetchall()
    return [(datetime.fromtimestamp(r[0], timezone.utc).date().isoformat(), *r[1:]) for r in rows]


def sma(c, i, n):
    return sum(c[i - n + 1:i + 1]) / n if i + 1 >= n else None


def price_state(b, i, spy=None):
    """Price measures as of bar i (all from bars up to i)."""
    if i < 252:
        return None
    c = [x[4] for x in b]
    hi = [x[2] for x in b[i - 251:i + 1]]
    lo = [x[3] for x in b[i - 251:i + 1]]
    up = sum(b[k][5] for k in range(i - 49, i + 1) if c[k] > c[k - 1])
    dn = sum(b[k][5] for k in range(i - 49, i + 1) if c[k] < c[k - 1])
    s = {"date": b[i][0], "close": c[i], "sma50": sma(c, i, 50), "sma150": sma(c, i, 150), "sma200": sma(c, i, 200),
         "sma200_21": sma(c, i - 21, 200), "high52": max(hi), "low52": min(lo), "ret12": c[i] / c[i - 252] - 1,
         "upvol": up, "downvol": dn,
         "dv50": sum(b[k][4] * b[k][5] for k in range(i - DV_DAYS + 1, i + 1)) / DV_DAYS}
    if spy:
        r = spy_return(spy, b[i][0])
        s["rs"] = (1 + s["ret12"]) / (1 + r) if r is not None else None
    return s


def spy_return(spy, day):
    """SPY's 12-month return to the latest SPY close on or before day."""
    days = [x[0] for x in spy]
    k = bisect_right(days, day) - 1
    if k < 252:
        return None
    return spy[k][4] / spy[k - 252][4] - 1


def series_asof(conn, cik, concept, day):
    """fundamentals.series, using only facts filed on or before day."""
    tax, tags, unit = F.CONCEPTS[concept]
    best = None
    for t in tags:
        rows = conn.execute("SELECT start, end, fy, fp, form, filed, val FROM fund_facts WHERE cik=? AND tag=?"
                            " AND unit=? AND filed<=? ORDER BY " + F.FILED_ORDER, (cik, f"{tax}:{t}", unit, day)).fetchall()
        if not rows:
            continue
        by = {}
        for r in rows:
            by[(r[0], r[1])] = r
        got = sorted(by.values(), key=lambda r: (r[1], r[0] or ""))
        if best is None or got[-1][1] > best[-1][1]:
            best = got
    return best or []


def filings(conn, cik):
    """Sorted distinct filing dates of the company's 10-K and 10-Q reports."""
    return sorted({r[0] for r in conn.execute("SELECT DISTINCT filed FROM fund_facts WHERE cik=? AND"
                                              " (form LIKE '10-K%' OR form LIKE '10-Q%')", (cik,))})


def close_on(b, day):
    days = [x[0] for x in b]
    k = bisect_right(days, day) - 1
    return b[k][4] if k >= 0 else None


def fund_state(conn, cik, day, price, b, symbol):
    """Fundamental measures from facts filed on or before day, with this price."""
    rows = {c: series_asof(conn, cik, c, day) for c in ("revenue", "net_income", "cfo", "capex", "lt_debt",
                                                        "st_debt", "diluted_shares", "eps_diluted")}
    rev_a = F.annual(rows["revenue"])
    ends = sorted(rev_a)
    revs = [rev_a[e] for e in ends[-4:]]
    ni, _ = F.ttm(rows["net_income"])
    rev_t, _ = F.ttm(rows["revenue"])
    cfo, _ = F.ttm(rows["cfo"])
    capex, _ = F.ttm(rows["capex"])
    lt, st = F.latest(rows["lt_debt"])[0], F.latest(rows["st_debt"])[0]
    debt = (lt or 0.0) + (st or 0.0) if (lt is not None or st is not None) else 0.0
    shares = F.latest(rows["diluted_shares"])[0]
    mcap = price * shares if price and shares and symbol not in F.PRICE_CLASS_MISMATCH else None
    eps_a = F.annual(rows["eps_diluted"])
    pes = []
    for e in sorted(eps_a)[-5:]:
        p = close_on(b, e)
        if p and eps_a[e] and eps_a[e] > 0:
            pes.append(p / eps_a[e])
    return {
        "revs": revs,
        "rev_up3": len(revs) == 4 and all(a < b2 for a, b2 in zip(revs, revs[1:])),
        "rev_down2": len(revs) >= 3 and revs[-3] > revs[-2] > revs[-1],
        "cagr3": (revs[-1] / revs[0]) ** (1 / 3) - 1 if len(revs) == 4 and revs[0] > 0 and revs[-1] > 0 else None,
        "net_margin": F.div(ni, rev_t), "ni": ni, "cfo": cfo, "debt": debt,
        "debt_ni": debt / ni if ni and ni > 0 else None,
        "pe": F.div(mcap, ni), "pe5": statistics.mean(pes) if len(pes) >= 3 else None,
        "fcf_yield": F.div(cfo - capex, mcap) if None not in (cfo, capex) else None,
    }


# ----------------------------------------------------------------- rules ---

def rel(value, threshold, higher=True):
    """Relative slack: >= 0 passes. higher=True means the value must exceed the threshold."""
    if value is None or threshold is None:
        return None
    scale = abs(threshold) if threshold else 1.0
    return ((value - threshold) if higher else (threshold - value)) / scale


def tech(sic):
    return bool(sic) and str(sic)[:3] in TECH_SIC


def position_rules(f, med, sic):
    """{rule: (value, threshold, slack, note)}; slack None means not computable (fails)."""
    out = {}
    if f["rev_down2"]:
        out["P1"] = (f["cagr3"], med.get("cagr3"), None, "revenue down 2 years running: excluded")
    elif not f["rev_up3"]:
        out["P1"] = (f["cagr3"], med.get("cagr3"), None, "revenue did not rise in each of the last 3 fiscal years")
    else:
        out["P1"] = (f["cagr3"], med.get("cagr3"), rel(f["cagr3"], med.get("cagr3")), "3-year revenue CAGR vs sector median")
    floor = MARGIN_FLOOR_TECH if tech(sic) else MARGIN_FLOOR
    m = f["net_margin"]
    s_med, s_floor = rel(m, med.get("net_margin")), rel(m, floor)
    bind = med.get("net_margin") if (s_med is not None and (s_floor is None or s_med <= s_floor)) else floor
    out["P2"] = (m, bind, None if None in (s_med, s_floor) else min(s_med, s_floor),
                 f"net margin vs {'sector median' if bind != floor else ('10%' if floor == 0.10 else '3%') + ' floor'}")
    out["P3"] = (f["debt_ni"], DEBT_NI_MAX, rel(f["debt_ni"], DEBT_NI_MAX, higher=False) if f["debt_ni"] is not None else None,
                 "total debt / TTM net income" if f["ni"] and f["ni"] > 0 else "net income not positive")
    out["P4"] = (f["cfo"], f["ni"], (f["cfo"] - f["ni"]) / abs(f["ni"]) if None not in (f["cfo"], f["ni"]) and f["ni"] else None,
                 "TTM operating cash flow vs TTM net income")
    s_own, s_sec = rel(f["pe"], f["pe5"], higher=False), rel(f["pe"], med.get("pe"), higher=False)
    bind = f["pe5"] if (s_own is not None and (s_sec is None or s_own <= s_sec)) else med.get("pe")
    out["P5"] = (f["pe"], bind, None if None in (s_own, s_sec) else min(s_own, s_sec),
                 f"P/E vs {'own 5-year average' if bind == f['pe5'] else 'sector median'}")
    return out


def swing_rules(p, rs_cut, rs_pct):
    a = rel(p["close"], p["sma50"]), rel(p["sma50"], p["sma150"]), rel(p["sma150"], p["sma200"])
    k = min(range(3), key=lambda j: a[j])
    names = (("close", "50-day"), ("50-day", "150-day"), ("150-day", "200-day"))
    vals = ((p["close"], p["sma50"]), (p["sma50"], p["sma150"]), (p["sma150"], p["sma200"]))
    lo, hi = rel(p["close"], 1.30 * p["low52"]), rel(p["close"], 0.75 * p["high52"])
    return {
        "S1": (vals[k][0], vals[k][1], a[k], f"{names[k][0]} above the {names[k][1]} average"),
        "S2": (p["sma200"], p["sma200_21"], rel(p["sma200"], p["sma200_21"]), "200-day average vs 21 sessions ago"),
        "S3": ((p["close"], 1.30 * p["low52"], lo, "close vs 1.30 x 52-week low") if lo <= hi
               else (p["close"], 0.75 * p["high52"], hi, "close vs 0.75 x 52-week high")),
        "S4": (p.get("rs"), rs_cut, rel(p.get("rs"), rs_cut) if rs_cut else None,
               f"12-month strength vs SPY (percentile {rs_pct:.0f})" if rs_pct is not None else "12-month strength vs SPY"),
        "S5": (p["upvol"], p["downvol"], (p["upvol"] - p["downvol"]) / (p["upvol"] + p["downvol"])
               if p["upvol"] + p["downvol"] else None, "50-session up-day vs down-day volume"),
    }


def arrow(slack, cmp_slack):
    """'up' toward passing, 'down' away, 'flat' within FLAT of the gap, None if not comparable."""
    if slack is None or cmp_slack is None:
        return None
    d = slack - cmp_slack
    if abs(d) <= FLAT * max(abs(slack), 1e-9):
        return "flat"
    return "up" if d > 0 else "down"


def projection(slack, cmp_slack, cadence):
    """Periods to reach slack 0 at the current rate, if green, finite and short."""
    if slack is None or cmp_slack is None or slack >= 0:
        return None
    rate = slack - cmp_slack
    if rate <= 0:
        return None
    if cadence == "price":
        n = -slack / rate * COMPARE_SESSIONS
        return {"sessions": round(n)} if n < MAX_SESSIONS else None
    n = -slack / rate
    return {"quarters": round(n, 1)} if n < MAX_QUARTERS else None


def earnings_soon(fdates, today):
    lo = (today - timedelta(days=EARN_SLACK)).isoformat()
    hi = (today + timedelta(days=EARN_DAYS + EARN_SLACK)).isoformat()
    for d in fdates:
        nxt = (date.fromisoformat(d) + timedelta(days=365)).isoformat()
        if lo <= nxt <= hi:
            return {"flag": True, "basis": d}
    return {"flag": False, "basis": None}


def medians(states):
    out = {}
    for k in ("cagr3", "net_margin", "pe"):
        v = [s[k] for s in states if s.get(k) is not None]
        out[k] = statistics.median(v) if len(v) >= 3 else None
    return out


# ------------------------------------------------------------------- run ---

def universe(conn):
    import tracker
    have = {r[0]: (r[1], r[2]) for r in conn.execute("SELECT symbol, cik, sic FROM fund_companies")}
    return [(s, *have[s]) for s in tracker.tracked(conn) if s in have]


def score(conn, today=None, as_of=None):
    """Score every name as of a close (default: the latest); returns the rows.
    as_of cuts bars to that date and facts to those filed by then, so a missed
    close can be scored later exactly as it would have been on the day. (The
    universe is today's tracked list; a name added since is scored too.)"""
    today = date.fromisoformat(as_of) if as_of else (today or datetime.now(timezone.utc).date())
    cut = as_of or "9999"
    spy = [x for x in bars(conn, "SPY") if x[0] <= cut]
    names = []
    for sym, cik, sic in universe(conn):
        b = [x for x in bars(conn, sym) if x[0] <= cut]
        if len(b) < 260:
            continue
        i = len(b) - 1
        p, p0 = price_state(b, i, spy), price_state(b, i - COMPARE_SESSIONS, spy)
        fd = [d for d in filings(conn, cik) if d <= cut]
        last_filed = fd[-1] if fd else None
        f = fund_state(conn, cik, b[i][0], p["close"], b, sym) if p else None
        prior_day = (date.fromisoformat(last_filed) - timedelta(days=1)).isoformat() if last_filed else None
        f0 = fund_state(conn, cik, prior_day, p["close"], b, sym) if (p and prior_day) else None
        f0p = fund_state(conn, cik, prior_day, p0["close"], b, sym) if (p0 and prior_day) else None
        names.append({"ticker": sym, "cik": cik, "sic": sic, "sector": (sic or "")[:2] or None, "p": p, "p0": p0,
                      "f": f, "f0": f0, "f0p": f0p, "last_filed": last_filed, "prior_filed": fd[-2] if len(fd) > 1 else None,
                      "earnings": earnings_soon(fd, today)})
    as_of = max((n["p"]["date"] for n in names if n["p"]), default=None)
    liquid = [n for n in names if n["p"] and n["p"]["dv50"] >= DV_FLOOR]
    fresh = [n for n in liquid if n["last_filed"] and (date.fromisoformat(as_of) - date.fromisoformat(n["last_filed"])).days
             <= FUND_MAX_AGE_DAYS]
    rows = []
    rows += position(liquid, fresh, as_of)
    rows += swing(liquid, as_of)
    for n in names:
        if not n["p"] or n["p"]["dv50"] < DV_FLOOR:
            reason = "fewer than 260 sessions of bars" if not n["p"] else f"50-day dollar volume ${n['p']['dv50'] / 1e6:.1f}M < $20M"
            for w in ("position", "swing"):
                rows.append({"window": w, "ticker": n["ticker"], "eligible": False, "excluded": reason, "passed": 0})
    return as_of, rows


def _sector_meds(group):
    by = {}
    for n in group:
        by.setdefault(n["sector"], []).append(n["f"])
    allm = medians([n["f"] for n in group])
    out = {}
    for sec, fs in by.items():
        m = medians(fs)
        out[sec] = {k: (m[k] if m[k] is not None else allm[k]) for k in m}
    return out


def _rule_rows(rules, cmp_rules, cmp_dates):
    out = {}
    for r, (v, th, sl, note) in rules.items():
        c = cmp_rules.get(r, (None, None, None, None))[2] if cmp_rules else None
        out[r] = {"value": v, "threshold": th, "slack": sl, "pass": sl is not None and sl >= 0, "note": note,
                  "text": RULE_TEXT[r], "cmp_slack": c, "cmp_date": cmp_dates.get(CADENCE[r]),
                  "arrow": arrow(sl, c), "projection": projection(sl, c, "price" if CADENCE[r] != "filing" else "filing")}
    return out


def position(liquid, fresh, as_of):
    meds = _sector_meds(fresh)
    rows = []
    for n in liquid:
        if n not in fresh:
            rows.append({"window": "position", "ticker": n["ticker"], "eligible": False, "passed": 0,
                         "excluded": f"fundamentals older than {FUND_MAX_AGE_DAYS} days (latest filing with usable SEC facts:"
                                     f" {n['last_filed']})",
                         "last_filed": n["last_filed"]})
            continue
        med = meds.get(n["sector"], {})
        rules = position_rules(n["f"], med, n["sic"])
        cmp = position_rules(n["f0"], med, n["sic"]) if n["f0"] else None
        if cmp and n["f0p"]:
            cmp["P5"] = position_rules(n["f0p"], med, n["sic"])["P5"]     # earnings before the filing, price 5 sessions ago
        rr = _rule_rows(rules, cmp, {"filing": n["prior_filed"], "both": f"{n['p0']['date'] if n['p0'] else '-'} (price),"
                                     f" before {n['last_filed']} (earnings)", "price": n["p0"]["date"] if n["p0"] else None})
        passed = sum(1 for x in rr.values() if x["pass"])
        margin = min((x["slack"] for x in rr.values() if x["slack"] is not None), default=None) if passed == 5 else None
        rows.append({"window": "position", "ticker": n["ticker"], "eligible": True, "passed": passed, "rules": rr,
                     "margin": margin, "fcf_yield": n["f"]["fcf_yield"], "sector": n["sector"], "revs": n["f"]["revs"],
                     "close": n["p"]["close"],
                     "earnings": n["earnings"], "last_filed": n["last_filed"],
                     "excluded": "revenue down 2 years running" if n["f"]["rev_down2"] else None})
    listed = sorted([r for r in rows if r.get("passed") == 5 and not r.get("excluded")],
                    key=lambda r: (-r["margin"], -(r["fcf_yield"] or -9)))[:TOP_N]
    _finish(rows, listed, "position")
    return rows


def swing(liquid, as_of):
    rs = sorted(n["p"]["rs"] for n in liquid if n["p"].get("rs") is not None)
    cut = rs[int(len(rs) * (1 - RS_TOP))] if rs else None
    rows = []
    for n in liquid:
        p, p0 = n["p"], n["p0"]
        pct = 100.0 * sum(1 for x in rs if x < p["rs"]) / len(rs) if p.get("rs") is not None and rs else None
        rules = swing_rules(p, cut, pct)
        cmp = swing_rules(p0, cut, None) if p0 else None
        rr = _rule_rows(rules, cmp, {"price": p0["date"] if p0 else None})
        passed = sum(1 for x in rr.values() if x["pass"])
        rows.append({"window": "swing", "ticker": n["ticker"], "eligible": True, "passed": passed, "rules": rr,
                     "rs": p.get("rs"), "sector": n["sector"], "earnings": n["earnings"],
                     "method_stop": max(p["close"] * 0.93, p["sma50"]), "close": p["close"]})
    listed = sorted([r for r in rows if r["passed"] == 5], key=lambda r: -(r["rs"] or 0))[:TOP_N]
    _finish(rows, listed, "swing")
    return rows


def _finish(rows, listed, window):
    for k, r in enumerate(listed, 1):
        r["rank"] = k
    for r in rows:
        r.setdefault("rank", None)
        rules = r.get("rules") or {}
        r["near_miss"] = bool(window == "position" and r.get("eligible") and r.get("passed") == 4
                              and not r.get("excluded"))
        computable = {k: v for k, v in rules.items() if v["slack"] is not None}
        nearest = min(computable, key=lambda k: computable[k]["slack"]) if computable else None
        r["removal"] = nearest if r["rank"] else None
        r["failed"] = [k for k, v in rules.items() if not v["pass"]]
        r["shown_rules"] = ([nearest] if r["rank"] and nearest else []) + (r["failed"] if r["near_miss"] else [])


def store(conn, as_of, rows):
    """Replace this close's scores and gaps (compute first, then write in batches)."""
    ensure_tables(conn)
    srows = [(as_of, r["window"], r["ticker"], r.get("rank"), int(bool(r.get("near_miss"))),
              int(bool(r.get("eligible"))), r.get("passed", 0), json.dumps(r, default=str)) for r in rows]
    grows = [(as_of, r["window"], r["ticker"], k, v["value"], v["threshold"], v["slack"], v["cmp_slack"],
              v["cmp_date"], v["arrow"]) for r in rows for k, v in (r.get("rules") or {}).items()]
    conn.execute("DELETE FROM tw_scores WHERE as_of=?", (as_of,))
    conn.execute("DELETE FROM tw_gaps WHERE as_of=?", (as_of,))
    for i in range(0, len(srows), BATCH_ROWS):
        conn.executemany("INSERT INTO tw_scores VALUES (?, ?, ?, ?, ?, ?, ?, ?)", srows[i:i + BATCH_ROWS])
        conn.commit()
    for i in range(0, len(grows), BATCH_ROWS):
        conn.executemany("INSERT INTO tw_gaps VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", grows[i:i + BATCH_ROWS])
        conn.commit()


def sector_warning(rows, window):
    listed = [r for r in rows if r["window"] == window and r.get("rank")]
    counts = {}
    for r in listed:
        counts[r.get("sector")] = counts.get(r.get("sector"), 0) + 1
    over = {k: v for k, v in counts.items() if v > SECTOR_MAX}
    return over or None


# ------------------------------------------------------- paper baskets ---
#
# One equal-weight paper basket per window, from its top 10: POSITION
# rebalanced on the first trading day of each month, SWING on the first trading
# day of each week (normally Monday). The list used is the one scored at the
# latest close before the rebalance day; fills at that day's open, 5 bps
# slippage on every dollar traded, no commission. No names listed: cash, which
# earns nothing here. Replayed whole from inception each run, so the stored
# record always matches the stored lists and bars.

SLIPPAGE = 0.0005
BASKET_LABEL = "paper basket, forward record from {inception}; not a validated strategy"


def ensure_basket_tables(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS tw_basket_nav (
        window TEXT NOT NULL, date TEXT NOT NULL, nav REAL, spy_nav REAL, holdings TEXT,
        PRIMARY KEY (window, date))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS tw_basket_rebal (
        window TEXT NOT NULL, date TEXT NOT NULL, list_as_of TEXT, tickers TEXT, turnover REAL,
        PRIMARY KEY (window, date))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS tw_basket_periods (
        window TEXT NOT NULL, ticker TEXT NOT NULL, start TEXT NOT NULL, end TEXT, ret REAL,
        PRIMARY KEY (window, ticker, start))""")
    conn.commit()


def rebalance_days(cal, window):
    """Trading days in cal (sorted ISO dates) on which the basket rebalances."""
    out, seen = [], set()
    for d in cal:
        key = d[:7] if window == "position" else date.fromisoformat(d).isocalendar()[:2]
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def lists_by_close(conn, window):
    """{as_of: [tickers in rank order]} from tw_scores."""
    out = {}
    for a, t, r in conn.execute("SELECT as_of, ticker, rank FROM tw_scores WHERE window=? AND rank IS NOT NULL"
                                " ORDER BY as_of, rank", (window,)):
        out.setdefault(a, []).append(t)
    for a, in conn.execute("SELECT DISTINCT as_of FROM tw_scores WHERE window=?", (window,)):
        out.setdefault(a, [])
    return out


def simulate_basket(cal, lists, prices, spy, window):
    """cal: trading days; lists: {as_of close: tickers}; prices: {ticker: {date:
    (open, close)}}; spy: {date: close}. From the inception close (the first
    stored list) on. Returns (navs [(date, nav, spy_nav, holdings)], rebalances
    [(date, list close, tickers, one-way turnover)], periods [(ticker, start,
    end or None, return)])."""
    closes = sorted(lists)
    if not closes:
        return [], [], []
    inception = closes[0]
    days = [d for d in cal if d >= inception]
    rb = {d for d in rebalance_days(days, window) if d > inception}
    last = {}                                   # last known close per ticker

    def price(t, d, which):                     # which: 0 open, 1 close; falls back to the last close
        v = prices.get(t, {}).get(d)
        if v:
            last[t] = v[1]
            return v[which]
        return last.get(t)

    cash, qty, entry = 1.0, {}, {}              # entry: ticker -> (start date, entry price)
    navs, rebals, periods = [], [], []
    spy0 = spy.get(inception)
    spy_last = spy0
    for d in days:
        if d in rb:
            src = max((a for a in closes if a < d), default=None)
            target = [t for t in (lists.get(src) or []) if price(t, d, 0)]
            value = cash + sum(q * price(t, d, 0) for t, q in qty.items())
            old_w = {t: q * price(t, d, 0) / value for t, q in qty.items()} if value else {}
            new_w = {t: 1.0 / len(target) for t in target}
            traded = sum(abs(new_w.get(t, 0.0) - old_w.get(t, 0.0)) for t in set(new_w) | set(old_w))
            value *= 1 - SLIPPAGE * traded
            for t in set(old_w) - set(new_w):
                start, px0 = entry.pop(t)
                periods.append((t, start, d, price(t, d, 0) / px0 - 1))
            for t in set(new_w) - set(old_w):
                entry[t] = (d, price(t, d, 0))
            qty = {t: w * value / price(t, d, 0) for t, w in new_w.items()}
            cash = value - sum(q * price(t, d, 0) for t, q in qty.items())
            rebals.append((d, src, sorted(new_w), traded / 2))
        nav = cash + sum(q * price(t, d, 1) for t, q in qty.items())
        if spy.get(d):
            spy_last = spy[d]
        spy_nav = spy_last / spy0 if spy0 and spy_last else None
        navs.append((d, nav, spy_nav, sorted(qty)))
    for t, (start, px0) in entry.items():
        periods.append((t, start, None, last[t] / px0 - 1 if last.get(t) else None))
    return navs, rebals, periods


def basket_stats(navs, periods, rebals):
    if not navs:
        return None
    nav = [n for _, n, _, _ in navs]
    peak, dd = nav[0], 0.0
    for x in nav:
        peak = max(peak, x)
        dd = min(dd, x / peak - 1)
    spy = [s for _, _, s, _ in navs if s is not None]
    done = [r for *_, r in periods if r is not None]
    return {"inception": navs[0][0], "last": navs[-1][0], "return": nav[-1] - 1, "max_dd": dd,
            "spy_return": (spy[-1] - 1) if spy else None,
            "hit_rate": sum(1 for r in done if r > 0) / len(done) if done else None, "positions": len(done),
            "turnover": sum(r[3] for r in rebals) / len(rebals) if rebals else None, "rebalances": len(rebals)}


def run_baskets(conn, log=print):
    ensure_basket_tables(conn)
    spy_b = bars(conn, "SPY")
    spy = {x[0]: x[4] for x in spy_b}
    out = {}
    for window in ("position", "swing"):
        lists = lists_by_close(conn, window)
        if not lists:
            continue
        tickers = sorted({t for v in lists.values() for t in v})
        prices = {t: {x[0]: (x[1], x[4]) for x in bars(conn, t)} for t in tickers}
        # the stocks' own sessions only: SPY's bars can run a day ahead of the
        # stocks', and a rebalance must not happen on a day with no stock prices
        cal = sorted({d for p in prices.values() for d in p})
        navs, rebals, periods = simulate_basket(cal, lists, prices, spy, window)     # compute first
        conn.execute("DELETE FROM tw_basket_nav WHERE window=?", (window,))
        conn.execute("DELETE FROM tw_basket_rebal WHERE window=?", (window,))
        conn.execute("DELETE FROM tw_basket_periods WHERE window=?", (window,))
        conn.executemany("INSERT INTO tw_basket_nav VALUES (?, ?, ?, ?, ?)",
                         [(window, d, n, s, json.dumps(h)) for d, n, s, h in navs])
        conn.executemany("INSERT INTO tw_basket_rebal VALUES (?, ?, ?, ?, ?)",
                         [(window, d, src, json.dumps(t), tv) for d, src, t, tv in rebals])
        conn.executemany("INSERT INTO tw_basket_periods VALUES (?, ?, ?, ?, ?)",
                         [(window, t, a, b, r) for t, a, b, r in periods])
        conn.commit()
        out[window] = basket_stats(navs, periods, rebals)
        st = out[window]
        log(f"basket {window}: inception {st['inception']}, {st['rebalances']} rebalances, NAV {1 + st['return']:.4f}"
            + (f", SPY {1 + st['spy_return']:.4f}" if st["spy_return"] is not None else ""))
    return out


def missing_closes(conn):
    """SPY sessions after the last stored close and up to the newest bar."""
    ensure_tables(conn)
    last = conn.execute("SELECT MAX(as_of) FROM tw_scores").fetchone()[0]
    if not last:
        return []
    return [x[0] for x in bars(conn, "SPY") if x[0] > last]


def backfill(conn, log=print):
    """Score each close the job missed (e.g. before a collector rebuild), oldest first."""
    done = []
    for d in missing_closes(conn):
        as_of, rows = score(conn, as_of=d)
        if as_of == d:
            store(conn, as_of, rows)
            done.append(d)
            log(f"backfilled close {d}: position {[r['ticker'] for r in rows if r['window'] == 'position' and r.get('rank')]},"
                f" swing {[r['ticker'] for r in rows if r['window'] == 'swing' and r.get('rank')]}")
    return done


def run(conn, today=None, log=print):
    backfill(conn, log)                         # any close missed since the last run, scored as of that day
    as_of, rows = score(conn, today)
    if not as_of:
        log("trade windows: no scorable names")
        return None, []
    store(conn, as_of, rows)
    for w in ("position", "swing"):
        listed = sorted((r for r in rows if r["window"] == w and r.get("rank")), key=lambda r: r["rank"])
        near = [r["ticker"] for r in rows if r["window"] == w and r.get("near_miss")]
        log(f"trade window {w} as of {as_of}: {[r['ticker'] for r in listed]}"
            + (f"; near-misses {near}" if w == "position" else "")
            + (f"; SECTOR WARNING {sector_warning(rows, w)}" if sector_warning(rows, w) else ""))
    run_baskets(conn, log)
    import journal
    journal.update(conn, log)
    import screens_report
    screens_report.monthly(conn, log=log)
    return as_of, rows


if __name__ == "__main__":
    import main
    run(sqlite3.connect(main.DB_PATH, timeout=main.DB_TIMEOUT_S))      # backfills missed closes first
