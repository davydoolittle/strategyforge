"""
Read-only dashboard API (P7.1). Standard library only (http.server), like the
rest of the repo, so it runs in plain python:3.12-slim with no image to build.

  python web.py                       # 0.0.0.0:8091, FORGE_DB read-only
  WEB_PORT=8092 python web.py

Endpoints (GET, every one on a SQLite mode=ro connection; the only writes are
POST/DELETE /api/watchlist, below, on a connection fenced to that table):
  /api/strategies                     lineage rows + latest verdict + promotions
  /api/candidates?tf=&passed=&pair=&family=&reported=&limit=
                                      candidates with their latest adversary
                                      numbers (DSR, walk-forward, plateau)
  /api/reports/{id}[?equity=1]        one adversarial report; equity=1 re-runs
                                      the candidate on its pinned windows for
                                      the equity and drawdown curve
  /api/health                         decay-monitor rows, oldest first
  /api/paper/{strategy_id}            reconciliation, positions, daily summary
  /api/jobs                           scheduled collector jobs: last run,
                                      exit, next due, overdue; plus the
                                      newest crypto candle as a heartbeat
  /api/patterns                       pattern ledger (F18): history, not advice
  /api/context                        market context (P7.6): indicators, regime tag,
                                      sizing line; context only, never an entry signal
  /explain.json                       plain-language notes for the context panel (static)
  /api/insider                        insider clusters and large open-market
                                      buys, last 90 days: UNTESTED, no prediction
  /api/tracker                        the Tracker panel: watchlist names with prices,
                                      ratios, percentiles and who added them
  /api/watchlist                      the tracker's watchlist (all rows, with status)
  POST /api/watchlist {"ticker","notes"}   add a user row (token; the ticker must be
                                      an equity instrument)
  DELETE /api/watchlist/<ticker>      mark the user's row removed (kept as history)
  /api/windows                        the POSITION and SWING trade windows, near-misses,
                                      trend arrows and paper baskets (trade_windows.py)
  /api/journal                        the trade journal with measures and status history
  POST /api/journal {"ticker","window","entry_price","entry_date","size","notes"}
                                      mark a trade (entry price defaults to the last close)
  POST /api/journal/<id>/close {"exit_price","exit_date"}   close it
  POST /api/journal/<id>/delete       hide a mistaken entry (an UPDATE setting
                                      deleted_at; the fence still refuses SQL DELETE)
                                      Both write through connect_watchlist(): an
                                      authorizer-fenced connection that can only
                                      insert into and update `watchlist`.
  /api/autopsy                        forward-trade autopsy of #3214 and #4027,
                                      descriptive only (autopsy.py)
  /api/codecheck                      is the collector (or this server) running older code than the
                                      share? (code_version.py)
  /api/crash                          crash-risk gauges, composite and alarm table (crash_risk.py,
                                      P7.11; context only)
  /api/trend                          Bull / Flat / Bear per market (market_trend.py),
                                      one fixed 200-day rule; context only
  /api/candles/{strategy_id}?days=30  P4.6: hourly candles of a forward test's pair with its
                                      paper entry/exit markers and logged engine signals
  /api/status                         P7.9 status strip: collector heartbeat, candles, live signals,
                                      davesbridge health (cached 60 s), equities, this server
  /api/playbox                        P17 playbox: versions, forward marks, purges, trial count
                                      (playbox.py; exploration, not evidence)
  /api/journeys?list=swing&kind=&ticker=
                                      P17.3 list journeys: stints, ride, run-ups, base rates
                                      (list_journeys.py; descriptive, not advice)
  /api/screen                         momentum screen (screen.json next to
                                      forge.db, written by screen.py weekly)
  /                                   the dashboard (static/index.html, P7.2)

Auth (P7.3): every /api/ request needs "Authorization: Bearer $WEB_TOKEN"
(constant-time compare; 401 otherwise). web.py will not start without a
WEB_TOKEN of at least 16 characters. The page at / carries no data and is
served without a token; it asks for the token on the first 401 and keeps it
in that browser's localStorage. LAN only: no Cloudflare route, no router
port forward; remote access is Tailscale.
"""

import hmac
import json
import math
import os
import re
import sqlite3
import sys
import threading
import time
import traceback
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import engine
import insider_feed as IF
import main
import market_context as MC
import market_trend as MT
import code_version as CV
WEB_BOOT = CV.fingerprint()            # the code this server loaded; compared with the share on each check
WEB_STARTED = time.time()
WEB_HASH = CV.code_hash(WEB_BOOT)
import system_status as SS
BRIDGE_CACHE, BRIDGE_LOCK = {}, threading.Lock()
import crash_risk as CR
import autopsy as AU
import playbox as PB
import research_queue as RQ
import list_journeys as LJ
import windows as W

PORT = int(os.environ.get("WEB_PORT", "8091"))
MIN_TOKEN_LEN = 16
BIND = os.environ.get("WEB_BIND", "0.0.0.0")
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; "
       "style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; "
       "frame-ancestors 'none'")
