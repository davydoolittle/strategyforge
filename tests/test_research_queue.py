import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import research_queue as R  # noqa: E402
import yamlite  # noqa: E402


def item(i, **kw):
    it = {k: ([] if k in R.LISTS else None) for k in R.FIELDS}
    it.update(id=i, title=f"idea {i}", edge_class="calendar", kind="event_study", status="queued")
    it.update(kw)
    return it


def doc(*items):
    return {"intro": "# Research backlog\n\nIntro text.\n", "items": list(items),
            "appendix": [{"heading": "Tracker screens", "body": "| a | b |\n|---|---|\n"}]}


class TestYamlite(unittest.TestCase):
    def test_round_trip(self):
        x = {"intro": "# T\n\nline two\n", "items": [
            {"id": "B1", "n": 3, "f": 0.5, "t": True, "z": None, "e": [], "m": {}, "q": 'a "quoted": x # y',
             "lst": ["a", 1, None, "two\nlines"], "nest": {"k": [{"a": 1, "b": [1, 2]}]},
             "lit": "no trailing newline\n  indented second", "pad": " leading space\nx", "tail": "x\n\n"}],
             "u": "naïve – dash"}
        self.assertEqual(yamlite.load(yamlite.dump(x, "# header")), x)

    def test_hand_written_forms(self):
        t = "# c\nitems:\n- id: B9\n  title: plain words here\n  tests: 4\n  tags: [a, b]\n  h: [4, 8]\n  z: ~\n"
        self.assertEqual(yamlite.load(t), {"items": [{"id": "B9", "title": "plain words here", "tests": 4,
                                                      "tags": ["a", "b"], "h": [4, 8], "z": None}]})

    def test_bad_key_refused(self):
        with self.assertRaises(ValueError):
            yamlite.dump({"bad key": 1})


class TestQueue(unittest.TestCase):
    def test_validate(self):
        self.assertEqual(R.validate(doc(item("B1"))), [])
        errs = R.validate(doc(item("B1", edge_class="magic"), item("B1", status="maybe"),
                              item("B2", evaluator="x")))
        self.assertTrue(any("edge_class" in e for e in errs))
        self.assertTrue(any("duplicate" in e for e in errs))
        self.assertTrue(any("status" in e for e in errs))
        self.assertTrue(any("needs declared_hypotheses" in e for e in errs))

    def test_family_sizes(self):
        items = [item("B1", status="done", family="f", tests=42, bonferroni_family_size=42),
                 item("B2", status="done", family="f", tests=42, bonferroni_family_size=84),
                 item("B3", family="f", tests=10), item("B4", family="g", tests=5), item("B5")]
        s = R.family_sizes(items)
        self.assertEqual(s, {"B1": 42, "B2": 84, "B3": 94, "B4": 5, "B5": None})

    def test_hash_ignores_status_but_not_hypotheses(self):
        a = item("B1", declared_hypotheses=["H1"], tests=3)
        h = R.frozen_hash(a)
        self.assertEqual(R.frozen_hash(dict(a, status="done", status_note="x", notes="y")), h)
        self.assertNotEqual(R.frozen_hash(dict(a, declared_hypotheses=["H1", "H2"])), h)

    def test_render(self):
        d = doc(item("B1", title="a | b", notes="n", declaration_heading="B1. Declared", declaration="Body.\n"))
        md = R.render_md(d)
        self.assertIn("| B1 | a \\| b | queued | n |", md)
        self.assertIn("## B1. Declared\n\nBody.\n", md)
        self.assertIn("## Tracker screens\n\n| a | b |", md)

    def test_save_load(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "b.yaml")
            d = doc(item("B1", declared_hypotheses=["H1: x > 0"], horizons=[4, 8], declaration="Body\n\n- a\n"))
            R.save(d, p)
            self.assertEqual(R.load(p)["items"][0], d["items"][0])


FIND = "# Findings\n\n## F2. Second\n\ntext\n\n## F1. First\n\ntext\n"


