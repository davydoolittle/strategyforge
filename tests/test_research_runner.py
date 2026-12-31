import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import main  # noqa: E402
import research_queue as R  # noqa: E402
import research_runner as RR  # noqa: E402
import web  # noqa: E402

GUARDED = ("strategies", "candidates", "sr_trials", "effective_trials", "trial_series", "paper_trades",
           "paper_positions", "signals_log", "playbox_trials", "lineage")


def item(i, **kw):
    it = {k: ([] if k in R.LISTS else None) for k in R.FIELDS}
    it.update(id=i, title=f"study {i}", edge_class="calendar", kind="event_study", status="queued",
              declared_hypotheses=["H1: mean > 0"], tests=2, family="fam", evaluator="fake",
              data_required=["forge.candles[pair=BTC-USD]"], queued_on="2027-01-01", source="test")
    it.update(kw)
    return it


def result(n_pass=0, gate=False, n_tests=2):
    return {"n_tests": n_tests, "n_pass": n_pass, "gate_passed": gate, "summary": "Nothing passes.",
            "table_md": "| t | p |\n|---|---|\n| a | 0.5 |", "rows": [{"t": "a", "p": 0.5}]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "forge.db")
        c = sqlite3.connect(self.db)
        for t in GUARDED:
            c.execute(f"CREATE TABLE {t} (id INTEGER PRIMARY KEY, x TEXT)")
            c.execute(f"INSERT INTO {t} (x) VALUES ('keep')")
        c.execute("CREATE TABLE candles (pair TEXT, ts INTEGER, close REAL)")
        c.execute("INSERT INTO candles VALUES ('BTC-USD', 0, 1.0)")
        c.commit()
        self.c = c
        self.pushes, self.logs = [], []

    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()

    def queue(self, *items):
        d = {"intro": "# B\n", "items": list(items), "appendix": []}
        R.sync(self.c, d, "# F\n\n## F1. x\n", log=lambda *a: None)
        return d

    def night(self, registry, ok=True):
        def push(title, msg):
            self.pushes.append(msg)
            return ok
        return RR.night(self.db, registry=registry, notify=push, log=self.logs.append)

    def guarded_untouched(self):
        for t in GUARDED:
            self.assertEqual(self.c.execute(f"SELECT x FROM {t}").fetchall(), [("keep",)], t)