DEFAULT_LIMIT = 1000
MAX_LIMIT = 10000


class HttpError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status = status


WRITE_TABLES = {"watchlist", "trades_journal"}
READ_TABLES = {"watchlist", "trades_journal", "instruments", "tradable_assets", "sqlite_master"}
MAX_BODY = 4096


def _watchlist_only(action, arg1, arg2, dbname, source):
    """sqlite3 authorizer for the one writable connection: read the watchlist,
    the journal, instruments and the tradable list; insert into and update
    watchlist and trades_journal; nothing else (no DELETE: rows are never
    deleted; no CREATE, DROP, ALTER, PRAGMA or ATTACH)."""
    if action == sqlite3.SQLITE_READ:
        return sqlite3.SQLITE_OK if arg1 in READ_TABLES else sqlite3.SQLITE_DENY
    if action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE):
        return sqlite3.SQLITE_OK if arg1 in WRITE_TABLES else sqlite3.SQLITE_DENY
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_FUNCTION):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def connect_watchlist(db_path=None):
    """The only read-write connection web.py opens: fenced to the watchlist
    table by an authorizer. Every other route uses connect() (mode=ro)."""
    path = db_path or main.DB_PATH
    if not os.path.exists(path):
        raise HttpError(503, f"database not found: {path}")
    conn = sqlite3.connect(path, timeout=main.DB_TIMEOUT_S, check_same_thread=False)
    conn.set_authorizer(_watchlist_only)
    return conn


TRACKER_FOOTER = "Facts and traditional readings, not recommendations. Nothing here is a validated signal."
TRACKER_RATIOS = ("pe", "ps", "pb", "ev_ebitda", "gross_margin", "operating_margin", "net_margin", "roe", "roa",
                  "debt_to_equity", "net_debt_ebitda", "interest_coverage", "current_ratio", "fcf_yield",
                  "revenue_growth_3y", "eps_growth_3y", "share_change_1y", "altman_z")


def _changes(conn, symbol):
    rows = conn.execute("SELECT ts, close FROM candles WHERE pair=? AND session='us_equity' AND close > 0"
                        " ORDER BY ts DESC LIMIT 253", (symbol,)).fetchall()
    if not rows:
        return {"price": None, "as_of": None}
    c = [r[1] for r in rows]

    def chg(n):
        return c[0] / c[n] - 1 if len(c) > n else None
    from datetime import datetime as _dt, timezone as _tz
    return {"price": c[0], "as_of": _dt.fromtimestamp(rows[0][0], _tz.utc).date().isoformat(),
            "chg_1d": chg(1), "chg_1m": chg(21), "chg_12m": chg(252)}


def _asset_name(conn, t):
    if not has_table(conn, "tradable_assets"):
        return None
    r = conn.execute("SELECT name FROM tradable_assets WHERE symbol=?", (t,)).fetchone()
    return r[0] if r else None


def tracker_panel(conn):
    """One row per ticker on the watchlist (active rows), with price changes,
    the key ratios and their percentiles, and who added it and why."""
    import fundamentals as FU
    import screens as SN
    out = {"footer": TRACKER_FOOTER, "screens": SN.SCREENS, "not_available": FU.NOT_AVAILABLE, "rows": []}
    if not has_table(conn, "watchlist"):
        out["missing"] = "no watchlist yet: the tracker job or watchlist.py creates it"
        return out
    import watchlist as WL
    metrics = FU.latest_metrics(conn)
    by = {}
    for r in WL.rows(conn):
        by.setdefault(r["ticker"], []).append({"added_by": r["added_by"], "added_on": r["added_on"],
                                               "trigger_values": r["trigger_values"], "notes": r["notes"]})
    for t in sorted(by):
        m = metrics.get(t, {})
        out["rows"].append({"ticker": t, "name": m.get("name") or _asset_name(conn, t), "sector": m.get("sic_desc"),
                            "sp100_member": m.get("sp100_member", True) if m else None,
                            "sector_peers": m.get("sector_peers"), **_changes(conn, t),
                            "ratios": {k: {"value": m.get(k), "pct_sp100": (m.get("pct_all") or {}).get(k),
                                           "pct_sector": (m.get("pct_sector") or {}).get(k)} for k in TRACKER_RATIOS},
                            "piotroski_f": m.get("piotroski_f"), "facts_through": m.get("facts_through"),
                            "note": m.get("note"), "added": by[t],
                            "pending": None if _changes(conn, t)["price"] is not None else
                            "just added: prices and financials arrive within the hour"})
    return out


def company_names(conn, tickers):
    """{ticker: name}: today's S&P 100 list first (the name the Tracker shows),
    then the SEC's registered name, then Alpaca's listing name."""
    out = {}
    for table, col in (("sp100_members", "symbol"), ("fund_companies", "symbol"), ("tradable_assets", "symbol")):
        if not has_table(conn, table):
            continue
        for t in tickers:
            if t not in out:
                r = conn.execute(f"SELECT name FROM {table} WHERE {col}=?", (t,)).fetchone()
                if r and r[0]:
                    out[t] = r[0]
    return out


