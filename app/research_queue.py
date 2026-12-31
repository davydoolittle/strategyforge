"""
StrategyForge P20.1 / P20.4 (V2_PROMPT 8p): the research queue.

docs/backlog.yaml is the source of truth; docs/RESEARCH_BACKLOG.md is generated
from it (`--render`). One entry per idea, with these fields:

    id, title, source, edge_class, kind, data_required, status, status_note,
    queued_on, declared_hypotheses, horizons, instruments, tests, family,
    bonferroni_family_size, gate, evaluator, result_findings_ref, notes,
    declaration_heading, declaration

- edge_class is one of EDGE_CLASSES.
- status is one of STATUSES. 'parked' (an idea, not queued) holds the old
  "deferred" / "not registered" / "not testable" rows. 'failed' is an
  evaluator that crashed; the runner never retries it.
- The declaration fields (FROZEN) are hashed into the record when an item
  starts running. After that, any edit to them makes --sync refuse.
- bonferroni_family_size is computed: the tests already run in the item's
  family, plus the item's own. Once an item has run, the value is frozen.
- data_required entries the runner checks look like `forge.candles_15m`,
  `stocks.eq_bars_5m` or `forge.candles[pair=SOL-USD]`. Anything else is a
  description and counts as not available.

The collector cannot see docs/: its image holds app/ only. So `--sync`
(claude-dev) does the round trip:
- copies the queue into forge.db `research_queue` for the nightly runner and
  the dashboard;
- pulls the runner's finished results back into backlog.yaml;
- appends their FINDINGS entries with the next F number;
- indexes FINDINGS headings for the panel;
- re-renders the Markdown.

  python research_queue.py --check      # validate backlog.yaml
  python research_queue.py --render     # backlog.yaml -> RESEARCH_BACKLOG.md
  python research_queue.py --sync       # the round trip above (claude-dev)
"""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone

import validation
import yamlite

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YAML_PATH = os.path.join(ROOT, "docs", "backlog.yaml")
MD_PATH = os.path.join(ROOT, "docs", "RESEARCH_BACKLOG.md")
FINDINGS_PATH = os.path.join(ROOT, "docs", "FINDINGS.md")
DB_PATH = os.environ.get("FORGE_DB", os.path.join(ROOT, "data", "forge.db"))

EDGE_CLASSES = ("trend", "pullback-continuation", "sweep-reversal", "cross-sectional", "calendar", "event", "other")
STATUSES = ("proposed", "parked", "queued", "running", "done", "gate_passed", "failed", "declined")
RAN = ("running", "done", "gate_passed", "failed")             # the runner has touched these: frozen
KINDS = ("event_study", "strategy", "forward_test", "other")
FROZEN = ("id", "kind", "data_required", "declared_hypotheses", "horizons", "instruments", "tests", "family",
          "gate", "evaluator", "declaration")
FIELDS = ("id", "title", "source", "edge_class", "kind", "data_required", "status", "status_note", "queued_on",
          "declared_hypotheses", "horizons", "instruments", "tests", "family", "bonferroni_family_size", "gate",
          "evaluator", "result_findings_ref", "notes", "declaration_heading", "declaration")
LISTS = ("data_required", "declared_hypotheses", "horizons", "instruments", "result_findings_ref")
DATA_SPEC = re.compile(r"^(forge|stocks)\.([a-z_][a-z0-9_]*)(?:\[pair=([A-Z0-9-]+)\])?$")
FOOTER = "The runner tests declared hypotheses; it never searches parameters or edits strategies."
# the dashboard rule (tests/test_market_context.py): no shown text may say buy or sell followed by a ticker.
# Titles can come from outside sources (the scout), so the panel masks any such phrase.
TRADE_CALL = re.compile(r"\b(?i:buy|buys|buying|bought|sell|sells|selling|sold)\s+(?:(?i:the)\s+)?\$?[A-Z]{1,5}\b")


def masked(text):
    return TRADE_CALL.sub("[trade wording removed]", text or "")

HEADER = """# docs/backlog.yaml: the research queue (V2_PROMPT 8p, P20.1). Source of truth;
# docs/RESEARCH_BACKLOG.md is generated from it: python app/research_queue.py --render
# An item here is not approved. A queued item's declaration fields are frozen once it runs."""


# ------------------------------------------------------------- the file ---

def load(path=YAML_PATH):
    with open(path) as f:
        doc = yamlite.load(f.read())
    for it in doc.get("items") or []:
        for k in FIELDS:
            it.setdefault(k, [] if k in LISTS else None)
    return doc


