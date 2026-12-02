"""
P9.5 trade journal: the owner marks a row of a trade window as traded, and
closes it later. Display and record only: nothing here routes an order.

  trades_journal  id, ticker, window (position / swing), entry_date, entry_price,
                  size (optional), notes, exit_date, exit_price, status, created_at
  journal_status  trade_id, date, status (green / yellow / red), reasons (JSON):
                  one row per trade per scored close, kept as history

Daily status, by fixed rules, each reason with its triggering number:
  POSITION  yellow: 1 of P1-P5 fails at the latest filing, or price <= -15% from entry
            red:    2+ fail, or a year-on-year fiscal revenue decline, or price <= -25%
  SWING     yellow: close < 50-day average, or price <= -7%, or earnings within 10 days
            red:    close < 150-day average, or price <= -10%, or two consecutive weekly
                    closes below the 50-day average
Open trades show P&L %, drawdown from their peak close since entry, days held;
closed trades show P&L and SPY's return over the same dates.

Writes come from web.py's fenced connection (add, close) and from the daily
tracker job (status). CLI:
  python journal.py list
  python journal.py add AAPL swing --price 200 --notes "..."
  python journal.py close 3 --price 210
  python journal.py delete 3          # hide a mistaken entry (the row is kept)
  python journal.py restore 3
"""

import argparse
import json
import sqlite3
from datetime import date, datetime, timedelta, timezone

WINDOWS = ("position", "swing")
MAX_NOTES = 500