WINDOWS_FOOTER = ("Screens rank by stated rules; nothing here is a validated signal. "
                  "Baskets and marked trades are the forward record.")


def windows_panel(conn):
    """Both trade windows at the latest scored close, with their paper baskets."""
    import trade_windows as TW
    out = {"footer": WINDOWS_FOOTER, "rule_text": TW.RULE_TEXT, "windows": {}}
    if not has_table(conn, "tw_scores"):
        out["missing"] = "no trade-window scores yet: the tracker job writes them"
        return out
    as_of = conn.execute("SELECT MAX(as_of) FROM tw_scores").fetchone()[0]
    for w in ("position", "swing"):
        rows = [json.loads(j) for (j,) in conn.execute("SELECT score_json FROM tw_scores WHERE as_of=? AND window=?",
                                                       (as_of, w))]
        listed = sorted((r for r in rows if r.get("rank")), key=lambda r: r["rank"])
        near = sorted((r for r in rows if r.get("near_miss")), key=lambda r: r["ticker"])
        grey = sorted((r for r in rows if not r.get("eligible") and r.get("last_filed")), key=lambda r: r["ticker"])
        basket = None
        if has_table(conn, "tw_basket_nav"):
            navs = conn.execute("SELECT date, nav, spy_nav FROM tw_basket_nav WHERE window=? ORDER BY date", (w,)).fetchall()
            periods = conn.execute("SELECT ticker, start, end, ret FROM tw_basket_periods WHERE window=?", (w,)).fetchall()
            rebals = conn.execute("SELECT date, list_as_of, tickers, turnover FROM tw_basket_rebal WHERE window=? ORDER BY date",
                                  (w,)).fetchall()
            st = TW.basket_stats([(d, n, sp, []) for d, n, sp in navs], periods, [(d, a, json.loads(t), tv) for d, a, t, tv in rebals])
            if st:
                basket = {**st, "label": TW.BASKET_LABEL.format(inception=st["inception"]),
                          "curve": [{"date": d, "nav": n, "spy": sp} for d, n, sp in navs],
                          "holdings": json.loads(rebals[-1][2]) if rebals else []}
        names = company_names(conn, [r["ticker"] for r in listed + near + grey])
        for r in listed + near + grey:
            r["name"] = names.get(r["ticker"])
        out["windows"][w] = {"as_of": as_of, "listed": listed, "near_misses": near, "grey": grey,
                             "sector_warning": TW.sector_warning(rows, w), "basket": basket}
    return out


def journal_panel(conn):
    import journal as JN
    trades = JN.panel(conn)
    names = company_names(conn, [t["ticker"] for t in trades])
    for t in trades:
        t["name"] = names.get(t["ticker"])
    return {"trades": trades}


def last_close(db_path, ticker):
    """The latest close, read on a mode=ro connection (the fenced one cannot read candles)."""
    c = connect(db_path)
    try:
        r = c.execute("SELECT close FROM candles WHERE pair=? AND session='us_equity' ORDER BY ts DESC LIMIT 1",
                      ((ticker or "").strip().upper(),)).fetchone()
        return r[0] if r else None
    finally:
        c.close()


def watchlist_rows(conn):
    import watchlist as WL
    if not has_table(conn, "watchlist"):
        return {"rows": [], "missing": "no watchlist yet: the tracker job or watchlist.py creates it"}
    return {"rows": WL.rows(conn, include_inactive=True)}


def connect(db_path=None):
    """Read-only connection: a write raises sqlite3.OperationalError."""
    path = db_path or main.DB_PATH
    if not os.path.exists(path):
        raise HttpError(503, f"database not found: {path}")
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=main.DB_TIMEOUT_S,
                           check_same_thread=False)


def clean(x):
    """JSON-safe: inf / nan -> None (an infinite PF has no JSON spelling)."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    return x


def rows(conn, sql, args=()):
    cur = conn.execute(sql, args)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def has_table(conn, name):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                        (name,)).fetchone() is not None


# ---------------------------------------------------------------- queries ---

def report_summary(report_json):
    """The numbers the candidate table sorts on, from one report's JSON."""
    try:
        r = json.loads(report_json)
    except (TypeError, ValueError):
        return {}
    a = r.get("attacks", {})
    return {"dsr": a.get("A2", {}).get("dsr_pair_tf"),
            "sharpe_per_trade": a.get("A2", {}).get("sharpe_per_trade"),
            "wf_consistency": a.get("A3", {}).get("consistency"),
            "plateau": a.get("A4", {}).get("plateau_score"),
            "mc_dd_p95_pct": a.get("A8", {}).get("dd_p95_pct_of_capital")}


