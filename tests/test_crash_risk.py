"""
Tests for the P7.11 crash-risk panel (app/crash_risk.py): every zone edge as
specified, the 0-100 points mapping, publication lags and staleness, YoY,
breadth, the un-inverted badge and NEWORDER's percentile zones.
Run from the repo root:   python -m unittest discover -s tests -v
"""

import json
import os
import sqlite3
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import crash_risk as C  # noqa: E402


def z(key, v, hist=None):
    return C.zone(key, v, C.spec(key, hist))


class TestZones(unittest.TestCase):
    def test_edges_as_specified(self):
        cases = {
            "t10y2y": [(0.51, "green"), (0.50, "yellow"), (0.0, "yellow"), (-0.01, "red")],
            "cape": [(21.9, "green"), (22.0, "yellow"), (32.0, "yellow"), (32.1, "red")],
            "breadth": [(-0.9, "green"), (-1.0, "yellow"), (-4.0, "yellow"), (-4.1, "red")],
            "hy_oas": [(3.4, "green"), (3.5, "yellow"), (5.0, "yellow"), (5.1, "red")],
            "funding": [(0.14, "green"), (0.15, "yellow"), (0.35, "yellow"), (0.36, "red")],
            "stlfsi4": [(-0.1, "green"), (0.0, "yellow"), (1.0, "yellow"), (1.1, "red")],
            "vix": [(17.9, "green"), (18.0, "yellow"), (28.0, "yellow"), (28.1, "red")],
            "sahm": [(0.29, "green"), (0.30, "yellow"), (0.49, "yellow"), (0.50, "red")],
        }
        for key, pairs in cases.items():
            for v, want in pairs:
                self.assertEqual(z(key, v), want, f"{key} {v}")

    def test_neworder_percentile_zones(self):
        hist = [(date(2000, 1, 1) + timedelta(days=31 * i), float(i)) for i in range(100)]   # values 0..99
        (g, r), (a0, a1) = C.neworder_zones(hist)
        self.assertEqual((g, r), (40.0, 20.0))
        self.assertEqual((z("neworder", 41.0, hist), z("neworder", 30.0, hist), z("neworder", 19.0, hist)),
                         ("green", "yellow", "red"))
        self.assertEqual((a0, a1), (90.0, 5.0))

    def test_weights(self):
        self.assertEqual({k for k, v in C.INDICATORS.items() if v[5] == 2}, {"hy_oas", "stlfsi4", "t10y2y", "sahm"})
        self.assertEqual(C.ORDER, ["t10y2y", "cape", "breadth", "neworder", "hy_oas", "funding", "stlfsi4", "vix", "sahm", "breadth200"])


class TestPoints(unittest.TestCase):
    def test_bands_and_clamps(self):
        sp = C.spec("vix")
        self.assertAlmostEqual(C.points("vix", 10.0, sp), 0.0)
        self.assertAlmostEqual(C.points("vix", 18.0, sp), 100 / 3)
        self.assertAlmostEqual(C.points("vix", 23.0, sp), 50.0)
        self.assertAlmostEqual(C.points("vix", 28.0, sp), 200 / 3)
        self.assertAlmostEqual(C.points("vix", 60.0, sp), 100.0)
        self.assertEqual((C.points("vix", 5.0, sp), C.points("vix", 90.0, sp)), (0.0, 100.0))   # clamped

    def test_low_is_bad_is_mirrored(self):
        sp = C.spec("t10y2y")
        self.assertAlmostEqual(C.points("t10y2y", 2.5, sp), 0.0)
        self.assertAlmostEqual(C.points("t10y2y", 0.25, sp), 50.0)
        self.assertAlmostEqual(C.points("t10y2y", -1.0, sp), 100.0)
        self.assertGreater(C.points("t10y2y", -0.5, sp), C.points("t10y2y", 0.1, sp))


