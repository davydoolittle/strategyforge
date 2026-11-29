"""
Tests for the dashboard's trade windows and journal panels (web.windows_panel,
/api/windows, /api/journal): the footer, the structure, the label, and that no
string they show reads as a trade call. Every explain key is covered by
tests/test_explain_keys.py.
Run from the repo root:   python -m unittest discover -s tests -v
"""

import json
import os
import re
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import trade_windows as TW  # noqa: E402
import web  # noqa: E402
from test_market_context import TRADE_CALL  # noqa: E402
from test_tracker_panel import strings  # noqa: E402

PAGE = os.path.join(os.path.dirname(__file__), "..", "app", "static", "index.html")


def db():
    conn = sqlite3.connect(":memory:")
    TW.ensure_tables(conn)
    TW.ensure_basket_tables(conn)
    rule = {"value": 30.0, "threshold": 20.0, "slack": -0.5, "cmp_slack": -0.6, "cmp_date": "2026-11-20",
            "arrow": "up", "projection": {"sessions": 25}, "pass": False, "note": "P/E vs sector median",
            "text": TW.RULE_TEXT["P5"]}
    ok = {**rule, "slack": 0.2, "pass": True, "arrow": "flat", "projection": None}
    listed = {"window": "position", "ticker": "AAA", "eligible": True, "passed": 5, "rank": 1, "near_miss": False,
              "rules": {c: ok for c in TW.POSITION_RULES}, "removal": "P4", "failed": [], "sector": "35",
              "earnings": {"flag": True, "basis": "2025-12-01"}}
    near = {"window": "position", "ticker": "BBB", "eligible": True, "passed": 4, "rank": None, "near_miss": True,
            "rules": {**{c: ok for c in TW.POSITION_RULES}, "P5": rule}, "failed": ["P5"], "sector": "28"}
    grey = {"window": "position", "ticker": "CCC", "eligible": False, "passed": 0, "last_filed": "2026-02-20",
            "excluded": "fundamentals older than 120 days (latest filing with usable SEC facts: 2026-02-20)"}
    TW.store(conn, "2026-11-27", [listed, near, grey])
    conn.execute("INSERT INTO tw_basket_nav VALUES ('position', '2026-11-27', 1.0, 1.0, '[]')")
    conn.execute("INSERT INTO tw_basket_nav VALUES ('position', '2026-12-01', 1.01, 1.005, '[\"AAA\"]')")
    conn.execute("INSERT INTO tw_basket_rebal VALUES ('position', '2026-12-01', '2026-11-27', '[\"AAA\"]', 0.5)")
    conn.commit()
    return conn


class TestWindowsPanel(unittest.TestCase):
    def test_structure_footer_and_label(self):
        p = web.windows_panel(db())
        self.assertEqual(p["footer"], "Screens rank by stated rules; nothing here is a validated signal. "
                                      "Baskets and marked trades are the forward record.")
        w = p["windows"]["position"]
        self.assertEqual([r["ticker"] for r in w["listed"]], ["AAA"])
        self.assertEqual([r["ticker"] for r in w["near_misses"]], ["BBB"])
        self.assertEqual(w["near_misses"][0]["rules"]["P5"]["arrow"], "up")
        self.assertEqual([r["ticker"] for r in w["grey"]], ["CCC"])
        self.assertEqual(w["basket"]["label"], "paper basket, forward record from 2026-11-27; not a validated strategy")
        self.assertAlmostEqual(w["basket"]["return"], 0.01)

    def test_company_names_under_tickers(self):
        conn = db()
        conn.execute("CREATE TABLE sp100_members (symbol TEXT, name TEXT)")
        conn.execute("INSERT INTO sp100_members VALUES ('AAA', 'Aaa Corp')")
        conn.execute("CREATE TABLE tradable_assets (symbol TEXT, name TEXT)")
        conn.executemany("INSERT INTO tradable_assets VALUES (?, ?)", [("AAA", "AAA LISTING NAME"), ("BBB", "Bbb Inc")])
        w = web.windows_panel(conn)["windows"]["position"]
        self.assertEqual(w["listed"][0]["name"], "Aaa Corp")                  # the S&P 100 name wins
        self.assertEqual(w["near_misses"][0]["name"], "Bbb Inc")              # then the listing name
        self.assertIsNone(w["grey"][0]["name"])                               # unknown: no name, no error

    def test_no_trade_calls(self):
        p = web.windows_panel(db())
        for s in strings(p):
            self.assertIsNone(TRADE_CALL.search(s), s)
        with open(PAGE) as f:
            visible = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", f.read(), flags=re.S)
        self.assertIsNone(TRADE_CALL.search(visible))
        with open(os.path.join(os.path.dirname(PAGE), "explain.json")) as f:
            for k, v in json.load(f).items():
                for s in v.values():
                    self.assertIsNone(TRADE_CALL.search(s), k)

    def test_page_never_hides_the_browser_window_object(self):
        """A parameter or variable named `window` hid the browser's window object
        and silently broke "mark as traded" (2026-11-29)."""
        with open(PAGE) as f:
            js = f.read()
        js = js[js.index("<script>\n"):]
        self.assertIsNone(re.search(r"function\s*\w*\s*\([^)]*\bwindow\b[^)]*\)", js))
        self.assertIsNone(re.search(r"\(\s*[^()]*\bwindow\b[^()]*\)\s*=>", js))
        self.assertIsNone(re.search(r"\b(let|const|var)\s+window\b", js))

    def test_every_window_row_can_be_marked(self):
        with open(PAGE) as f:
            js = f.read()
        body = js[js.index("function windowTable("):js.index("async function loadWindows(")]
        self.assertGreaterEqual(body.count("markTraded(r.ticker, w, r.close)"), 2)   # listed rows and near-misses

    def test_no_scores_yet(self):
        self.assertIn("no trade-window scores yet", web.windows_panel(sqlite3.connect(":memory:"))["missing"])


if __name__ == "__main__":
    unittest.main()