def latest_reports(conn):
    """candidate_id -> its newest adversarial report row."""
    if not has_table(conn, "adversarial_reports"):
        return {}
    out = {}
    for r in rows(conn, "SELECT id, candidate_id, run_at, verdict, hard_fails, soft_fails,"
                        " report_json FROM adversarial_reports ORDER BY id"):
        out[r["candidate_id"]] = r
    return out


def strategies(conn):
    if not has_table(conn, "strategies"):
        return []
    reps = latest_reports(conn)
    promos = {}
    if has_table(conn, "promotions"):
        for p in rows(conn, "SELECT * FROM promotions ORDER BY id"):
            promos.setdefault(p["strategy_id"], []).append(p)
    out = []
    fwd = forward_counts(conn)
    cols = {r["name"] for r in rows(conn, "PRAGMA table_info(strategies)")}
    ft = "forward_test" if "forward_test" in cols else "0 AS forward_test"
    for s in rows(conn, "SELECT id, name, created_at, parent_id, candidate_id, pair, tf, family,"
                        f" dna, status, note, {ft} FROM strategies ORDER BY id"):
        s["forward_test"] = bool(s["forward_test"])
        s["n_forward"], s["forward_day"] = fwd.get(s["id"], (None, None))
        rep = reps.get(s["candidate_id"])
        s["report_id"] = rep["id"] if rep else None
        s["verdict"] = rep["verdict"] if rep else None
        s["promotions"] = promos.get(s["id"], [])
        out.append(s)
    return out


def _flag(qs, name):
    v = qs.get(name)
    if v is None:
        return None
    if v in ("1", "true", "yes"):
        return 1
    if v in ("0", "false", "no"):
        return 0
    raise HttpError(400, f"{name} must be 0/1, got {v!r}")


def candidates(conn, qs):
    where, args = [], []
    for col in ("tf", "pair", "family"):
        if qs.get(col):
            where.append(f"{col}=?")
            args.append(qs[col])
    passed = _flag(qs, "passed")
    if passed is not None:
        where.append("passed=?")
        args.append(passed)
    try:
        limit = min(MAX_LIMIT, int(qs.get("limit", DEFAULT_LIMIT)))
    except ValueError:
        raise HttpError(400, "limit must be an integer") from None
    reps = latest_reports(conn)
    reported = _flag(qs, "reported")
    if reported == 1:
        if not reps:
            return []
        where.append(f"id IN ({','.join('?' * len(reps))})")
        args.extend(reps)
    sql = ("SELECT id, run_at, pair, tf, family, seed, trial, passed, is_trades, is_pf, is_net,"
           " is_sharpe, oos_trades, oos_pf, oos_net, oos_dd, oos_sharpe, is_start, split_ts, oos_end"
           " FROM candidates" + (" WHERE " + " AND ".join(where) if where else ""))
    out = rows(conn, sql, args)
    for c in out:
        rep = reps.get(c["id"])
        c["report_id"] = rep["id"] if rep else None
        c["verdict"] = rep["verdict"] if rep else None
        c.update(report_summary(rep["report_json"]) if rep else
                 {"dsr": None, "sharpe_per_trade": None, "wf_consistency": None, "plateau": None,
                  "mc_dd_p95_pct": None})
    if reported == 0:
        out = [c for c in out if c["report_id"] is None]
    # reported first (newest report), then by OOS profit factor
    out.sort(key=lambda c: (c["report_id"] is None, -(c["report_id"] or 0),
                            -(c["oos_pf"] if c["oos_pf"] is not None and math.isfinite(c["oos_pf"]) else 0)))
    return out[:limit]


def report(conn, rid, with_equity=False, db_path=None):
    if not has_table(conn, "adversarial_reports"):
        raise HttpError(404, "no adversarial_reports table")
    r = rows(conn, "SELECT id, run_at, candidate_id, pair, tf, verdict, hard_fails, soft_fails,"
                   " report_json FROM adversarial_reports WHERE id=?", (rid,))
    if not r:
        raise HttpError(404, f"report {rid} not found")
    r = r[0]
    r["report"] = json.loads(r.pop("report_json"))
    # the columns hold counts; the attack codes are in the report itself
    for k in ("hard_fails", "soft_fails"):
        r[f"n_{k}"] = r[k]
        r[k] = r["report"].get(k, [])
    if with_equity:
        r["equity"] = equity_for_candidate(db_path or main.DB_PATH, r["candidate_id"])
    return r


def equity_curve(trades, capital, start_ts):
    """Closed-trade equity and drawdown (% off the running peak), one point
    per trade exit plus the start."""
    eq, peak = float(capital), float(capital)
    pts = [{"ts": start_ts, "equity": eq, "dd_pct": 0.0}]
    for t in sorted(trades, key=lambda t: t["exit_ts"]):
        eq += t["pnl"]
        peak = max(peak, eq)
        pts.append({"ts": t["exit_ts"], "equity": eq,
                    "dd_pct": 100 * (eq / peak - 1) if peak > 0 else 0.0})
    return pts


_equity_lock = threading.Lock()