class TestAsOf(unittest.TestCase):
    def test_publication_lag_and_staleness(self):
        hist = [(date(2026, 9, 1), 0.2), (date(2026, 10, 1), 0.4)]          # Sahm, monthly, lag 38 days
        self.assertEqual(C.as_of(hist, "sahm", date(2026, 11, 7))[0], 0.2)    # October not published yet
        self.assertEqual(C.as_of(hist, "sahm", date(2026, 11, 8))[0], 0.4)
        self.assertIsNone(C.as_of(hist, "sahm", date(2027, 3, 1))[0])         # older than its max age
        self.assertIsNone(C.as_of(hist, "sahm", date(2026, 9, 1))[0])         # nothing published yet

    def test_yoy_and_uninverted(self):
        m = [(date(2025, k, 1), 100.0) for k in range(1, 13)] + [(date(2026, 1, 1), 110.0)]
        (d, v), = C.yoy(m)
        self.assertEqual(d, date(2026, 1, 1))
        self.assertAlmostEqual(v, 10.0)
        d0 = date(2026, 6, 1)
        crossed = [(d0 + timedelta(days=i), -0.2 if i < 50 else 0.1) for i in range(100)]
        self.assertTrue(C.uninverted(crossed, d0 + timedelta(days=99)))
        self.assertFalse(C.uninverted(crossed, d0 + timedelta(days=200)))   # crossed more than 90 days ago
        always = [(d0 + timedelta(days=i), 0.3) for i in range(100)]
        self.assertFalse(C.uninverted(always, d0 + timedelta(days=99)))


