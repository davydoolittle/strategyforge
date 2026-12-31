import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import research_queue as R  # noqa: E402
import scout as S  # noqa: E402

NOW = datetime(2027, 1, 4, 3, 0, tzinfo=timezone.utc)          # a Monday


def prop(i, **kw):
    p = {"title": f"Idea {i}", "source_url": f"https://arxiv.org/abs/2701.0000{i}", "source_name": "arXiv",
         "source_date": "2027-01-02", "states": "A rule.", "unstated": "Costs.", "edge_class": "calendar",
         "duplicate_of": None, "data_required": ["daily ETF bars"], "data_on_hand": "yes", "grade": "Testable."}
    p.update(kw)
    return p


def fake(props, cost=0.42, subtype="success", calls=None):
    def runner(cmd, **kw):
        if calls is not None:
            calls.append((cmd, kw))
        return SimpleNamespace(stdout=json.dumps({"type": "result", "subtype": subtype, "total_cost_usd": cost,
                                                  "structured_output": {"proposals": props}, "result": ""}),
                               returncode=0)
    return runner


class TestScout(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.yaml = os.path.join(self.t, "backlog.yaml")
        self.md = os.path.join(self.t, "b.md")
        self.db = os.path.join(self.t, "forge.db")
        shutil.copy(R.YAML_PATH, self.yaml)
        self.before = R.load(self.yaml)

    def tearDown(self):
        shutil.rmtree(self.t)

    def run_scout(self, runner, **kw):
        return S.run(self.db, self.yaml, self.md, budget=kw.pop("budget", None), runner=runner,
                     log=lambda *a: None, now=kw.pop("now", NOW))

    def test_command_is_restricted(self):
        calls = []
        self.run_scout(fake([], calls=calls))
        cmd, kw = calls[0]
        self.assertEqual(cmd[cmd.index("--max-budget-usd") + 1], "2.00")
        self.assertEqual(cmd[cmd.index("--tools") + 1], "WebSearch,WebFetch")
        for flag in ("--restricted", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(flag, cmd)
        self.assertEqual(cmd[cmd.index("--permission-mode") + 1], "dontAsk")
        allowed = cmd[cmd.index("--allowedTools") + 1:]
        self.assertIn("WebFetch(domain:arxiv.org)", allowed)
        self.assertFalse(any("Bash" in a or "Edit" in a or "Write" in a for a in allowed))
        self.assertEqual(os.listdir(kw["cwd"]) if os.path.exists(kw["cwd"]) else [], [])
        self.assertNotIn("youtube", " ".join(allowed))

    def test_writes_proposed_only_and_logs_spend(self):
        self.assertEqual(self.run_scout(fake([prop(1), prop(2, edge_class="event", duplicate_of="B3")])), 0)
        d = R.load(self.yaml)
        new = d["items"][len(self.before["items"]):]
        nxt = S.next_id(self.before)
        self.assertEqual([it["id"] for it in new], [nxt, f"B{int(nxt[1:]) + 1}"])
        self.assertEqual({it["status"] for it in new}, {"proposed"})
        self.assertEqual(R.validate(d), [])
        self.assertEqual(d["items"][:len(self.before["items"])], self.before["items"])   # nothing else changed
        self.assertIn("Duplicate of: B3", new[1]["notes"])
        self.assertIn("**What it leaves unstated:** Costs.", new[0]["declaration"])
        with open(self.md) as f:
            self.assertIn(f"{nxt}. Scout proposal: Idea 1", f.read())
        row = sqlite3.connect(self.db).execute("SELECT status, cost_usd, budget_usd, n_returned, n_written, written"
                                               " FROM research_scout").fetchone()
        self.assertEqual(row, ("success", 0.42, 2.0, 2, 2, json.dumps([it["id"] for it in new])))

    def test_rejections(self):
        props = [prop(1, source_url="https://www.youtube.com/watch?v=x"),
                 prop(2, source_url="https://some-signal-shop.example/strategy"),
                 prop(3, edge_class="magic"), prop(4, title="Sector-only cross-sectional momentum"),
                 prop(5, duplicate_of="B999"), {"no": "title"}]
        self.run_scout(fake(props))
        new = R.load(self.yaml)["items"][len(self.before["items"]):]
        self.assertEqual([it["title"] for it in new], ["Idea 5"])
        self.assertIn("Duplicate of: none", new[0]["notes"])                 # unknown id dropped
        rej = json.loads(sqlite3.connect(self.db).execute("SELECT rejected FROM research_scout").fetchone()[0])
        reasons = " | ".join(r for _, r in rej)
        for want in ("blocked domain www.youtube.com", "not a declared source", "edge_class", "already in the backlog",
                     "missing title"):
            self.assertIn(want, reasons)

    def test_weekly_cap(self):
        self.run_scout(fake([prop(i) for i in range(1, 5)]))
        self.run_scout(fake([prop(i) for i in range(5, 9)], ), now=NOW.replace(day=6))   # same ISO week
        d = R.load(self.yaml)
        self.assertEqual(len(d["items"]) - len(self.before["items"]), 5)
        self.run_scout(fake([prop(9)]), now=NOW.replace(day=11))                         # next week
        self.assertEqual(len(R.load(self.yaml)["items"]) - len(self.before["items"]), 6)

    def test_failure_writes_nothing(self):
        def boom(cmd, **kw):
            raise OSError("claude not found")
        self.assertEqual(self.run_scout(boom), 1)
        self.assertEqual(R.load(self.yaml), self.before)
        self.assertEqual(sqlite3.connect(self.db).execute("SELECT status FROM research_scout").fetchone(), ("error",))

    def test_budget_override_and_over_cap_flag(self):
        calls = []
        self.run_scout(fake([], cost=1.2, calls=calls), budget=1.0)
        cmd = calls[0][0]
        self.assertEqual(cmd[cmd.index("--max-budget-usd") + 1], "1.00")
        self.assertEqual(sqlite3.connect(self.db).execute("SELECT note FROM research_scout").fetchone(),
                         ("spend reported above the cap",))

    def test_result_text_fallback(self):
        out = json.dumps({"subtype": "success", "total_cost_usd": 0.1,
                          "result": 'Here: ```json\n{"proposals": [{"title": "x"}]}\n```'})
        props, cost, status = S.parse_output(out)
        self.assertEqual((props, cost, status), ([{"title": "x"}], 0.1, "success"))

    def test_sources_file(self):
        cfg = S.load_sources()
        self.assertIn("arxiv.org", cfg["domains"])
        self.assertEqual(cfg["budget_usd"], 2.0)
        bad = os.path.join(self.t, "s.yaml")
        with open(bad, "w") as f:
            f.write('practitioner:\n  - name: "x"\n    url: "https://youtube.com"\n    domains: ["m.youtube.com"]\n'
                    'blocked_domains: ["youtube.com"]\n')
        with self.assertRaises(ValueError):
            S.load_sources(bad)


if __name__ == "__main__":
    unittest.main()