@lru_cache(maxsize=64)
def _equity_cached(db_path, cid):
    conn = connect(db_path)
    try:
        row = conn.execute("SELECT pair, tf, params_json FROM candidates WHERE id=?",
                           (cid,)).fetchone()
        if not row:
            raise HttpError(404, f"candidate {cid} not found")
        pair, tf, pj = row
        tf_s = W.tf_seconds(tf)
        try:
            is_start, split, end = W.for_candidate(conn, cid)
        except SystemExit as e:
            raise HttpError(409, str(e)) from None
        cfg = W.pin_cfg(json.loads(pj), is_start, tf_s)
        full = engine.backtest(conn, pair, cfg, is_start, end, tf_s)
        return {"pair": pair, "tf": tf, "is_start": is_start, "split": split, "end": end,
                "split_ts": W._ts(split), "n_trades": full["n_trades"], "net": full["net"],
                "points": equity_curve(full["trades"], cfg["initial_capital"], W._ts(is_start))}
    finally:
        conn.close()


def equity_for_candidate(db_path, cid):
    """Pinned windows (P2.1) make the curve deterministic: candles added
    later are outside them, so a computed curve is cached for good."""
    with _equity_lock:
        return _equity_cached(db_path, cid)


def forward_counts(conn):
    """strategy_id -> (forward trades, day measured) from health.py's latest
    row: the trades since the validation window that the forward test counts."""
    if not has_table(conn, "health"):
        return {}
    return {r["strategy_id"]: (r["n_forward"], r["day"]) for r in rows(
        conn, "SELECT h.strategy_id, h.n_forward, h.day FROM health h JOIN"
              " (SELECT strategy_id, MAX(day) AS day FROM health GROUP BY strategy_id) m"
              " ON m.strategy_id=h.strategy_id AND m.day=h.day")}


JOB_GRACE_S = 2 * 3600      # a job is overdue this long after it was due
HEARTBEAT_STALE_S = 3 * 3600


def next_due(spec, last_run):
    """When the collector will next start a job: an interval after its last
    start, or the first weekly slot after it. None if it never ran (it is due
    at once) or the schedule is unreadable."""
    try:
        iv, weekly = main.parse_schedule(spec)
    except (ValueError, TypeError):
        return None
    if last_run is None:
        return None
    if weekly == main.AFTER_CANDLES:          # chained to the hourly candle top-up
        return last_run + iv + main.CANDLE_SETTLE_S
    if weekly is None:
        return last_run + iv
    return main.last_weekly_slot(last_run, weekly) + iv


def jobs(conn, now=None):
    now = time.time() if now is None else now
    out = {"now": int(now), "jobs": [], "heartbeat": None}
    if has_table(conn, "jobs"):
        for j in rows(conn, "SELECT name, cron_like_interval AS schedule, command, enabled, last_run,"
                            " last_exit, last_duration_s, last_error FROM jobs ORDER BY name"):
            if j["name"] in main.RETIRED_JOBS:       # the row stays as the record, not on the panel
                continue
            j["next_due"] = due = next_due(j["schedule"], j["last_run"])
            j["overdue"] = bool(j["enabled"]) and (due is None or now > due + JOB_GRACE_S)
            j["failed"] = j["last_exit"] not in (None, 0)
            if j["last_error"]:
                j["last_error"] = j["last_error"][-300:]
            out["jobs"].append(j)
    if has_table(conn, "candles"):
        last = [r["ts"] for r in (rows(conn, "SELECT MAX(ts) AS ts FROM candles WHERE pair=?", (p,))[0]
                                  for p in main.PAIRS) if r["ts"] is not None]
        if last:
            ts = max(last)
            out["heartbeat"] = {"last_candle_ts": ts, "stale": now - ts > HEARTBEAT_STALE_S}
    return out


PATTERN_ORDER = ("SUPPORTED", "SUGGESTIVE", "OPPOSITE", "NOT SUPPORTED", "TOO FEW")


def patterns(conn):
    if not has_table(conn, "pattern_results"):
        return []
    out = rows(conn, "SELECT pid, family, claim, asset, h, sign, status, n, n_base, mean_on, mean_base,"
                     " hit_on, hit_base, p, first_half, second_half, active, last_on, run_at"
                     " FROM pattern_results")
    rank = {s: i for i, s in enumerate(PATTERN_ORDER)}
    out.sort(key=lambda r: (rank.get(r["status"], len(rank)), r["p"] if r["p"] is not None else 2, r["pid"]))
    return out


INSIDER_DAYS = 90
INSIDER_MAX_BUYS = 50