def ensure_tables(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS trades_journal (
        id INTEGER PRIMARY KEY, ticker TEXT NOT NULL,
        window TEXT NOT NULL CHECK (window IN ('position', 'swing')),
        entry_date TEXT NOT NULL, entry_price REAL NOT NULL CHECK (entry_price > 0), size REAL, notes TEXT,
        exit_date TEXT, exit_price REAL, status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
        created_at TEXT)""")
    if "deleted_at" not in {r[1] for r in conn.execute("PRAGMA table_info(trades_journal)")}:
        conn.execute("ALTER TABLE trades_journal ADD COLUMN deleted_at TEXT")    # a hidden mistake keeps its row
    conn.execute("""CREATE TABLE IF NOT EXISTS journal_status (
        trade_id INTEGER NOT NULL, date TEXT NOT NULL, status TEXT, reasons TEXT,
        PRIMARY KEY (trade_id, date))""")
    conn.commit()


def _day(s, field):
    try:
        d = date.fromisoformat(str(s))
    except ValueError:
        raise ValueError(f"{field} must be a date like 2026-11-30")
    if d > datetime.now(timezone.utc).date():
        raise ValueError(f"{field} is in the future")
    return d.isoformat()


def _price(x, field):
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be a number")
    if not v > 0 or v != v or v == float("inf"):
        raise ValueError(f"{field} must be above 0")
    return v


def add(conn, ticker, window, entry_price, entry_date=None, size=None, notes=None):
    """Validate and insert one open trade; returns its id. The ticker must be a
    name the tracker knows (watchlist.valid_ticker)."""
    import watchlist as WL
    t = WL.valid_ticker(conn, ticker)
    if not t:
        raise ValueError(f"{(ticker or '').upper() or 'an empty ticker'} is not an active US-listed symbol")
    if window not in WINDOWS:
        raise ValueError("window must be position or swing")
    if notes is not None and len(str(notes)) > MAX_NOTES:
        raise ValueError(f"notes longer than {MAX_NOTES} characters")
    size = None if size in (None, "") else _price(size, "size")
    ed = _day(entry_date or datetime.now(timezone.utc).date().isoformat(), "entry date")
    cur = conn.execute("INSERT INTO trades_journal (ticker, window, entry_date, entry_price, size, notes, status,"
                       " created_at) VALUES (?, ?, ?, ?, ?, ?, 'open', ?)",
                       (t, window, ed, _price(entry_price, "entry price"), size, notes,
                        datetime.now(timezone.utc).isoformat(timespec="seconds")))
    conn.commit()
    return cur.lastrowid


def delete(conn, trade_id):
    """Hide a trade entered by mistake: it leaves the journal panel, the daily
    status and every report, but its row stays (deleted_at set), so nothing is
    erased and it can be restored. Rows are never removed with SQL DELETE."""
    r = conn.execute("SELECT id FROM trades_journal WHERE id=? AND deleted_at IS NULL", (int(trade_id),)).fetchone()
    if not r:
        raise ValueError(f"no trade #{trade_id} to delete")
    conn.execute("UPDATE trades_journal SET deleted_at=? WHERE id=?",
                 (datetime.now(timezone.utc).isoformat(timespec="seconds"), int(trade_id)))
    conn.commit()
    return int(trade_id)


def restore(conn, trade_id):
    conn.execute("UPDATE trades_journal SET deleted_at=NULL WHERE id=?", (int(trade_id),))
    conn.commit()
    return int(trade_id)


def close(conn, trade_id, exit_price, exit_date=None):
    r = conn.execute("SELECT entry_date, status FROM trades_journal WHERE id=? AND deleted_at IS NULL",
                     (int(trade_id),)).fetchone()
    if not r:
        raise ValueError(f"no trade #{trade_id}")
    if r[1] != "open":
        raise ValueError(f"trade #{trade_id} is already closed")
    xd = _day(exit_date or datetime.now(timezone.utc).date().isoformat(), "exit date")
    if xd < r[0]:
        raise ValueError("exit date is before the entry date")
    conn.execute("UPDATE trades_journal SET exit_date=?, exit_price=?, status='closed' WHERE id=?",
                 (xd, _price(exit_price, "exit price"), int(trade_id)))
    conn.commit()
    return int(trade_id)


# ----------------------------------------------------------- measures ---

def closes_since(b, start):
    return [(d, c) for d, _, _, _, c, _ in b if d >= start]


def weekly_closes(b):
    """[(date, index)] of each ISO week's last trading day."""
    out = {}
    for i, x in enumerate(b):
        out[date.fromisoformat(x[0]).isocalendar()[:2]] = (x[0], i)
    return [out[k] for k in sorted(out)]


def measures(trade, b, spy):
    """P&L, drawdown from peak, days held; SPY over the same dates if closed."""
    entry = trade["entry_price"]
    path = closes_since(b, trade["entry_date"])
    end_price = trade["exit_price"] if trade["status"] == "closed" else (path[-1][1] if path else None)
    end_date = trade["exit_date"] if trade["status"] == "closed" else (path[-1][0] if path else trade["entry_date"])
    held = [c for d, c in path if d <= end_date]
    peak = max([entry] + held)
    last = end_price if end_price is not None else entry
    spy_ret = None
    if trade["status"] == "closed":
        s0 = [c for d, c in spy if d <= trade["entry_date"]]
        s1 = [c for d, c in spy if d <= trade["exit_date"]]
        spy_ret = s1[-1] / s0[-1] - 1 if s0 and s1 else None
    return {"pnl_pct": last / entry - 1, "dd_from_peak": last / peak - 1, "last_price": last,
            "days_held": (date.fromisoformat(end_date) - date.fromisoformat(trade["entry_date"])).days,
            "spy_pct": spy_ret}


def status(trade, m, score, b, fund_revs=None):
    """(status, reasons) by the fixed rules; reasons carry the triggering numbers."""
    pnl = m["pnl_pct"]
    yellow, red = [], []
    if trade["window"] == "position":
        failed = (score or {}).get("failed") or []
        if len(failed) >= 2:
            red.append(f"{len(failed)} criteria fail at the latest filing ({', '.join(failed)})")
        elif len(failed) == 1:
            yellow.append(f"criterion {failed[0]} fails at the latest filing")
        if fund_revs and len(fund_revs) >= 2 and fund_revs[-1] < fund_revs[-2]:
            red.append(f"fiscal revenue fell year on year ({fund_revs[-2]:,.0f} to {fund_revs[-1]:,.0f})")
        if pnl <= -0.25:
            red.append(f"price {pnl:+.1%} from entry (red at -25%)")
        elif pnl <= -0.15:
            yellow.append(f"price {pnl:+.1%} from entry (yellow at -15%)")
    else:
        import trade_windows as TW
        i = len(b) - 1
        c = b[i][4] if b else None
        s50 = TW.sma([x[4] for x in b], i, 50) if b else None
        s150 = TW.sma([x[4] for x in b], i, 150) if b else None
        if c is not None and s150 is not None and c < s150:
            red.append(f"close {c:.2f} below the 150-day average {s150:.2f}")
        elif c is not None and s50 is not None and c < s50:
            yellow.append(f"close {c:.2f} below the 50-day average {s50:.2f}")
        if pnl <= -0.10:
            red.append(f"price {pnl:+.1%} from entry (red at -10%)")
        elif pnl <= -0.07:
            yellow.append(f"price {pnl:+.1%} from entry (yellow at -7%)")
        wk = [w for w in weekly_closes(b) if w[0] >= trade["entry_date"]][-3:-1] if b else []
        closes = [x[4] for x in b]
        below = [(d, closes[k], TW.sma(closes, k, 50)) for d, k in wk]
        if len(below) == 2 and all(s is not None and cc < s for _, cc, s in below):
            red.append("two consecutive weekly closes below the 50-day average ("
                       + "; ".join(f"{d}: {cc:.2f} < {s:.2f}" for d, cc, s in below) + ")")
        if ((score or {}).get("earnings") or {}).get("flag"):
            yellow.append(f"earnings estimated within 10 days (filed {score['earnings']['basis']} last year)")
    st = "red" if red else ("yellow" if yellow else "green")
    return st, red + yellow


def latest_score(conn, ticker, window):
    r = conn.execute("SELECT score_json FROM tw_scores WHERE ticker=? AND window=? ORDER BY as_of DESC LIMIT 1",
                     (ticker, window)).fetchone()
    return json.loads(r[0]) if r else None


def trades(conn, include_closed=True, include_deleted=False):
    """Journal rows, oldest first; deleted (hidden) rows only if asked for.
    Works on a read-only connection and on a table from before deleted_at."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='trades_journal'").fetchone():
        return []
    have = {r[1] for r in conn.execute("PRAGMA table_info(trades_journal)")}
    cols = ("id", "ticker", "window", "entry_date", "entry_price", "size", "notes", "exit_date", "exit_price",
            "status", "created_at")
    where = []
    if not include_closed:
        where.append("status='open'")
    if "deleted_at" in have and not include_deleted:
        where.append("deleted_at IS NULL")
    q = "SELECT " + ", ".join(cols) + " FROM trades_journal" + (" WHERE " + " AND ".join(where) if where else "")
    return [dict(zip(cols, r)) for r in conn.execute(q + " ORDER BY id")]


def update(conn, log=print):
    """Daily: today's status for every open trade (compute first, then write)."""
    import trade_windows as TW
    ensure_tables(conn)
    spy = [(x[0], x[4]) for x in TW.bars(conn, "SPY")]
    rows = []
    for t in trades(conn, include_closed=False):
        b = TW.bars(conn, t["ticker"])
        if not b:
            continue
        m = measures(t, b, spy)
        sc = latest_score(conn, t["ticker"], t["window"])
        revs = (sc or {}).get("revs")
        st, reasons = status(t, m, sc, b, revs)
        rows.append((t["id"], b[-1][0], st, json.dumps(reasons)))
    conn.executemany("INSERT OR REPLACE INTO journal_status VALUES (?, ?, ?, ?)", rows)
    conn.commit()
    log(f"journal: {len(rows)} open trades given a status")
    return rows


def panel(conn):
    """Open and closed trades with measures, latest status and its history."""
    import trade_windows as TW
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='trades_journal'").fetchone():
        return []
    spy = [(x[0], x[4]) for x in TW.bars(conn, "SPY")]
    out = []
    for t in trades(conn):
        b = TW.bars(conn, t["ticker"])
        m = measures(t, b, spy) if b else {}
        hist = [{"date": d, "status": s, "reasons": json.loads(r or "[]")} for d, s, r in conn.execute(
            "SELECT date, status, reasons FROM journal_status WHERE trade_id=? ORDER BY date", (t["id"],))]
        out.append({**t, **m, "status_now": hist[-1] if hist else None, "status_history": hist[-30:]})
    return out


def main_cli(argv=None):
    import main
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    a = sub.add_parser("add")
    a.add_argument("ticker")
    a.add_argument("window", choices=WINDOWS)
    a.add_argument("--price", required=True)
    a.add_argument("--date")
    a.add_argument("--size")
    a.add_argument("--notes")
    c = sub.add_parser("close")
    c.add_argument("id", type=int)
    c.add_argument("--price", required=True)
    c.add_argument("--date")
    for name in ("delete", "restore"):
        sub.add_parser(name).add_argument("id", type=int)
    args = ap.parse_args(argv)
    conn = sqlite3.connect(main.DB_PATH, timeout=main.DB_TIMEOUT_S)
    ensure_tables(conn)
    if args.cmd == "add":
        print(f"trade #{add(conn, args.ticker, args.window, args.price, args.date, args.size, args.notes)} recorded")
    elif args.cmd == "close":
        print(f"trade #{close(conn, args.id, args.price, args.date)} closed")
    elif args.cmd == "delete":
        print(f"trade #{delete(conn, args.id)} hidden from the journal (row kept; 'restore' brings it back)")
    elif args.cmd == "restore":
        print(f"trade #{restore(conn, args.id)} restored")
    for t in trades(conn):
        print(t)
    return 0


if __name__ == "__main__":
    raise SystemExit(main_cli())