class TestBreadth(unittest.TestCase):
    def test_ratio_change(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE candles (pair TEXT, ts INTEGER, close REAL)")
        for i in range(130):
            ts = 1_700_000_000 + i * 86400
            conn.execute("INSERT INTO candles VALUES ('SPY', ?, 100)", (ts,))
            conn.execute("INSERT INTO candles VALUES ('RSP', ?, ?)", (ts, 50.0 if i < 126 else 47.0))
        b = C.breadth(conn)
        self.assertAlmostEqual(b[-1][1], -6.0)                                # (47/100)/(50/100) - 1


class TestComposite(unittest.TestCase):
    def test_labels(self):
        self.assertEqual([C.label(x) for x in (34.9, 35.0, 49.9, 50.0, 65.0, 65.1)],
                         ["normal", "elevated", "elevated", "stress", "stress", "crisis range"])

    def test_weighted_mean_needs_seven(self):
        later = date(2026, 6, 1)                                       # the day scored

        def obs(k, v):                                                 # published exactly on that day
            return [(later - timedelta(days=C.INDICATORS[k][6]), v)]
        vals = {"t10y2y": 0.25, "cape": 27.0, "breadth": -2.5, "hy_oas": 4.25, "funding": 0.25,
                "stlfsi4": 0.5, "vix": 23.0, "sahm": 0.40, "breadth200": 50.0}   # each at its yellow mid-point = 50 points
        data = {k: obs(k, v) for k, v in vals.items()}
        data["neworder"] = []
        specs = {k: C.spec(k, data[k] if k == "neworder" else None) for k in C.ORDER}

        def comp():
            pubs = {k: [C.usable(k, d) for d, _ in data[k]] for k in C.ORDER}
            return C.composite_on(data, later, specs, pubs)
        sc, pts, missing = comp()
        self.assertEqual(missing, ["neworder"])
        self.assertAlmostEqual(sc, 50.0)
        data["vix"] = obs("vix", 60.0)                                 # a 1x indicator to 100
        sc_vix = comp()[0]
        data["vix"] = obs("vix", 23.0)
        data["stlfsi4"] = obs("stlfsi4", 5.0)                          # a 2x indicator to 100
        sc_st = comp()[0]
        self.assertAlmostEqual(sc_vix, 50 + 50 / 13)                   # weights 4x2 + 6x1 = 14; 13 without neworder
        self.assertAlmostEqual(sc_st, 50 + 100 / 13)
        data["cape"], data["breadth"], data["breadth200"] = [], [], []    # 6 of 10: no composite
        self.assertIsNone(comp()[0])
        data["cape"] = obs("cape", 27.0)
        data["vix"] = [(later - timedelta(days=11), 23.0)]             # too old: missing
        self.assertIsNone(comp()[0])


class TestCalibration(unittest.TestCase):
    def test_alarms_rearm_and_classes(self):
        d0 = date(2001, 1, 1)
        days = [d0 + timedelta(days=i) for i in range(800)]
        scores = [40.0] * 800
        for i in range(100, 110):
            scores[i] = 70.0                                           # first episode
        scores[120] = 70.0                                             # too soon: same episode
        for i in range(300, 305):
            scores[i] = 70.0                                           # a new episode
        hist = [(d, s, C.label(s), [], {}) for d, s in zip(days, scores)]
        spy = [(d, 100.0 if i < 150 else 70.0) for i, d in enumerate(days)]   # a 30% fall after the first
        al = C.alarms(hist, spy, 65)
        self.assertEqual([a["date"] for a in al], [days[100].isoformat(), days[300].isoformat()])
        self.assertEqual(al[0]["class"], "hit")
        self.assertAlmostEqual(al[0]["drawdown_12m"], 0.30)
        self.assertEqual(al[1]["class"], "false alarm")                # flat afterwards
        self.assertAlmostEqual(al[0]["already_down"], 0.0)
        self.assertAlmostEqual(al[1]["already_down"], 0.30)            # alarm came after the fall
        late = C.alarms(hist[:700] + [(days[700], 70.0, "crisis range", [], {})] + hist[701:], spy, 65)
        self.assertEqual(late[-1]["class"], "pending")                 # under 12 months of data after

    def test_peaks_per_window(self):
        hist = [(date(2008, 11, 1), 60.0, "stress", ["hy_oas"], {}), (date(2008, 12, 4), 72.0, "crisis range", [], {}),
                (date(2010, 1, 1), 90.0, "crisis range", [], {})]
        p = {x["window"]: x for x in C.peaks(hist)}
        self.assertEqual((p["2008 crisis"]["date"], p["2008 crisis"]["peak"]), ("2008-12-04", 72.0))
        self.assertIsNone(p["2022 bear market"]["peak"])


class TestFundingFallback(unittest.TestCase):
    """DCPF3M - DTB3 if <= 3 trading days old; else SOFR - EFFR if <= 10 (from
    2018-04); else DCPF3M - DTB3 if <= 10; stale only when both are older than 10."""
    CAL = [date(2026, 11, 2) + timedelta(days=i) for i in range(40) if (date(2026, 11, 2) + timedelta(days=i)).weekday() < 5]

    def pick(self, day, sofr_on, cp_on):
        sofr = [(sofr_on, 0.10)] if sofr_on else []
        cp = [(cp_on, 0.30)] if cp_on else []
        return C.funding_pick(day, sofr, cp, self.CAL)

    def td(self, n):
        return self.CAL[n]

    def test_trading_age(self):
        self.assertEqual(C.trading_age(self.CAL, self.td(0), self.td(3)), 3)
        fri = date(2026, 12, 11)
        self.assertEqual(C.trading_age(self.CAL, fri, date(2026, 12, 14)), 1)        # weekend is not counted
        beyond = self.CAL[-1] + timedelta(days=7)
        self.assertEqual(C.trading_age(self.CAL, self.CAL[-1], beyond), 5)          # weekdays past the calendar

    def test_fresh_cp_wins(self):
        f = self.pick(self.td(20), self.td(20), self.td(17))                       # CP 3 old, SOFR fresher
        self.assertEqual((f["source"], f["value"]), ("DCPF3M - DTB3", 0.30))

    def test_older_cp_falls_back_to_sofr(self):
        f = self.pick(self.td(20), self.td(15), self.td(16))                       # CP 4 old, SOFR 5 old
        self.assertEqual((f["source"], f["value"]), ("SOFR - EFFR", 0.10))

    def test_cp_used_when_sofr_is_staler_than_ten(self):
        f = self.pick(self.td(20), self.td(5), self.td(12))                        # CP 8 old, SOFR 15 old
        self.assertEqual(f["source"], "DCPF3M - DTB3")

    def test_cp_alone_and_sofr_alone(self):
        self.assertEqual(self.pick(self.td(20), None, self.td(15))["source"], "DCPF3M - DTB3")   # 5 old, nothing else
        self.assertEqual(self.pick(self.td(20), self.td(18), None)["source"], "SOFR - EFFR")

    def test_stale_only_when_both_older_than_ten(self):
        self.assertIsNotNone(self.pick(self.td(20), None, self.td(10))["value"])   # exactly 10: still used
        f = self.pick(self.td(25), self.td(14), self.td(13))                       # 11 and 12 old
        self.assertIsNone(f["value"])
        self.assertEqual((f["sofr"]["age_td"], f["cp"]["age_td"]), (11, 12))       # both shown on the card

    def test_before_2018_04_no_sofr_fallback(self):
        cal = [date(2018, 3, 1) + timedelta(days=i) for i in range(60)]
        cp_old = [(date(2018, 3, 22), 0.40)]                                         # 7 days old: not fresh, usable
        self.assertEqual(C.funding_pick(date(2018, 3, 29), [(date(2018, 3, 28), 0.05)], cp_old, cal)["source"],
                         "DCPF3M - DTB3")                                            # SOFR ignored before 2018-04
        self.assertEqual(C.funding_pick(date(2018, 4, 25), [(date(2018, 4, 24), 0.05)], cp_old, cal)["source"],
                         "SOFR - EFFR")                                              # after: CP stale, SOFR fills in

    def test_stale_funding_leaves_the_score(self):
        day = date(2026, 6, 1)
        vals = {"t10y2y": 0.25, "cape": 27.0, "breadth": -2.5, "hy_oas": 4.25, "stlfsi4": 0.5, "vix": 23.0, "sahm": 0.40,
                "breadth200": 50.0}
        data = {k: [(day - timedelta(days=C.INDICATORS[k][6]), v)] for k, v in vals.items()}
        data["neworder"], data["funding"], data["funding_sofr"] = [], [], []
        specs = {k: C.spec(k, data[k] if k == "neworder" else None) for k in C.ORDER}
        pubs = {k: [C.usable(k, d) for d, _ in data[k]] for k in C.ORDER}
        sc, pts, missing = C.composite_on(data, day, specs, pubs, {"value": None})
        self.assertEqual(sorted(missing), ["funding", "neworder"])
        sc2, _, missing2 = C.composite_on(data, day, specs, pubs, {"value": 0.25})    # mid-yellow: 50 points
        self.assertEqual(missing2, ["neworder"])
        self.assertAlmostEqual(sc2, 50.0)


class TestBreadth200(unittest.TestCase):
    """P7.12: % of S&P 100 members above their 200- / 50-day SMA, zones, badges, the standalone record."""

    def db(self, paths):
        import sqlite3
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE candles (pair TEXT, ts INTEGER, open REAL, high REAL, low REAL, close REAL,"
                     " volume REAL, PRIMARY KEY (pair, ts))")
        conn.execute("CREATE TABLE sp100_members (symbol TEXT PRIMARY KEY, name TEXT, sector TEXT, source TEXT,"
                     " first_seen TEXT, last_seen TEXT, active INTEGER NOT NULL DEFAULT 1)")
        t0 = 1451606400
        for sym, closes in paths.items():
            conn.execute("INSERT INTO sp100_members (symbol, active) VALUES (?, 1)", (sym,))
            conn.executemany("INSERT INTO candles VALUES (?, ?, ?, ?, ?, ?, 1)",
                             [(sym, t0 + 86400 * i, c, c, c, c) for i, c in enumerate(closes)])
        return conn

    def test_counts_need_the_sma_history(self):
        up = [100 + i for i in range(260)]
        down = [400 - i for i in range(260)]
        conn = self.db({"UP": up, "DN": down, "NEW": [50.0] * 60})
        rows = C.compute_breadth(conn)
        last = rows[-1]
        self.assertEqual(last[1:], (2, 1, 2, 1))           # 200-day and 50-day: UP and DN count, UP above
        self.assertEqual(rows[59][3:], (3, 1))              # day 59: NEW has its 50 closes (flat: not above)
        self.assertEqual(rows[198][1], 0)                  # nobody has 200 closes yet
        self.assertEqual(rows[199][1], 2)
        C.BREADTH_MIN_MEMBERS, old = 2, C.BREADTH_MIN_MEMBERS
        try:
            C.store_breadth(conn, rows)
            b2, b5 = C.stored_breadth(conn)
        finally:
            C.BREADTH_MIN_MEMBERS = old
        self.assertAlmostEqual(b2[-1][1], 50.0)
        self.assertAlmostEqual(b5[-1][1], 50.0)

    def test_zones_and_points(self):
        sp = C.spec("breadth200")
        self.assertEqual([C.zone("breadth200", v, sp) for v in (60.1, 60.0, 40.0, 39.9)], ["green", "yellow", "yellow", "red"])
        self.assertAlmostEqual(C.points("breadth200", 50.0, sp), 50.0)
        self.assertEqual(sp[5], 1)                          # weight 1x

    def test_badges(self):
        days = [date(2026, 1, 1) + timedelta(days=i) for i in range(300)]
        spy = [(d, 100.0 + 0.1 * i) for i, d in enumerate(days)]            # at its high
        data = {"breadth200": [(d, 45.0) for d in days], "breadth50": [(d, 55.0) for d in days]}
        x = C.breadth_extras(data, spy, days[-1])
        self.assertTrue(x["narrow_rally"])
        self.assertFalse(x["washout"])
        self.assertEqual((x["pct50"], x["change_20"]), (55.0, 0.0))
        spy[-1] = (days[-1], 90.0)                                          # 10% off the high
        self.assertFalse(C.breadth_extras(data, spy, days[-1])["narrow_rally"])
        data["breadth200"][-1] = (days[-1], 15.0)
        self.assertTrue(C.breadth_extras(data, spy, days[-1])["washout"])

    def test_record_rearms_after_three_months(self):
        days = [date(2018, 1, 1) + timedelta(days=i) for i in range(700)]
        spy = [(d, 100.0) for d in days]
        spy[50:80] = [(d, 75.0) for d, _ in spy[50:80]]                     # a 25% fall after the first entry
        v = [50.0] * 700
        for i in list(range(40, 45)) + list(range(60, 62)) + list(range(300, 302)):
            v[i] = 35.0
        rec = C.breadth_record(list(zip(days, v)), spy, 40.0)
        self.assertEqual([r["date"] for r in rec], [days[40].isoformat(), days[300].isoformat()])   # 60 is too soon
        self.assertEqual(rec[0]["class"], "hit")
        self.assertEqual(rec[1]["class"], "false alarm")
        self.assertAlmostEqual(rec[1]["fwd_6m"], 0.0)


class TestPanel(unittest.TestCase):
    PAGE = os.path.join(os.path.dirname(__file__), "..", "app", "static", "index.html")

    def test_empty_db_and_footer(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE candles (pair TEXT, ts INTEGER, close REAL)")
        p = C.panel(conn)
        self.assertEqual([g["key"] for g in p["gauges"]], C.ORDER)
        self.assertTrue(all(g["value"] is None for g in p["gauges"]))
        self.assertIsNone(p["composite"])
        self.assertEqual(p["footer"], "Weights and thresholds are conventions, not fitted; see the alarm table "
                                      "for how often this meter has been right.")

    def test_stored_composite_and_calibration_reach_the_panel(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE candles (pair TEXT, ts INTEGER, close REAL)")
        C.ensure_tables(conn)
        conn.execute("INSERT INTO crash_composite VALUES ('2026-12-01', 29.1, 'normal', 9, '[]', '{}')")
        cal = {"peaks": [{"window": "2008 crisis", "peak": 72.5, "date": "2008-12-04", "missing": []},
                         {"window": "2022 bear market", "peak": 42.3, "date": "2022-07-13", "missing": []},
                         {"window": "x", "peak": None}],
               "alarms": {"65": [], "50": []}, "first_day": "1997-01-02"}
        conn.execute("INSERT INTO crash_calibration VALUES (1, '2026-12-02', ?)", (json.dumps(cal),))
        p = C.panel(conn)
        self.assertEqual(p["composite"]["label"], "normal")
        self.assertEqual(len(p["peaks"]), 2)
        self.assertEqual(p["crash_range_low"], 42.3)                   # the bracket starts at the lowest crash peak

    def test_no_trade_calls_in_panel_text(self):
        from test_market_context import TRADE_CALL
        texts = [C.FOOTER, C.GAPS] + [v[0] for v in C.INDICATORS.values()] + [v[1] for v in C.INDICATORS.values()]
        e = json.load(open(os.path.join(os.path.dirname(__file__), "..", "app", "static", "explain.json")))
        texts += [t for k, v in e.items() if k.startswith("cr_") for t in v.values()]
        for t in texts:
            self.assertIsNone(TRADE_CALL.search(t), t)

    def test_page_wiring(self):
        page = open(self.PAGE).read()
        self.assertIn('data-g="panel_crash"', page)
        self.assertLess(page.index('data-g="panel_crash"'), page.index('data-g="panel_trend"'))   # at the top
        self.assertIn("range reached in past crashes (computed)", page)
        self.assertIn("loadCrash()", page)

    def test_route(self):
        import web
        self.assertTrue(any(pat.match("/api/crash") for pat, _ in web.ROUTES))


if __name__ == "__main__":
    unittest.main()
