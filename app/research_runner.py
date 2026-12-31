"""
StrategyForge P20.2 (V2_PROMPT 8p): the nightly research runner, collector job
`research` (daily 02:00 UTC).

Each night it takes the oldest queued event study (research_queue, copied from
docs/backlog.yaml by `research_queue.py --sync`) that meets all of these:
- its evaluator is registered in research_evaluators.REGISTRY;
- its row still hashes to the frozen hash the sync recorded;
- the hash has never run (no retries, whatever the outcome);
- every data_required entry exists.

It then:
1. records the run (status running);
2. runs the evaluator on a read-only connection;
3. checks the evaluator returned the declared number of tests;
4. writes the result, a FINDINGS draft (numbered at the next --sync) and a
   research_trials row;
5. marks the item done, gate_passed or failed.

A gate pass builds nothing: it sends the ntfy push "gate passed: <title> —
human decision needed", and a family build must be queued by hand with its
budget.

Every write goes through a fenced connection that can insert into or update
research_runs, research_queue and research_trials, and nothing else: no
strategies, candidates, optimizer or forward-test table, no DELETE, no DDL.

  python research_runner.py --night            # the job
  python research_runner.py --night --dry-run  # say what would run, write nothing
"""

import argparse
import json
import os
import sqlite3
import sys
import traceback
from datetime import datetime, timezone

import research_evaluators
import research_queue as R

DB_PATH = R.DB_PATH
WRITABLE = ("research_runs", "research_queue", "research_trials", "sqlite_sequence")
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "")


