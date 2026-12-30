"""
Tests for P18.1 (candles_15m.py, V2_PROMPT 8n): field order from Coinbase,
the backwards backfill (chunking, resume, history exhausted), the top-up
replacing the forming bar, and gap counting.
Run from the repo root:   python -m unittest discover -s tests -v
"""

import os
import sqlite3
import sys
import unittest
from urllib.parse import parse_qs, urlparse
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import candles_15m as C  # noqa: E402

NOW = 1_800_000_000 // 900 * 900


def fake(first_ts, bump=0.0, calls=None):
    """A Coinbase stand-in with bars from first_ts on; newest first, as Coinbase sends them."""
    def get(url):
        q = parse_qs(urlparse(url).query)
        a = int(datetime.fromisoformat(q["start"][0].replace("Z", "+00:00")).timestamp())
        b = int(datetime.fromisoformat(q["end"][0].replace("Z", "+00:00")).timestamp())
        assert (b - a) // 900 + 1 <= 300, "more than 300 bars asked"
        if calls is not None:
            calls.append((a, b))
        return [[t, 1.0, 3.0, 2.0, 2.5 + bump, 10.0] for t in range(b, a - 1, -900) if t >= first_ts and t <= NOW]
    return get


def db():
    conn = sqlite3.connect(":memory:")
    C.ensure_tables(conn)
    return conn


class Test15m(unittest.TestCase):
    def test_backfill_chunks_and_field_order(self):
        conn, calls = db(), []
        C.backfill(conn, "BTC-USD", days=10, now=NOW, get=fake(0, calls=calls), sleep=lambda s: None, log=lambda m: None)
        lo, hi, n = C.span(conn, "BTC-USD")
        self.assertEqual((lo, hi), (NOW - 10 * 86400, NOW))
        self.assertEqual(n, 10 * 96 + 1)
        self.assertEqual(len(calls), -(-n // 300))
        self.assertEqual(conn.execute("SELECT open, high, low, close, volume FROM candles_15m LIMIT 1").fetchone(),
                         (2.0, 3.0, 1.0, 2.5, 10.0))

    def test_resume_and_history_exhausted(self):
        conn, calls = db(), []
        listed = NOW - 2 * 86400
        C.backfill(conn, "ETH-USD", days=1, now=NOW, get=fake(listed), sleep=lambda s: None, log=lambda m: None)
        C.backfill(conn, "ETH-USD", days=5, now=NOW, get=fake(listed, calls=calls), sleep=lambda s: None,
                   log=lambda m: None)
        self.assertEqual(C.span(conn, "ETH-USD")[0], listed)
        self.assertGreaterEqual(calls[0][1], NOW - 86400 - 900 - 300 * 900)    # resumed from the oldest stored bar
        self.assertLess(len(calls), 10)                                       # stopped once nothing came back

    def test_topup_replaces_the_forming_bar_and_counts_gaps(self):
        conn = db()
        C.backfill(conn, "BTC-USD", days=1, now=NOW - 3600, get=fake(0), sleep=lambda s: None, log=lambda m: None)
        C.topup(conn, "BTC-USD", now=NOW, get=fake(0, bump=1.0), sleep=lambda s: None, log=lambda m: None)
        self.assertEqual(C.span(conn, "BTC-USD")[1], NOW)
        self.assertEqual(conn.execute("SELECT close FROM candles_15m WHERE ts=?", (NOW - 3600,)).fetchone()[0], 3.5)
        self.assertEqual(C.gaps(conn, "BTC-USD"), (0, 0))
        conn.execute("DELETE FROM candles_15m WHERE ts IN (?, ?)", (NOW - 1800, NOW - 2700))
        self.assertEqual(C.gaps(conn, "BTC-USD"), (2, 2))


if __name__ == "__main__":
    unittest.main()
