"""
Which code is each process running? (owner's request, 2026-12-15)

The collector runs the copy of app/ baked into its image; the dashboard's web
server imports app/ from the share once, at start. Both drift silently when
the share changes: a job module changed in git does nothing until the collector
is rebuilt, and a changed web.py (or a module it imports) does nothing until
the web container restarts. This module makes the drift visible.

  fingerprint   sha256 of every .py file under app/ (strategies/ included),
                keyed by its path relative to app/
  record        the collector stores its own fingerprint at start-up in
                code_versions (role 'collector')
  check         the web server compares (a) the collector's recorded files with
                the share's, ignoring files the collector never runs, and (b)
                the files it loaded at start with the share's now

No git needed: the Unraid host has none and the image holds no .git.

  python code_version.py        # print the share's fingerprint and the comparison
"""

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone

APP_DIR = os.path.dirname(os.path.abspath(__file__))
COLLECTOR_IGNORES = {"web.py"}           # in the image, never run by the collector


def fingerprint(app_dir=APP_DIR):
    """{relative path: sha256 hex} for every .py file under app_dir."""
    out = {}
    for root, dirs, files in os.walk(app_dir):
        dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", "static"))
        for f in sorted(files):
            if f.endswith(".py"):
                path = os.path.join(root, f)
                with open(path, "rb") as fh:
                    out[os.path.relpath(path, app_dir).replace(os.sep, "/")] = hashlib.sha256(fh.read()).hexdigest()
    return out


def code_hash(files):
    """12-hex digest of a fingerprint: one short id for 'this exact app/'.
    Neither container has the git history, so this stands in for a commit hash."""
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:12]


def ensure_table(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS code_versions (
        role TEXT PRIMARY KEY, recorded_at TEXT, files TEXT)""")
    conn.commit()


def record(conn, role="collector", app_dir=APP_DIR, now=None):
    ensure_table(conn)
    now = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute("INSERT OR REPLACE INTO code_versions VALUES (?, ?, ?)", (role, now, json.dumps(fingerprint(app_dir))))
    conn.commit()


def differ(old, new, ignore=()):
    """Sorted paths that changed, appeared or disappeared, ignoring some."""
    return sorted(p for p in set(old) | set(new) if p not in ignore and old.get(p) != new.get(p))


def check(conn, boot, app_dir=APP_DIR):
    """{'collector': {...}, 'web': {...}} for the dashboard; conn may be read-only."""
    share = fingerprint(app_dir)
    row = None
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='code_versions'").fetchone():
        row = conn.execute("SELECT recorded_at, files FROM code_versions WHERE role='collector'").fetchone()
    if row is None:
        coll = {"state": "unknown", "files": [],
                "text": "The collector has not reported which code it runs: it was built before this check existed. "
                        "Rebuild it once (docs/V2_INSTALL.md)."}
    else:
        files = differ(json.loads(row[1]), share, COLLECTOR_IGNORES)
        coll = {"state": "stale" if files else "current", "files": files, "since": row[0],
                "text": (f"The collector is running older code: {len(files)} file(s) on the share differ from its "
                         f"image (started {row[0]}). Its jobs run the old versions until it is rebuilt "
                         "(docs/V2_INSTALL.md).") if files else f"collector code matches the share (started {row[0]})"}
    files = differ(boot, share)
    web = {"state": "stale" if files else "current", "files": files,
           "text": (f"The dashboard server loaded older code: {len(files)} file(s) changed since it started. "
                    "Restart it: docker restart strategyforge-web") if files else "dashboard server code matches the share"}
    return {"collector": coll, "web": web}


if __name__ == "__main__":
    import main
    conn = sqlite3.connect(f"file:{main.DB_PATH}?mode=ro", uri=True)
    fp = fingerprint()
    print(f"{len(fp)} files under {APP_DIR}")
    print(json.dumps(check(conn, fp), indent=1))