def _fence(action, arg1, arg2, dbname, source):
    if action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE):
        return sqlite3.SQLITE_OK if arg1 in WRITABLE else sqlite3.SQLITE_DENY
    if action in (sqlite3.SQLITE_READ, sqlite3.SQLITE_SELECT, sqlite3.SQLITE_TRANSACTION,
                  sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_PRAGMA and arg1 in ("table_info", "busy_timeout"):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY        # DELETE, CREATE, DROP, ALTER, ATTACH, other pragmas


def fenced(conn):
    conn.set_authorizer(_fence)
    return conn


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def queue_item(row, cols):
    it = dict(zip(cols, row))
    for k in ("data_required", "declared_hypotheses", "horizons", "instruments"):
        it[k] = json.loads(it[k] or "[]")
    return it


def data_ok(ro, item, stocks_connect=None):
    """(True, []) if every data_required entry exists; else (False, what is missing)."""
    need = item.get("data_required") or []
    if not need:
        return False, ["no data_required declared"]
    missing = []
    for spec in need:
        m = R.DATA_SPEC.match(spec)
        if not m:
            missing.append(f"{spec} (not a checkable spec)")
            continue
        db, table, pair = m.groups()
        try:
            if db == "stocks":
                import stocks
                c = (stocks_connect or (lambda: stocks.connect(ro=True)))()
            else:
                c = ro
            if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                missing.append(spec)
            elif pair and not c.execute(f"SELECT 1 FROM {table} WHERE pair=? LIMIT 1", (pair,)).fetchone():
                missing.append(spec)
            elif not pair and not c.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                missing.append(spec)
        except sqlite3.Error as e:
            missing.append(f"{spec} ({e})")
    return not missing, missing


def findings_draft(item, h, res, outcome, at):
    hyps = "\n".join(f"- {x}" for x in item["declared_hypotheses"])
    head = (f"## F?. {item['title']} ({item['id']}, nightly runner): {res['n_pass']} of {res['n_tests']} pass"
            + ("; gate passed, human decision needed" if outcome == "gate_passed" else ""))
    cons = ("The declared gate passed. Nothing has been built: a family build needs a hand-queued item with its "
            "own budget, and the owner's decision." if outcome == "gate_passed" else
            "The declared gate is not met. No proposal is earned.")
    return f"""{head}

*({at[:10]}, `research_runner.py`, P20.2. Backlog {item['id']}, queued {item.get('queued_on') or '?'}, \
source: {item.get('source') or '?'}. Declaration frozen at hash `{h[:16]}`; evaluator `{item['evaluator']}`.)*

**What was tested.**
{hyps}
- **Instruments:** {', '.join(map(str, item['instruments'])) or '-'}. **Horizons:** {', '.join(map(str, item['horizons'])) or '-'}.
- **Pass bar:** Bonferroni over the family `{item['family']}`, {item['family_size']} tests. **Gate:** {item.get('gate') or '-'}

**Result.** {res['summary']}

**Consequence.** {cons}

{res.get('table_md') or ''}
"""


def pick(conn, ro, registry, log, stocks_connect=None):
    cur = conn.execute("SELECT * FROM research_queue WHERE status='queued' AND kind='event_study'"
                       " ORDER BY COALESCE(queued_on, '9999-12-31'), pos")
    cols = [d[0] for d in cur.description]
    for row in cur.fetchall():
        it = queue_item(row, cols)
        if not it.get("evaluator"):
            log(f"{it['id']}: skipped, no evaluator (run by hand)")
            continue
        if it["evaluator"] not in registry:
            log(f"{it['id']}: skipped, evaluator {it['evaluator']!r} is not registered in this image")
            continue
        h = R.frozen_hash(it)
        if h != it.get("item_hash"):
            log(f"{it['id']}: skipped, its row does not match the hash recorded at sync; re-sync from claude-dev")
            continue
        if conn.execute("SELECT 1 FROM research_runs WHERE item_hash=?", (h,)).fetchone():
            log(f"{it['id']}: skipped, this hypothesis set has already run (no retries)")
            continue
        ok, missing = data_ok(ro, it, stocks_connect)
        if not ok:
            log(f"{it['id']}: skipped, data missing: {', '.join(missing)}")
            continue
        return it, h
    return None, None


def notify_pending(conn, notify, log):
    for run_id, title in conn.execute(
            "SELECT r.run_id, q.title FROM research_runs r JOIN research_queue q ON q.id = r.item_id"
            " WHERE r.outcome='gate_passed' AND COALESCE(r.notified, 0) = 0").fetchall():
        if notify("StrategyForge research", f"gate passed: {title} — human decision needed"):
            conn.execute("UPDATE research_runs SET notified=1 WHERE run_id=?", (run_id,))
            conn.commit()
            log(f"run {run_id}: gate-passed push sent")


def night(db=DB_PATH, registry=None, notify=None, log=print, dry_run=False, stocks_connect=None):
    """Returns 0 if nothing failed (including nights with nothing to run), 1 if an evaluator failed."""
    registry = research_evaluators.REGISTRY if registry is None else registry
    if notify is None:
        import health
        notify = (lambda title, msg: health.send_ntfy(NTFY_TOPIC, title, msg, priority="high", tags="mag"))
    setup = sqlite3.connect(db, timeout=60)
    R.ensure_schema(setup)                    # CREATE IF NOT EXISTS, research_* tables only
    setup.close()
    conn = fenced(sqlite3.connect(db, timeout=60))
    ro = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=60)
    if not dry_run:
        notify_pending(conn, notify, log)
    it, h = pick(conn, ro, registry, log, stocks_connect)
    if it is None:
        log("nothing to run tonight")
        return 0
    log(f"{it['id']}: running {it['evaluator']} ({it['tests']} declared tests, family {it['family']}, "
        f"Bonferroni over {it['family_size']})")
    if dry_run:
        return 0
    at = _now()
    conn.execute("INSERT INTO research_runs (item_id, item_hash, started_at, family_size) VALUES (?, ?, ?, ?)",
                 (it["id"], h, at, it["family_size"]))
    conn.execute("UPDATE research_queue SET status='running' WHERE id=?", (it["id"],))
    conn.commit()
    try:
        res = registry[it["evaluator"]](ro, it)
        if res.get("n_tests") != it["tests"]:
            raise ValueError(f"evaluator returned {res.get('n_tests')} tests; {it['tests']} were declared")
        outcome = "gate_passed" if res.get("gate_passed") else "done"
        draft = findings_draft(it, h, res, outcome, at)
        conn.execute("""UPDATE research_runs SET finished_at=?, outcome=?, n_tests=?, n_pass=?, result_json=?,
                        findings_draft=? WHERE item_hash=?""",
                     (_now(), outcome, res["n_tests"], res.get("n_pass"), json.dumps(res.get("rows") or [], default=str),
                      draft, h))
        conn.execute("INSERT OR IGNORE INTO research_trials VALUES (?, ?, ?, ?, ?)",
                     (it["id"], it["edge_class"], res["n_tests"], it["family_size"], at[:10]))
        conn.execute("UPDATE research_queue SET status=? WHERE id=?", (outcome, it["id"]))
        conn.commit()
        log(f"{it['id']}: {outcome}, {res.get('n_pass')} of {res['n_tests']} pass")
        if outcome == "gate_passed":
            notify_pending(conn, notify, log)
        return 0
    except Exception as e:  # noqa: BLE001 — recorded; the hash never runs again
        conn.rollback()
        tb = traceback.format_exc()[-2000:]
        conn.execute("UPDATE research_runs SET finished_at=?, outcome='failed', error=? WHERE item_hash=?",
                     (_now(), tb, h))
        conn.execute("UPDATE research_queue SET status='failed' WHERE id=?", (it["id"],))
        conn.commit()
        log(f"!! {it['id']}: evaluator failed ({e}); marked failed, never retried")
        return 1


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--night", action="store_true", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--db", default=DB_PATH)
    a = ap.parse_args(argv)
    return night(a.db, dry_run=a.dry_run)


if __name__ == "__main__":
    sys.exit(main_cli())