def insider(conn, today=None):
    today = today or datetime.now(timezone.utc).date()
    since = (today - timedelta(days=INSIDER_DAYS)).isoformat()
    out = {"tag": IF.TAG, "days": INSIDER_DAYS, "min_buy_usd": IF.MIN_BUY_USD,
           "crypto_linked": sorted(IF.CRYPTO_LINKED), "clusters": [], "buys": [], "last_filing": None}
    if has_table(conn, "insider_clusters"):
        out["clusters"] = rows(conn, "SELECT ticker, window_start, window_end, insider_count, buyers,"
                                     " buy_count, total_value FROM insider_clusters WHERE window_end>=?"
                                     " ORDER BY window_end DESC, total_value DESC", (since,))
    if has_table(conn, "insider_txns"):
        out["buys"] = rows(conn, "SELECT ticker, owner_name, owner_title, txn_date, filing_date, shares,"
                                 " price, value FROM insider_txns WHERE code=? AND value>=?"
                                 " AND COALESCE(filing_date, txn_date)>=?"
                                 " ORDER BY COALESCE(filing_date, txn_date) DESC, value DESC LIMIT ?",
                           (IF.BUY_CODE, IF.MIN_BUY_USD, since, INSIDER_MAX_BUYS))
        out["last_filing"] = conn.execute("SELECT MAX(filing_date) FROM insider_txns").fetchone()[0]
    return out


_autopsy_cache = {}


def autopsy_cached(conn):
    """The forward-trade autopsy re-runs two backtests; cache it until a new
    candle arrives for either pair."""
    key = conn.execute("SELECT MAX(ts) FROM candles WHERE pair IN ('ETH-USD', 'BTC-USD')").fetchone()[0]
    if key not in _autopsy_cache:
        _autopsy_cache.clear()
        _autopsy_cache[key] = AU.panel(conn)
    return _autopsy_cache[key]


def health(conn):
    if not has_table(conn, "health"):
        return []
    return rows(conn, "SELECT h.*, s.name FROM health h LEFT JOIN strategies s ON s.id=h.strategy_id"
                      " ORDER BY h.strategy_id, h.day")


def paper(conn, sid):
    out = {"strategy_id": sid, "reconciliation": [], "positions": [], "summary": []}
    for key, table, order in (("reconciliation", "paper_trades", "bar_ts, id"),
                              ("positions", "paper_positions", "bar_ts, id"),
                              ("summary", "paper_summary", "day")):
        if has_table(conn, table):
            out[key] = rows(conn, f"SELECT * FROM {table} WHERE strategy_id=? ORDER BY {order}", (sid,))
    return out


CANDLE_DAYS, MAX_CANDLE_DAYS = 30, 180


def candles_panel(conn, sid, qs):
    """P4.6: one forward-test strategy's hourly candles from forge.db with its
    paper entry/exit markers (paper_positions) and the engine signals logged
    by live_signals.py. Context for the eye only: nothing here trades."""
    try:
        days = min(MAX_CANDLE_DAYS, max(1, int(qs.get("days", CANDLE_DAYS))))
    except ValueError:
        raise HttpError(400, "days must be an integer") from None
    if not has_table(conn, "strategies"):
        raise HttpError(404, "no strategies")
    st = rows(conn, "SELECT id, name, pair, tf FROM strategies WHERE id=?", (sid,))
    if not st:
        raise HttpError(404, f"no strategy {sid}")
    s = st[0]
    newest = rows(conn, "SELECT MAX(ts) AS ts FROM candles WHERE pair=?", (s["pair"],))[0]["ts"]
    out = {**s, "days": days, "candles": [], "markers": [], "signals": [], "forming_ts": newest}
    if newest is None:
        return out
    lo = newest - days * 86400
    out["candles"] = [[r["ts"], r["open"], r["high"], r["low"], r["close"]] for r in rows(
        conn, "SELECT ts, open, high, low, close FROM candles WHERE pair=? AND ts>=? ORDER BY ts", (s["pair"], lo))]
    if has_table(conn, "paper_positions"):
        for p in rows(conn, "SELECT side, status, entry_ts, entry, exit_ts, exit, reason, pnl FROM paper_positions"
                            " WHERE strategy_id=? AND entry_ts IS NOT NULL ORDER BY entry_ts", (sid,)):
            if p["entry_ts"] >= lo:
                out["markers"].append({"ts": p["entry_ts"], "kind": "entry", "side": p["side"], "price": p["entry"]})
            if p["exit_ts"] and p["exit_ts"] >= lo:
                out["markers"].append({"ts": p["exit_ts"], "kind": "exit", "side": p["side"], "price": p["exit"],
                                       "reason": p["reason"], "pnl": p["pnl"]})
    if has_table(conn, "signals_log"):
        out["signals"] = rows(conn, "SELECT bar_ts, kind, side, price, reason, post_status FROM signals_log"
                                    " WHERE strategy_id=? AND kind != 'none' AND bar_ts>=? ORDER BY bar_ts",
                              (sid, lo))
    return out