def save(doc, path=YAML_PATH):
    out = dict(doc)
    out["items"] = [{k: it.get(k, [] if k in LISTS else None) for k in FIELDS} for it in doc["items"]]
    text = yamlite.dump(out, HEADER)
    with open(path + ".tmp", "w") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


def validate(doc):
    errs, seen = [], set()
    for it in doc.get("items") or []:
        i = it.get("id")
        if not i or i in seen:
            errs.append(f"missing or duplicate id {i!r}")
        seen.add(i)
        if it.get("edge_class") not in EDGE_CLASSES:
            errs.append(f"{i}: edge_class {it.get('edge_class')!r} not in {EDGE_CLASSES}")
        if it.get("status") not in STATUSES:
            errs.append(f"{i}: status {it.get('status')!r} not in {STATUSES}")
        if it.get("kind") not in KINDS:
            errs.append(f"{i}: kind {it.get('kind')!r} not in {KINDS}")
        for k in LISTS:
            if not isinstance(it.get(k), list):
                errs.append(f"{i}: {k} must be a list")
        if it.get("status") == "queued" and it.get("kind") == "event_study" and it.get("evaluator"):
            if not it.get("declared_hypotheses") or not isinstance(it.get("tests"), int) or not it.get("family"):
                errs.append(f"{i}: a queued event study needs declared_hypotheses, tests and family")
    return errs