class TestSync(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")

    def test_push_ledger_and_findings_index(self):
        d = doc(item("B1", status="done", family="f", tests=40, bonferroni_family_size=40, queued_on="2026-11-27"),
                item("B2", family="f", tests=4))
        d, f = R.sync(self.c, d, FIND, log=lambda *a: None)
        self.assertEqual(f, FIND)
        self.assertEqual(self.c.execute("SELECT family_size FROM research_queue WHERE id='B2'").fetchone(), (44,))
        self.assertEqual(self.c.execute("SELECT * FROM research_trials").fetchall(),
                         [("B1", "calendar", 40, 40, "2026-11-27")])
        self.assertEqual(self.c.execute("SELECT ref, line FROM research_findings ORDER BY pos").fetchall(),
                         [("F2", "Second"), ("F1", "First")])
        R.sync(self.c, d, FIND, log=lambda *a: None)                       # idempotent
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM research_trials").fetchone(), (1,))

    def test_pull_runner_result_and_number_finding(self):
        it = item("B2", family="f", tests=4, declared_hypotheses=["H1"], evaluator="fake")
        d = doc(it)
        R.sync(self.c, d, FIND, log=lambda *a: None)
        self.c.execute("UPDATE research_queue SET status='done' WHERE id='B2'")
        self.c.execute("INSERT INTO research_runs (item_id, item_hash, started_at, finished_at, outcome, n_tests,"
                       " family_size, n_pass, findings_draft) VALUES ('B2', ?, 'x', 'y', 'done', 4, 4, 0,"
                       " '## F?. Null result\n\nbody\n')", (R.frozen_hash(it),))
        d, f = R.sync(self.c, d, FIND, log=lambda *a: None)
        self.assertTrue(f.startswith("# Findings\n\n## F3. Null result\n\nbody\n\n## F2."))
        self.assertEqual(d["items"][0]["status"], "done")
        self.assertEqual(d["items"][0]["result_findings_ref"], ["F3"])
        d, f2 = R.sync(self.c, d, f, log=lambda *a: None)                   # not appended twice
        self.assertEqual(f2, f)

    def test_running_run_is_not_reset(self):
        it = item("B2", family="f", tests=4, declared_hypotheses=["H1"], evaluator="fake")
        d = doc(it)
        R.sync(self.c, d, FIND, log=lambda *a: None)
        self.c.execute("INSERT INTO research_runs (item_id, item_hash, started_at) VALUES ('B2', ?, 'x')",
                       (R.frozen_hash(it),))
        self.c.execute("UPDATE research_queue SET status='running' WHERE id='B2'")
        d, _ = R.sync(self.c, d, FIND, log=lambda *a: None)
        self.assertEqual(self.c.execute("SELECT status FROM research_queue").fetchone(), ("running",))

    def test_frozen_edit_refused(self):
        it = item("B2", status="done", family="f", tests=4, declared_hypotheses=["H1"])
        R.sync(self.c, doc(it), FIND, log=lambda *a: None)
        with self.assertRaises(ValueError):
            R.sync(self.c, doc(dict(it, declared_hypotheses=["H1", "H2 added later"])), FIND, log=lambda *a: None)
        R.sync(self.c, doc(dict(it, notes="a note may change")), FIND, log=lambda *a: None)


class TestLiveFile(unittest.TestCase):
    def test_repo_backlog_valid_and_rendered(self):
        d = R.load()
        self.assertEqual(R.validate(d), [])
        with open(R.MD_PATH) as f:
            self.assertEqual(f.read(), R.render_md(d), "RESEARCH_BACKLOG.md is stale: run research_queue.py --render")
        vwap = [it for it in d["items"] if it.get("family") == "vwap_poc"]
        self.assertEqual(sum(it["tests"] for it in vwap), 570)
        self.assertEqual(max(it["bonferroni_family_size"] for it in vwap), 570)



class TestPanel(unittest.TestCase):
    def test_panel(self):
        c = sqlite3.connect(":memory:")
        self.assertIn("missing", R.panel(c))
        d = doc(item("B1", status="done", family="f", tests=40, bonferroni_family_size=40, edge_class="calendar"),
                item("B2", status="gate_passed", family="g", tests=3, bonferroni_family_size=3, edge_class="event",
                     title="Buy SPY after a filing"))
        R.sync(c, d, FIND, log=lambda *a: None)
        p = R.panel(c)
        self.assertEqual(p["footer"], "The runner tests declared hypotheses; it never searches parameters or edits strategies.")
        cls = {x["edge_class"]: x for x in p["classes"]}
        self.assertEqual(cls["calendar"]["tested"], 40)
        self.assertEqual(cls["event"]["tested"], 3)
        self.assertAlmostEqual(cls["calendar"]["ceiling_sigma"], round(R.ceiling_multiple(40), 2))
        self.assertIsNone(cls["trend"]["ceiling_sigma"])
        self.assertEqual([x["id"] for x in p["gate_passed"]], ["B2"])
        self.assertEqual([f["ref"] for f in p["findings"]], ["F2", "F1"])
        self.assertEqual(p["queue"][1]["title"], "[trade wording removed] after a filing")
        self.assertIsNone(R.TRADE_CALL.search(str(p)))


if __name__ == "__main__":
    unittest.main()