def journeys_panel(conn, qs):
    """P17.3: one list's stints and base rates. ?list=swing&kind=recorded|reconstructed&ticker=AAPL"""
    lst = qs.get("list") or "swing"
    if lst not in LJ.LISTS:
        raise HttpError(400, f"list must be one of {', '.join(LJ.LISTS)}")
    kind = qs.get("kind") or None
    if kind not in (None, "", "recorded", "reconstructed"):
        raise HttpError(400, "kind must be recorded or reconstructed")
    ticker = qs.get("ticker") or None
    if ticker and not re.fullmatch(r"[A-Za-z.\-]{1,10}", ticker):
        raise HttpError(400, "ticker: letters, '.' or '-' only")
    return LJ.panel(conn, lst, kind or None, ticker or None)


def status_strip(conn, now=None, fetch=None):
    """P7.9: the status pills, computed on each load; davesbridge cached 60 s."""
    now = time.time() if now is None else now
    result, at = SS.cached_bridge(BRIDGE_CACHE, now, fetch or SS.fetch_bridge, BRIDGE_LOCK)
    return SS.panel(conn, now, loop_sleep_s=main.LOOP_SLEEP_S, pairs=main.PAIRS, bridge_result=result,
                    bridge_fetched_at=at, web_started=WEB_STARTED, web_hash=WEB_HASH)


def screen_json(db_path):
    """The latest screen.py output. Read from a file, not the DB."""
    path = os.path.join(os.path.dirname(os.path.abspath(db_path)), "screen.json")
    if not os.path.exists(path):
        return {"rows": [], "note": "ranking, not a validated signal",
                "missing": "no screen yet: screen.py runs Mondays 06:00 UTC"}
    with open(path) as f:
        return json.load(f)


# ----------------------------------------------------------------- server ---

ROUTES = [
    (re.compile(r"^/api/strategies$"), lambda c, m, qs, db: strategies(c)),
    (re.compile(r"^/api/candidates$"), lambda c, m, qs, db: candidates(c, qs)),
    (re.compile(r"^/api/reports/(\d+)$"),
     lambda c, m, qs, db: report(c, int(m.group(1)), _flag(qs, "equity") == 1, db)),
    (re.compile(r"^/api/health$"), lambda c, m, qs, db: health(c)),
    (re.compile(r"^/api/paper/(\d+)$"), lambda c, m, qs, db: paper(c, int(m.group(1)))),
    (re.compile(r"^/api/jobs$"), lambda c, m, qs, db: jobs(c)),
    (re.compile(r"^/api/patterns$"), lambda c, m, qs, db: patterns(c)),
    (re.compile(r"^/api/insider$"), lambda c, m, qs, db: insider(c)),
    (re.compile(r"^/api/context$"), lambda c, m, qs, db: MC.panel(c)),
    (re.compile(r"^/api/trend$"), lambda c, m, qs, db: MT.panel(c)),
    (re.compile(r"^/api/crash$"), lambda c, m, qs, db: CR.panel(c)),
    (re.compile(r"^/api/codecheck$"), lambda c, m, qs, db: CV.check(c, WEB_BOOT)),
    (re.compile(r"^/api/autopsy$"), lambda c, m, qs, db: autopsy_cached(c)),
    (re.compile(r"^/api/watchlist$"), lambda c, m, qs, db: watchlist_rows(c)),
    (re.compile(r"^/api/tracker$"), lambda c, m, qs, db: tracker_panel(c)),
    (re.compile(r"^/api/journal$"), lambda c, m, qs, db: journal_panel(c)),
    (re.compile(r"^/api/windows$"), lambda c, m, qs, db: windows_panel(c)),
    (re.compile(r"^/api/screen$"), lambda c, m, qs, db: screen_json(db)),
    (re.compile(r"^/api/status$"), lambda c, m, qs, db: status_strip(c)),
    (re.compile(r"^/api/playbox$"), lambda c, m, qs, db: PB.panel(c)),
    (re.compile(r"^/api/research$"), lambda c, m, qs, db: RQ.panel(c)),
    (re.compile(r"^/api/journeys$"), lambda c, m, qs, db: journeys_panel(c, qs)),
    (re.compile(r"^/api/candles/(\d+)$"), lambda c, m, qs, db: candles_panel(c, int(m.group(1)), qs)),
]