def frozen_hash(it):
    blob = json.dumps({k: it.get(k) for k in FROZEN}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def family_sizes(items):
    """Frozen size for items that have run; otherwise the family's tests already
    run (done / gate_passed / failed / running) plus the item's own."""
    ran = {}
    for it in items:
        if it.get("status") in RAN and it.get("family") and isinstance(it.get("tests"), int):
            ran[it["family"]] = ran.get(it["family"], 0) + it["tests"]
    out = {}
    for it in items:
        if it.get("status") in RAN or it.get("status") == "declined":
            out[it["id"]] = it.get("bonferroni_family_size")
        elif it.get("family") and isinstance(it.get("tests"), int):
            out[it["id"]] = ran.get(it["family"], 0) + it["tests"]
        else:
            out[it["id"]] = None
    return out


def render_md(doc):
    items = doc["items"]
    status_txt = (lambda it: it.get("status_note") or it["status"])
    cell = (lambda s: (s or "").replace("|", "\\|").replace("\n", " "))
    parts = [doc["intro"].rstrip("\n"), "## Open candidates",
             "\n".join(["| id | idea | status | prior evidence / constraint |", "|---|---|---|---|"]
                       + [f"| {it['id']} | {cell(it['title'])} | {cell(status_txt(it))} | {cell(it.get('notes'))} |"
                          for it in items])]
    for it in items:
        if it.get("declaration"):
            parts.append(f"## {it.get('declaration_heading') or it['id'] + '. ' + it['title']}")
            parts.append(it["declaration"].rstrip("\n"))
    for sec in doc.get("appendix") or []:
        parts.append(f"## {sec['heading']}")
        parts.append(sec["body"].rstrip("\n"))
    return ("<!-- Generated from docs/backlog.yaml by app/research_queue.py --render. Edit the YAML, not this file. -->\n\n"
            + "\n\n".join(parts) + "\n")


def render(doc, path=MD_PATH):
    with open(path, "w") as f:
        f.write(render_md(doc))


# --------------------------------------------------------------- the db ---

def ensure_schema(conn):
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS research_queue (
        id TEXT PRIMARY KEY, pos INTEGER, title TEXT, source TEXT, edge_class TEXT, kind TEXT, status TEXT,
        queued_on TEXT, data_required TEXT, declared_hypotheses TEXT, horizons TEXT, instruments TEXT,
        tests INTEGER, family TEXT, family_size INTEGER, gate TEXT, evaluator TEXT, declaration TEXT,
        findings_ref TEXT, item_hash TEXT, synced_at TEXT);
    CREATE TABLE IF NOT EXISTS research_runs (
        run_id INTEGER PRIMARY KEY AUTOINCREMENT, item_id TEXT NOT NULL, item_hash TEXT NOT NULL UNIQUE,
        started_at TEXT, finished_at TEXT, outcome TEXT, n_tests INTEGER, family_size INTEGER, n_pass INTEGER,
        result_json TEXT, findings_draft TEXT, error TEXT, notified INTEGER DEFAULT 0, findings_ref TEXT);
    CREATE TABLE IF NOT EXISTS research_trials (
        item_id TEXT PRIMARY KEY, edge_class TEXT, n_tests INTEGER, family_size INTEGER, date TEXT);
    CREATE TABLE IF NOT EXISTS research_findings (
        ref TEXT PRIMARY KEY, pos INTEGER, line TEXT);
    CREATE TABLE IF NOT EXISTS research_scout (
        run_at TEXT PRIMARY KEY, status TEXT, cost_usd REAL, budget_usd REAL, n_returned INTEGER,
        n_written INTEGER, written TEXT, rejected TEXT, prompt_hash TEXT, note TEXT);
    """)
    conn.commit()


def _j(v):
    return json.dumps(v, ensure_ascii=False)


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def findings_index(text):
    """[(ref, line)] from FINDINGS headings, newest first as the file is."""
    out = []
    for m in re.finditer(r"^## (F\d+)\. (.+)$", text, re.M):
        out.append((m.group(1), m.group(2).strip()))
    return out


def next_f(text):
    return max((int(r[1:]) for r, _ in findings_index(text)), default=0) + 1


def insert_finding(text, entry):
    """New entry above the current newest (FINDINGS is newest first)."""
    m = re.search(r"^## F\d+\. ", text, re.M)
    return text[:m.start()] + entry.rstrip("\n") + "\n\n" + text[m.start():] if m else text + "\n" + entry


def sync(conn, doc, findings_text, log=print):
    """The claude-dev round trip. Returns (doc, findings_text); raises on a frozen-field edit."""
    ensure_schema(conn)
    items = {it["id"]: it for it in doc["items"]}
    # 1. pull the runner's finished runs back into the YAML, and their FINDINGS entries
    for run_id, item_id, outcome, draft, n_tests, fsize, ref in conn.execute(
            "SELECT run_id, item_id, outcome, findings_draft, n_tests, family_size, findings_ref FROM research_runs"
            " ORDER BY run_id").fetchall():
        it = items.get(item_id)
        if it is None:
            continue
        if ref is None and draft:
            ref = f"F{next_f(findings_text)}"
            findings_text = insert_finding(findings_text, draft.replace("## F?.", f"## {ref}.", 1))
            conn.execute("UPDATE research_runs SET findings_ref=? WHERE run_id=?", (ref, run_id))
            log(f"{item_id}: {outcome}, written up as {ref}")
        it["status"] = outcome or "running"          # a run still in progress stays running
        it["bonferroni_family_size"] = fsize
        if ref and ref not in it["result_findings_ref"]:
            it["result_findings_ref"].append(ref)
    # 2. frozen items must still hash to what the runner froze
    for qid, h, st in conn.execute("SELECT id, item_hash, status FROM research_queue").fetchall():
        it = items.get(qid)
        if st in RAN and h and it is not None and frozen_hash(it) != h:
            raise ValueError(f"{qid} has run ({st}); its declaration fields were edited after freezing. "
                             "Revert the edit; a changed hypothesis is a new item.")
    errs = validate(doc)
    if errs:
        raise ValueError("backlog.yaml: " + "; ".join(errs))
    # 3. push the queue
    sizes = family_sizes(doc["items"])
    at = _now()
    for pos, it in enumerate(doc["items"]):
        if it["status"] not in RAN:
            it["bonferroni_family_size"] = sizes[it["id"]]
        conn.execute("""INSERT INTO research_queue VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET pos=excluded.pos, title=excluded.title, source=excluded.source,
              edge_class=excluded.edge_class, kind=excluded.kind, status=excluded.status, queued_on=excluded.queued_on,
              data_required=excluded.data_required, declared_hypotheses=excluded.declared_hypotheses,
              horizons=excluded.horizons, instruments=excluded.instruments, tests=excluded.tests,
              family=excluded.family, family_size=excluded.family_size, gate=excluded.gate,
              evaluator=excluded.evaluator, declaration=excluded.declaration, findings_ref=excluded.findings_ref,
              item_hash=excluded.item_hash, synced_at=excluded.synced_at""",
                     (it["id"], pos, it["title"], it.get("source"), it["edge_class"], it["kind"], it["status"],
                      it.get("queued_on"), _j(it["data_required"]), _j(it["declared_hypotheses"]),
                      _j(it["horizons"]), _j(it["instruments"]), it.get("tests"), it.get("family"),
                      it["bonferroni_family_size"], it.get("gate"), it.get("evaluator"), it.get("declaration"),
                      ",".join(it["result_findings_ref"]), frozen_hash(it), at))
    gone = set(r[0] for r in conn.execute("SELECT id FROM research_queue")) - set(items)
    for g in gone:
        log(f"!! {g} is in research_queue but not in backlog.yaml; left in place (failures are never deleted)")
    # 4. the ledger: every item that has run, once, with its test count
    for it in doc["items"]:
        if it["status"] in ("done", "gate_passed") and isinstance(it.get("tests"), int):
            conn.execute("INSERT OR IGNORE INTO research_trials VALUES (?, ?, ?, ?, ?)",
                         (it["id"], it["edge_class"], it["tests"], it.get("bonferroni_family_size"),
                          it.get("queued_on") or at[:10]))
    # 5. FINDINGS one-liners for the panel
    conn.execute("DELETE FROM research_findings")
    conn.executemany("INSERT INTO research_findings VALUES (?, ?, ?)",
                     [(r, k, line) for k, (r, line) in enumerate(findings_index(findings_text))])
    conn.commit()
    return doc, findings_text


# ------------------------------------------------------------ the panel ---

def ceiling_multiple(n):
    """E[max] of n null Sharpe estimates, in units of their spread (BLdP eq. 12)."""
    return validation.expected_max_sharpe(n, 1.0)


def panel(conn):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='research_queue'").fetchone():
        return {"missing": "no research queue yet: run research_queue.py --sync in claude-dev", "footer": FOOTER}
    q = [dict(zip(("id", "title", "edge_class", "kind", "status", "tests", "family", "family_size", "findings_ref",
                   "evaluator", "queued_on"), r))
         for r in conn.execute("SELECT id, title, edge_class, kind, status, tests, family, family_size, findings_ref,"
                               " evaluator, queued_on FROM research_queue ORDER BY pos")]
    for x in q:
        x["title"] = masked(x["title"])
    by = {e: 0 for e in EDGE_CLASSES}
    for e, n in conn.execute("SELECT edge_class, SUM(n_tests) FROM research_trials GROUP BY edge_class"):
        by[e] = n or 0
    classes = [{"edge_class": e, "tested": n, "ceiling_sigma": round(ceiling_multiple(n), 2) if n > 1 else None}
               for e, n in by.items()]
    runs = [dict(zip(("item_id", "outcome", "finished_at", "n_tests", "n_pass", "family_size", "findings_ref"), r))
            for r in conn.execute("SELECT item_id, outcome, finished_at, n_tests, n_pass, family_size, findings_ref"
                                  " FROM research_runs ORDER BY run_id DESC LIMIT 10")]
    scout = conn.execute("SELECT run_at, status, cost_usd, budget_usd, n_written FROM research_scout"
                         " ORDER BY run_at DESC LIMIT 1").fetchone() if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE name='research_scout'").fetchone() else None
    return {
        "queue": q,
        "classes": classes,
        "tested_total": sum(by.values()),
        "findings": [{"ref": r, "line": masked(ln)} for r, ln in
                     conn.execute("SELECT ref, line FROM research_findings ORDER BY pos LIMIT 10")],
        "gate_passed": [x for x in q if x["status"] == "gate_passed"],
        "runs": runs,
        "scout": dict(zip(("run_at", "status", "cost_usd", "budget_usd", "n_written"), scout)) if scout else None,
        "ceiling_note": ("Each family search of N trials raises its own ceiling: the best of N null Sharpe estimates "
                         "is expected at E[max SR] = k × σ, where σ is the spread of that family's trial Sharpes "
                         "(BLdP eq. 12). Counts here are this queue's event-study tests; strategy trials are in A2's N."),
        "footer": FOOTER,
    }


# -------------------------------------------------------------------- cli ---

def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true")
    g.add_argument("--render", action="store_true")
    g.add_argument("--sync", action="store_true")
    ap.add_argument("--yaml", default=YAML_PATH)
    ap.add_argument("--md", default=MD_PATH)
    ap.add_argument("--findings", default=FINDINGS_PATH)
    ap.add_argument("--db", default=DB_PATH)
    a = ap.parse_args(argv)
    doc = load(a.yaml)
    if a.check:
        errs = validate(doc)
        print("\n".join(errs) or f"ok: {len(doc['items'])} items")
        return 1 if errs else 0
    if a.sync:
        with open(a.findings) as f:
            ftxt = f.read()
        conn = sqlite3.connect(a.db, timeout=60)
        doc, new = sync(conn, doc, ftxt)
        if new != ftxt:
            with open(a.findings, "w") as f:
                f.write(new)
        save(doc, a.yaml)
        print(f"synced {len(doc['items'])} items to research_queue")
    render(doc, a.md)
    print(f"wrote {a.md}")
    return 0


if __name__ == "__main__":
    sys.exit(main_cli())
