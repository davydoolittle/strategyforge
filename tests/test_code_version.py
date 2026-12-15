"""
Tests for the stale-code check (app/code_version.py): the fingerprint, the
collector and web-server comparisons, the banner's wiring.
Run from the repo root:   python -m unittest discover -s tests -v
"""

import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

APP = os.path.join(os.path.dirname(__file__), "..", "app")
sys.path.insert(0, APP)

import code_version as CV  # noqa: E402


class TestCodeVersion(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.dir, "strategies"))
        os.makedirs(os.path.join(self.dir, "__pycache__"))
        for name, text in (("main.py", "a"), ("web.py", "w"), ("strategies/core.py", "c"),
                           ("__pycache__/x.py", "ignored"), ("notes.txt", "ignored")):
            with open(os.path.join(self.dir, name), "w") as f:
                f.write(text)
        self.conn = sqlite3.connect(":memory:")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def write(self, name, text):
        with open(os.path.join(self.dir, name), "w") as f:
            f.write(text)

    def test_fingerprint_covers_python_files_only(self):
        self.assertEqual(sorted(CV.fingerprint(self.dir)), ["main.py", "strategies/core.py", "web.py"])

    def test_unknown_before_the_collector_reports(self):
        r = CV.check(self.conn, CV.fingerprint(self.dir), self.dir)
        self.assertEqual(r["collector"]["state"], "unknown")
        self.assertIn("Rebuild it once", r["collector"]["text"])
        self.assertEqual(r["web"]["state"], "current")

    def test_collector_current_then_stale(self):
        CV.record(self.conn, "collector", self.dir, now="2026-12-15T00:00:00+00:00")
        boot = CV.fingerprint(self.dir)
        self.assertEqual(CV.check(self.conn, boot, self.dir)["collector"]["state"], "current")
        self.write("strategies/core.py", "changed")
        self.write("new_job.py", "new")
        r = CV.check(self.conn, boot, self.dir)
        self.assertEqual(r["collector"]["state"], "stale")
        self.assertEqual(r["collector"]["files"], ["new_job.py", "strategies/core.py"])
        self.assertIn("2 file(s)", r["collector"]["text"])
        self.assertEqual(r["web"]["files"], ["new_job.py", "strategies/core.py"])     # this server too

    def test_web_py_alone_needs_a_restart_not_a_rebuild(self):
        CV.record(self.conn, "collector", self.dir)
        boot = CV.fingerprint(self.dir)
        self.write("web.py", "changed")
        r = CV.check(self.conn, boot, self.dir)
        self.assertEqual(r["collector"]["state"], "current")
        self.assertEqual((r["web"]["state"], r["web"]["files"]), ("stale", ["web.py"]))
        self.assertIn("docker restart strategyforge-web", r["web"]["text"])

    def test_removed_file_counts(self):
        CV.record(self.conn, "collector", self.dir)
        os.remove(os.path.join(self.dir, "main.py"))
        self.assertEqual(CV.check(self.conn, {}, self.dir)["collector"]["files"], ["main.py"])

    def test_wiring(self):
        main_src = open(os.path.join(APP, "main.py")).read()
        self.assertIn('code_version.record(conn, "collector")', main_src)
        import web
        self.assertTrue(any(p.match("/api/codecheck") for p, _ in web.ROUTES))
        page = open(os.path.join(APP, "static", "index.html")).read()
        self.assertIn('id="codecheck"', page)
        self.assertIn("loadCodeCheck()", page)

    def test_no_trade_calls(self):
        from test_market_context import TRADE_CALL
        CV.record(self.conn, "collector", self.dir)
        self.write("main.py", "x")
        r = CV.check(self.conn, {}, self.dir)
        for k in ("collector", "web"):
            self.assertIsNone(TRADE_CALL.search(r[k]["text"]))


if __name__ == "__main__":
    unittest.main()