class Handler(BaseHTTPRequestHandler):
    server_version = "strategyforge-web/1.0"
    db_path = None              # set by make_server
    token = None

    def authorized(self):
        got = self.headers.get("Authorization", "")
        want = f"Bearer {self.token}"
        return bool(self.token) and hmac.compare_digest(got.encode(), want.encode())

    def log_message(self, fmt, *args):
        main.log(f"web {self.address_string()} {fmt % args}")

    def send_json(self, status, obj):
        body = json.dumps(clean(obj), separators=(",", ":"), default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_page(self):
        with open(os.path.join(STATIC_DIR, "index.html"), "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def route(self):
        url = urlparse(self.path)
        qs = {k: v[-1] for k, v in parse_qs(url.query).items()}
        for pat, fn in ROUTES:
            m = pat.match(url.path)
            if m:
                conn = connect(self.db_path)
                try:
                    return fn(conn, m, qs, self.db_path or main.DB_PATH)
                finally:
                    conn.close()
        raise HttpError(404, f"no route {url.path}")

    def send_explain(self, name="explain.json"):
        """Static text, no data (explain.json, glossary.json), so it is served
        without a token like the page."""
        with open(os.path.join(STATIC_DIR, name), "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        if urlparse(self.path).path in ("/", "/index.html"):
            return self.send_page()
        if urlparse(self.path).path == "/explain.json":
            return self.send_explain()
        if urlparse(self.path).path == "/glossary.json":
            return self.send_explain("glossary.json")
        if not self.authorized():
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Bearer realm="strategyforge"')
            body = b'{"error":"bearer token required"}'
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
            return
        try:
            self.send_json(200, self.route())
        except HttpError as e:
            self.send_json(e.status, {"error": str(e)})
        except Exception as e:  # noqa: BLE001 — reported to the client and the log
            main.log(f"web 500 {self.path}: {traceback.format_exc()}")
            self.send_json(500, {"error": f"{type(e).__name__}: {e}"})

    do_HEAD = do_GET

    def refuse(self):
        self.send_json(405, {"error": "read-only API: GET only, except POST/DELETE /api/watchlist"})

    def _unauthorized(self):
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Bearer realm="strategyforge"')
        body = b'{"error":"bearer token required"}'
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _watchlist_write(self, fn, table="watchlist"):
        """Token first, then a small JSON body, then one write through the
        fenced connection."""
        if not self.authorized():
            return self._unauthorized()
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise HttpError(413, f"body larger than {MAX_BODY} bytes")
            raw = self.rfile.read(n) if n else b"{}"
            try:
                body = json.loads(raw or b"{}")
            except ValueError:
                raise HttpError(400, "body must be JSON")
            if not isinstance(body, dict):
                raise HttpError(400, "body must be a JSON object")
            conn = connect_watchlist(self.db_path)
            try:
                if not has_table(conn, table):
                    raise HttpError(503, f"no {table} table yet: the tracker job creates it")
                self.send_json(200, fn(conn, body))
            finally:
                conn.close()
        except HttpError as e:
            self.send_json(e.status, {"error": str(e)})
        except ValueError as e:
            self.send_json(400, {"error": str(e)})
        except Exception as e:  # noqa: BLE001
            main.log(f"web 500 {self.path}: {traceback.format_exc()}")
            self.send_json(500, {"error": f"{type(e).__name__}: {e}"})

    def do_POST(self):
        import journal as JN
        import watchlist as WL
        path = urlparse(self.path).path
        if path == "/api/watchlist":
            def add(conn, body):
                rid, created = WL.add(conn, body.get("ticker"), WL.USER, notes=body.get("notes"))
                return {"id": rid, "created": created}
            return self._watchlist_write(add, table="watchlist")
        if path == "/api/journal":
            def mark(conn, body):
                price = body.get("entry_price") or last_close(self.db_path, body.get("ticker"))
                tid = JN.add(conn, body.get("ticker"), body.get("window"), price, body.get("entry_date"),
                             body.get("size"), body.get("notes"))
                return {"id": tid}
            return self._watchlist_write(mark, table="trades_journal")
        d = re.match(r"^/api/journal/(\d+)/delete$", path)
        if d:
            return self._watchlist_write(lambda conn, body: {"deleted": JN.delete(conn, d.group(1))},
                                         table="trades_journal")
        m = re.match(r"^/api/journal/(\d+)/close$", path)
        if m:
            def close(conn, body):
                tk = conn.execute("SELECT ticker FROM trades_journal WHERE id=?", (int(m.group(1)),)).fetchone()
                price = body.get("exit_price") or (last_close(self.db_path, tk[0]) if tk else None)
                return {"closed": JN.close(conn, m.group(1), price, body.get("exit_date"))}
            return self._watchlist_write(close, table="trades_journal")
        return self.refuse()

    def do_DELETE(self):
        import watchlist as WL
        m = re.match(r"^/api/watchlist/([A-Za-z.\-]{1,10})$", urlparse(self.path).path)
        if not m:
            return self.refuse()
        self._watchlist_write(lambda conn, body: {"removed": WL.remove(conn, m.group(1))}, table="watchlist")

    do_PUT = do_PATCH = refuse


def check_token(token):
    if not token or len(token) < MIN_TOKEN_LEN:
        raise SystemExit(f"WEB_TOKEN must be set to at least {MIN_TOKEN_LEN} characters "
                         "(e.g. python -c 'import secrets; print(secrets.token_urlsafe(32))')")
    return token


def make_server(bind=BIND, port=PORT, db_path=None, token=None):
    handler = type("BoundHandler", (Handler,), {"db_path": db_path, "token": check_token(token)})
    return ThreadingHTTPServer((bind, port), handler)


def main_cli():
    srv = make_server(token=os.environ.get("WEB_TOKEN"))
    main.log(f"web: read-only API on http://{BIND}:{PORT} (db {main.DB_PATH}, mode=ro)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main_cli())