class TestFence(Base):
    def test_runner_connection_cannot_write_strategy_tables(self):
        RR.night(self.db, registry={}, notify=lambda *a: True, log=lambda *a: None)   # creates research_*
        f = RR.fenced(sqlite3.connect(self.db))
        for t in GUARDED:
            for sql in (f"INSERT INTO {t} (x) VALUES ('bad')", f"UPDATE {t} SET x='bad'", f"DELETE FROM {t}"):
                with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                    f.execute(sql)
        for sql in ("CREATE TABLE evil (a)", "DROP TABLE strategies", "DELETE FROM research_runs",
                    "ALTER TABLE candidates ADD COLUMN y", "ATTACH DATABASE ':memory:' AS x"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                f.execute(sql)
        f.execute("INSERT INTO research_runs (item_id, item_hash) VALUES ('B1', 'h')")
        f.execute("UPDATE research_queue SET status='x' WHERE 0")
        f.rollback()
        self.guarded_untouched()

    def test_evaluator_gets_read_only_connection(self):
        self.queue(item("B1"))

        def bad(ro, it):
            ro.execute("UPDATE strategies SET x='bad'")
            return result()
        self.assertEqual(self.night({"fake": bad}), 1)
        self.guarded_untouched()
        self.assertEqual(self.c.execute("SELECT outcome FROM research_runs").fetchone(), ("failed",))


class TestNight(Base):
    def test_runs_one_item_writes_record_and_no_retry(self):
        self.queue(item("B1"), item("B2", queued_on="2027-01-02"))
        calls = []

        def fake(ro, it):
            calls.append(it["id"])
            return result()
        self.assertEqual(self.night({"fake": fake}), 0)
        self.assertEqual(calls, ["B1"])                                      # oldest first, one a night
        run = self.c.execute("SELECT item_id, outcome, n_tests, n_pass, family_size, findings_draft FROM research_runs"
                             ).fetchone()
        self.assertEqual(run[:5], ("B1", "done", 2, 0, 2))
        self.assertTrue(run[5].startswith("## F?. study B1 (B1, nightly runner): 0 of 2 pass"))
        self.assertIn("- H1: mean > 0", run[5])
        self.assertEqual(self.c.execute("SELECT * FROM research_trials").fetchall(),
                         [("B1", "calendar", 2, 2, run_date(self.c))])
        self.assertEqual(self.c.execute("SELECT status FROM research_queue WHERE id='B1'").fetchone(), ("done",))
        self.assertEqual(self.pushes, [])
        self.night({"fake": fake})
        self.assertEqual(calls, ["B1", "B2"])
        self.night({"fake": fake})
        self.assertEqual(calls, ["B1", "B2"])                                # nothing left; never re-run
        self.guarded_untouched()

    def test_same_hash_never_reruns_even_if_requeued(self):
        it = item("B1")
        self.queue(it)
        n = []
        self.night({"fake": lambda ro, i: n.append(1) or result()})
        self.c.execute("UPDATE research_queue SET status='queued'")
        self.c.commit()
        self.night({"fake": lambda ro, i: n.append(1) or result()})
        self.assertEqual(len(n), 1)
        self.assertTrue(any("already run" in m for m in self.logs))

    def test_gate_pass_pushes_and_builds_nothing(self):
        self.queue(item("B1"))
        self.night({"fake": lambda ro, i: result(n_pass=1, gate=True)}, ok=False)    # push fails
        self.assertEqual(self.c.execute("SELECT status FROM research_queue").fetchone(), ("gate_passed",))
        self.assertEqual(self.pushes, ["gate passed: study B1 — human decision needed"])
        self.night({}, ok=True)                                                     # retried next night
        self.assertEqual(len(self.pushes), 2)
        self.assertEqual(self.c.execute("SELECT notified FROM research_runs").fetchone(), (1,))
        self.night({}, ok=True)
        self.assertEqual(len(self.pushes), 2)
        self.guarded_untouched()

    def test_failure_and_wrong_test_count(self):
        self.queue(item("B1"), item("B2", queued_on="2027-01-02"))

        def boom(ro, it):
            raise RuntimeError("bad data")
        self.assertEqual(self.night({"fake": boom}), 1)
        self.assertEqual(self.c.execute("SELECT status FROM research_queue WHERE id='B1'").fetchone(), ("failed",))
        self.assertEqual(self.night({"fake": lambda ro, i: result(n_tests=3)}), 1)
        err = self.c.execute("SELECT error FROM research_runs WHERE item_id='B2'").fetchone()[0]
        self.assertIn("3 tests; 2 were declared", err)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM research_trials").fetchone(), (0,))

    def test_skips(self):
        self.queue(item("B1", data_required=["forge.candles[pair=SOL-USD]"]),
                   item("B2", evaluator="not_here"), item("B3", evaluator=None),
                   item("B4", data_required=["daily bars for everything"]),
                   item("B5", kind="strategy"), item("B6", status="proposed"))
        self.assertEqual(self.night({"fake": lambda ro, i: result()}), 0)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM research_runs").fetchone(), (0,))
        text = "\n".join(self.logs)
        self.assertIn("B1: skipped, data missing", text)
        self.assertIn("B2: skipped, evaluator 'not_here' is not registered", text)
        self.assertIn("B3: skipped, no evaluator", text)
        self.assertIn("B4: skipped, data missing: daily bars for everything (not a checkable spec)", text)
        self.assertNotIn("B5", text)
        self.assertNotIn("B6", text)

    def test_tampered_row_skipped(self):
        self.queue(item("B1"))
        self.c.execute("""UPDATE research_queue SET declared_hypotheses='["H1: mean > 0", "H2: sneaked in"]'""")
        self.c.commit()
        self.night({"fake": lambda ro, i: result()})
        self.assertTrue(any("does not match the hash" in m for m in self.logs))

    def test_round_trip_into_findings(self):
        d = self.queue(item("B1"))
        self.night({"fake": lambda ro, i: result()})
        d, f = R.sync(self.c, d, "# F\n\n## F1. x\n", log=lambda *a: None)
        self.assertIn("## F2. study B1 (B1, nightly runner): 0 of 2 pass", f)
        self.assertEqual(d["items"][0]["status"], "done")
        self.assertEqual(d["items"][0]["result_findings_ref"], ["F2"])


def run_date(c):
    return c.execute("SELECT substr(started_at, 1, 10) FROM research_runs").fetchone()[0]


class TestSchedule(unittest.TestCase):
    def test_daily(self):
        self.assertEqual(main.parse_schedule("daily@02:00"), (86400, (None, 2, 0)))
        t = 1767225600                                   # 2026-01-01 00:00 UTC
        self.assertEqual(main.last_weekly_slot(t + 3 * 3600, (None, 2, 0)), t + 2 * 3600)
        self.assertEqual(main.last_weekly_slot(t + 3600, (None, 2, 0)), t + 2 * 3600 - 86400)
        self.assertEqual(web.next_due("daily@02:00", t + 2 * 3600 + 5), t + 2 * 3600 + 86400)
        self.assertEqual(main.parse_schedule("mon@06:00"), (7 * 86400, (0, 6, 0)))
        with self.assertRaises(ValueError):
            main.parse_schedule("dayly@02:00")

    def test_job_listed(self):
        spec = {n: (s, cmd) for n, s, cmd, _ in main.JOB_SPECS}
        self.assertEqual(spec["research"], ("daily@02:00", "research_runner.py --night"))


if __name__ == "__main__":
    unittest.main()
