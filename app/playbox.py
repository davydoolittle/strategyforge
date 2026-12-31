"""
StrategyForge Phase 17 part A: the playbox (V2_PROMPT 8m). A quarantined
search over the crypto pairs, judged only forward. Exploration, not evidence.

Weekly round (--round, Sundays 20:00 UTC), in this order:
  1. forward  every live version is marked on candles after its freeze (as --forward)
  2. checks   one playbox_checks row per live version; then the purge rule,
              fixed in 8m: retired if it has >= 8 weeks and >= 10 trades
              forward and at each of its last 4 weekly checks its forward
              return was below its benchmark AND below zero, or if its forward
              drawdown passes 25 %
  3. trials   300: 240 single strategies (a family, pair and interval drawn at
              random, the family's own cfg sampler) and 60 combinations of
              2-3 live versions (equal capital). Each scored on history only:
              Sharpe of daily equity returns over the 3 years ending at the
              freeze, >= 30 trades. Every trial is written, best or not.
  4. freeze   the round's best trial becomes version vN. At most 26 live: a
              new one needing a slot retires the live version with the lowest
              forward excess among those with >= 8 weeks forward.
Daily (--forward): each live version is run by the engine through the newest
closed hourly bar; only trades with signal at or after its freeze count.
Forward return = (realised + unrealised P&L) / initial capital; benchmark =
holding its pair from the freeze (equal-weight for a combination).

"Beats its earlier self": for each version with a predecessor, both forward
returns over the window both were running (from the later freeze to now, or
to the predecessor's retirement), at least 7 days. Reported as the share of
versions that beat their predecessor and a two-sided sign test against 1/2.

Walls (8m, tested): own tables only (playbox_rounds, playbox_trials,
playbox_versions, playbox_forward, playbox_checks); every row write goes
through a connection whose authorizer allows INSERT/UPDATE on playbox_*
tables only and no DELETE anywhere, so retired versions and every trial
stay in the ledger. Never writes candidates, strategies, lineage, paper
tables or signals_log; never posts to davesbridge. Only web.py imports it.
Its trials are not candidates and do not enter A2's N.

Part C (8m part C, approved 2026-12-31): the search runs in GROUPS, each with
its own round, freeze, ledger, live cap of 26 and panel section; versions in
different groups never retire or combine with each other.
  crypto  BTC ETH SOL XRP at 1h 4h 1d, 3-year history (part A, unchanged)
  etf     the ten research ETFs at 1d from forge.db candles, 10-year history
  nasdaq5m  QQQ AAPL GOOGL MSFT NVDA AMZN at 5m (stocks.db eq_bars_5m, regular
          hours, topped up daily), 3-year history, 300 trials (C2 rehearsal)
The families include donchian and revert (playbox only). The promotion screen
(P17.6) looks at each live version once, exactly 26 weeks (182 days) after its
freeze. It is eligible if it has at least 20 forward trades, a forward return
above its benchmark, and a PSR of daily excess returns vs 0 of at least 0.95.
An eligible version gets an ntfy push; it is a screen, never evidence.

Usage
  python playbox.py --round [--group etf]    # the weekly round(s): forward, screen, checks, purge, trials, freeze
  python playbox.py --forward [--group etf]  # the daily forward pass and the screen
  python playbox.py --report                 # print the leaderboard and the ledger counts, read-only
"""

import argparse
import hashlib
import json
import math
import os
import random
import sqlite3
import statistics
import sys
import time
from datetime import datetime, timezone

import engine
import eq_bars_5m
import equities
import main
import strategies
import validation

DB_PATH = os.environ.get("FORGE_DB", "/data/forge.db")
TABLES = ("playbox_rounds", "playbox_trials", "playbox_versions", "playbox_forward", "playbox_checks",
          "playbox_screen")
PAIRS = tuple(main.PAIRS)
TFS = {"1h": 3600, "4h": 14400, "1d": 86400}
FAMILIES = tuple(sorted(strategies.REGISTRY))     # core, donchian, revert, smrt_v41, squeeze
N_SINGLES, N_COMBOS = 240, 60
HISTORY_DAYS = 3 * 365
MIN_TRADES = 30
WARMUP_DAYS = 400                 # candles loaded before the scored window (300 bars at 1d, plus slack)
# part C groups. history/warmup in calendar days; ETF daily bars need ~435 days for the engine's 300 warmup bars
GROUPS = {
    "crypto": {"pairs": None, "tfs": None, "history_days": None, "warmup_days": None},  # None: part A's constants
    "etf": {"pairs": tuple(equities.UNIVERSE), "tfs": ("1d",), "history_days": 3650, "warmup_days": 500},
    # C2: trials and history fixed by the 2026-12-31 timing rehearsal (DECISION_LOG): 300 a week, 3 years.
    # Warmup 10 days covers the engine's 300 bars (78 regular-hours bars a session).
    "nasdaq5m": {"pairs": tuple(eq_bars_5m.SYMBOLS), "tfs": ("5m",), "history_days": 3 * 365, "warmup_days": 10},
}
EXTRA_TFS = {"5m": engine.INTRADAY_TF}           # bar lengths outside part A's TFS (crypto keeps TFS)
SCREEN_DAYS, SCREEN_TRADES, SCREEN_PSR = 182, 20, 0.95


def tf_s(tf):
    return TFS[tf] if tf in TFS else EXTRA_TFS[tf]


_stocks = None


def stocks_ro():
    global _stocks
    if _stocks is None:
        import stocks
        _stocks = stocks.connect(ro=True)
    return _stocks


def g_pairs(grp):
    return GROUPS[grp]["pairs"] or PAIRS


def g_tfs(grp):
    return GROUPS[grp]["tfs"] or tuple(sorted(TFS))


def g_hist(grp):
    return GROUPS[grp]["history_days"] or HISTORY_DAYS


def g_warm(grp):
    return GROUPS[grp]["warmup_days"] or WARMUP_DAYS
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "")
MAX_LIVE = 26
PURGE_WEEKS, PURGE_TRADES, PURGE_CHECKS, PURGE_DD = 8, 10, 4, 0.25
MIN_COMMON_DAYS = 7
DAY, WEEK = 86400, 7 * 86400
LABEL = "Playbox: exploration, not evidence"


def iso(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def day_of(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


def now_text():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


# ------------------------------------------------------------- the walls ---

def ensure_tables(conn):
    """Created on a plain connection once; every row write then goes through fenced()."""
    conn.execute("""CREATE TABLE IF NOT EXISTS playbox_rounds (
        round_date TEXT PRIMARY KEY, freeze_ts INTEGER, seed INTEGER, n_trials INTEGER,
        n_scored INTEGER, best_trial INTEGER, version_id INTEGER, note TEXT, done_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS playbox_trials (
        round_date TEXT NOT NULL, trial INTEGER NOT NULL, kind TEXT,   -- single / combo
        family TEXT, pair TEXT, tf TEXT, cfg_json TEXT, members TEXT,
        n_trades INTEGER, net_pct REAL, sharpe REAL, note TEXT,
        PRIMARY KEY (round_date, trial))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS playbox_versions (
        id INTEGER PRIMARY KEY, round_date TEXT, trial INTEGER, kind TEXT, family TEXT, pair TEXT,
        tf TEXT, cfg_json TEXT, members TEXT, hist_start_ts INTEGER, freeze_ts INTEGER,
        hist_sharpe REAL, hist_trades INTEGER, code_hash TEXT, trials_round INTEGER,
        trials_total INTEGER, status TEXT, retired_at TEXT, retired_reason TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS playbox_forward (
        version_id INTEGER NOT NULL, day TEXT NOT NULL, total_pct REAL, realised_pct REAL,
        bench_pct REAL, n_trades INTEGER, dd_pct REAL, updated_at TEXT,
        PRIMARY KEY (version_id, day))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS playbox_checks (
        version_id INTEGER NOT NULL, check_date TEXT NOT NULL, weeks REAL, n_trades INTEGER,
        total_pct REAL, bench_pct REAL, dd_pct REAL, below INTEGER,
        PRIMARY KEY (version_id, check_date))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS playbox_screen (
        version_id INTEGER PRIMARY KEY, grp TEXT, look_day TEXT, n_trades INTEGER, total_pct REAL,
        bench_pct REAL, excess_sharpe REAL, psr REAL, eligible INTEGER, reason TEXT, notified INTEGER DEFAULT 0,
        done_at TEXT)""")
    for t in ("playbox_versions", "playbox_rounds"):
        if "grp" not in [r[1] for r in conn.execute(f"PRAGMA table_info({t})")]:
            conn.execute(f"ALTER TABLE {t} ADD COLUMN grp TEXT DEFAULT 'crypto'")
    conn.commit()


def _fence(action, arg1, arg2, dbname, source):
    if action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE):
        return sqlite3.SQLITE_OK if arg1 in TABLES else sqlite3.SQLITE_DENY
    if action in (sqlite3.SQLITE_READ, sqlite3.SQLITE_SELECT, sqlite3.SQLITE_TRANSACTION,
                  sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_PRAGMA and arg1 in ("table_info", "busy_timeout"):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY        # DELETE, CREATE, DROP, ALTER, ATTACH, other pragmas


def fenced(conn):
    conn.set_authorizer(_fence)
    return conn


# ------------------------------------------------------------ scoring ---

def daily_returns(trades, capital, start_ts, end_ts):
    """One return per UTC day from realised P&L on exit days, on running equity."""
    by = {}
    for t in trades:
        by[t["exit_ts"] // DAY] = by.get(t["exit_ts"] // DAY, 0.0) + t["pnl"]
    eq, out = capital, []
    for d in range(start_ts // DAY, end_ts // DAY + 1):
        p = by.get(d, 0.0)
        out.append(p / eq if eq > 0 else 0.0)
        eq += p
    return out


def sharpe(rets):
    if len(rets) < 2:
        return None
    sd = statistics.pstdev(rets)
    return statistics.mean(rets) / sd * math.sqrt(365) if sd > 0 else None


def single_cfg(family, pair, tf, rng):
    fam = strategies.get(family)
    cfg = fam.for_timeframe(fam.sample_cfg(rng), tf_s(tf))
    cfg["tick_size"] = main.TICK_SIZE.get(pair, cfg.get("tick_size"))
    return cfg, fam.cfg_ok(cfg)


def group_of_pair(pair, tf=None):
    if tf in GROUPS["nasdaq5m"]["tfs"]:
        return "nasdaq5m"                              # QQQ is in etf (1d) and nasdaq5m (5m): the bar decides
    return next((g for g in ("crypto", "etf") if pair in g_pairs(g)), "crypto")


def run(conn, pair, tf, cfg, hist_start, end_ts):
    """Engine trades with signal in [hist_start, end_ts], candles before
    hist_start - the group's warmup ignored, so the result does not drift as
    older candles are backfilled."""
    warm = g_warm(group_of_pair(pair, tf))
    cfg = {**cfg, "history_start_ts": hist_start - warm * DAY}
    r = engine.backtest(conn, pair, cfg, iso(hist_start), iso(end_ts), tf_s(tf))
    return r


def score_single(conn, pair, tf, cfg, hist_start, freeze_ts):
    r = run(conn, pair, tf, cfg, hist_start, freeze_ts)
    trades = [t for t in r["trades"] if t["exit_ts"] <= freeze_ts]
    rets = daily_returns(trades, cfg["initial_capital"], hist_start, freeze_ts)
    return trades, rets


def last_closed_hour(conn):
    newest = conn.execute(f"SELECT MIN(m) FROM (SELECT MAX(ts) AS m FROM candles WHERE pair IN"
                          f" ({','.join('?' * len(PAIRS))}) GROUP BY pair)", PAIRS).fetchone()[0]
    return None if newest is None else newest - 3600      # the newest stored hour may still be forming


def last_closed(conn, grp="crypto"):
    """The group's freeze / forward-through time. crypto: the last closed hour.
    etf: the end of the newest trading day all ten ETFs have (daily bars are
    stored complete), so a forward signal is always on a later bar."""
    if grp == "crypto":
        return last_closed_hour(conn)
    if grp == "nasdaq5m":                              # stocks.db; stored bars are finished bars
        pairs = g_pairs(grp)
        rows = stocks_ro().execute(f"SELECT symbol, MAX(ts) FROM eq_bars_5m WHERE symbol IN"
                                   f" ({','.join('?' * len(pairs))}) GROUP BY symbol", pairs).fetchall()
        return min(m for _, m in rows) + engine.INTRADAY_TF - 1 if len(rows) == len(pairs) else None
    pairs = g_pairs(grp)
    rows = conn.execute(f"SELECT pair, MAX(ts) FROM candles WHERE pair IN ({','.join('?' * len(pairs))})"
                        " GROUP BY pair", pairs).fetchall()
    if len(rows) < len(pairs):
        return None
    return min(m for _, m in rows) + DAY - 1


def close_at(conn, pair, ts, tf=None):
    if group_of_pair(pair, tf) == "nasdaq5m":
        r = stocks_ro().execute("SELECT close FROM eq_bars_5m WHERE symbol=? AND ts<=? ORDER BY ts DESC LIMIT 1",
                                (pair, ts)).fetchone()
        return r[0] if r else None
    r = conn.execute("SELECT close FROM candles WHERE pair=? AND ts<=? ORDER BY ts DESC LIMIT 1",
                     (pair, ts)).fetchone()
    return r[0] if r else None


def code_hash():
    import code_version
    return code_version.code_hash(code_version.fingerprint())


# ------------------------------------------------------------ forward ---

def live_versions(conn, grp=None):
    q = "SELECT * FROM playbox_versions WHERE status='live'" + (" AND COALESCE(grp, 'crypto')=?" if grp else "")
    return [dict(zip([c[0] for c in cur.description], r)) for cur in [conn.execute(
        q + " ORDER BY id", (grp,) if grp else ())] for r in cur.fetchall()]


def version(conn, vid):
    cur = conn.execute("SELECT * FROM playbox_versions WHERE id=?", (vid,))
    r = cur.fetchone()
    return dict(zip([c[0] for c in cur.description], r)) if r else None


def forward_path(conn, v, through):
    """[(day, total %, realised %, bench %, n_trades)] from the freeze day to
    `through`, for a single version; combinations average their members."""
    if v["kind"] == "combo":
        paths = [forward_path(conn, version(conn, m), through) for m in json.loads(v["members"])]
        days = sorted(set.intersection(*[{p[0] for p in path} for path in paths])) if paths else []
        out = []
        for d in days:
            rows = [dict((p[0], p) for p in path)[d] for path in paths]
            out.append((d, *(statistics.mean(r[k] for r in rows) for k in (1, 2, 3)),
                        sum(r[4] for r in rows)))
        return out
    cfg = json.loads(v["cfg_json"])
    cap = cfg["initial_capital"]
    r = run(conn, v["pair"], v["tf"], cfg, v["hist_start_ts"], through)
    fwd = [t for t in r["trades"] if t["signal_ts"] >= v["freeze_ts"]]
    op = r["open_position"]
    unreal = op["unrealised"] if op and op["signal_ts"] >= v["freeze_ts"] else 0.0
    px0 = close_at(conn, v["pair"], v["freeze_ts"], v["tf"])
    out, realised, n = [], 0.0, 0
    for d in range(v["freeze_ts"] // DAY, through // DAY + 1):
        end_d = min((d + 1) * DAY - 1, through)
        done = [t for t in fwd if t["exit_ts"] <= end_d]
        realised, n = sum(t["pnl"] for t in done), len(done)
        last = d == through // DAY
        total = realised + (unreal if last else 0.0)
        px = close_at(conn, v["pair"], end_d, v["tf"])
        bench = (px / px0 - 1) * 100 if px0 and px else 0.0
        out.append((day_of(d * DAY), total / cap * 100, realised / cap * 100, bench, n + (1 if last and unreal else 0)))
    return out


def drawdown(path):
    peak, dd = 1.0, 0.0
    for _, total, *_ in path:
        eq = 1 + total / 100
        peak = max(peak, eq)
        dd = max(dd, 1 - eq / peak if peak > 0 else 0.0)
    return dd


def forward_pass(conn, now=None, log=print, grp="crypto"):
    """Mark every live version of the group; returns {version_id: latest row}."""
    through = last_closed(conn, grp)
    out, rows = {}, []
    if through is None:
        return out
    at = now_text()
    for v in live_versions(conn, grp):
        if through < v["freeze_ts"]:
            continue
        path = forward_path(conn, v, through)                       # compute first
        dd = drawdown(path)
        for d, total, realised, bench, n in path:
            rows.append((v["id"], d, total, realised, bench, n, None, at))
        rows[-1] = rows[-1][:6] + (dd * 100, at)
        out[v["id"]] = {"total_pct": path[-1][1], "bench_pct": path[-1][3], "n_trades": path[-1][4], "dd": dd}
        log(f"v{v['id']} {v['kind']} {v['pair'] or ''} {v['tf'] or ''}: forward {path[-1][1]:+.2f} %"
            f" vs hold {path[-1][3]:+.2f} %, {path[-1][4]} trades, max dd {dd * 100:.1f} %")
    for i in range(0, len(rows), 200):
        conn.executemany("INSERT OR REPLACE INTO playbox_forward VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows[i:i + 200])
        conn.commit()
    return out


# ------------------------------------------------------- checks, purge ---

def weekly_checks(conn, latest, now_ts, check_date, log=print, grp="crypto"):
    """One check row per live version, then the fixed purge rule. Returns retired ids."""
    rows, retire = [], []
    for v in live_versions(conn, grp):
        f = latest.get(v["id"])
        if f is None:
            continue
        weeks = (now_ts - v["freeze_ts"]) / WEEK
        below = int(f["total_pct"] < f["bench_pct"] and f["total_pct"] < 0)
        rows.append((v["id"], check_date, weeks, f["n_trades"], f["total_pct"], f["bench_pct"], f["dd"] * 100, below))
    conn.executemany("INSERT OR REPLACE INTO playbox_checks VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    conn.commit()
    for vid, _, weeks, n, total, bench, dd, _ in rows:
        last = [b for (b,) in conn.execute("SELECT below FROM playbox_checks WHERE version_id=?"
                                           " ORDER BY check_date DESC LIMIT ?", (vid, PURGE_CHECKS))]
        if dd / 100 > PURGE_DD:
            retire.append((vid, f"forward drawdown {dd:.1f} % > {PURGE_DD * 100:.0f} %"))
        elif (weeks >= PURGE_WEEKS and n >= PURGE_TRADES and len(last) == PURGE_CHECKS and all(last)):
            retire.append((vid, f"below its benchmark and below zero at {PURGE_CHECKS} weekly checks in a row"
                                f" ({weeks:.1f} weeks, {n} trades, {total:+.2f} % vs hold {bench:+.2f} %)"))
    for vid, why in retire:
        retire_version(conn, vid, why, check_date)
        log(f"v{vid} retired: {why}")
    return [vid for vid, _ in retire]


def retire_version(conn, vid, why, when):
    conn.execute("UPDATE playbox_versions SET status='retired', retired_at=?, retired_reason=? WHERE id=?"
                 " AND status='live'", (when, why, vid))
    conn.commit()


def make_room(conn, latest, now_ts, when, log=print, grp="crypto"):
    live = live_versions(conn, grp)
    if len(live) < MAX_LIVE:
        return None
    old = [v for v in live if (now_ts - v["freeze_ts"]) / WEEK >= PURGE_WEEKS and v["id"] in latest]
    if not old:
        return None
    worst = min(old, key=lambda v: (latest[v["id"]]["total_pct"] - latest[v["id"]]["bench_pct"], v["id"]))
    retire_version(conn, worst["id"], f"slot for a new version: lowest forward excess of {len(old)} with"
                                      f" >= {PURGE_WEEKS} weeks", when)
    log(f"v{worst['id']} retired to make room")
    return worst["id"]


# --------------------------------------------------- promotion screen ---

def bar_days(conn, pair, tf, lo, hi):
    """Day indices (ts // DAY) in [lo, hi] on which the pair has a bar. Crypto
    trades every day; the ETF and Nasdaq groups only on market days."""
    if group_of_pair(pair, tf) == "crypto":
        return set(range(lo // DAY, hi // DAY + 1))
    if group_of_pair(pair, tf) == "nasdaq5m":
        q, c = "SELECT DISTINCT ts / 86400 FROM eq_bars_5m WHERE symbol=? AND ts BETWEEN ? AND ?", stocks_ro()
    else:
        q, c = "SELECT DISTINCT ts / 86400 FROM candles WHERE pair=? AND ts BETWEEN ? AND ?", conn
    return {r[0] for r in c.execute(q, (pair, lo, hi))}


def marked_path(conn, v, through):
    """[(day, equity %, bench %)] for the screen: open positions valued at each
    day's close (gross of exit costs until the exit; the last day uses the
    engine's own mark, costs included), market days only. Combinations average
    their members on common days. The leaderboard keeps forward_path."""
    if v["kind"] == "combo":
        paths = [dict((p[0], p) for p in marked_path(conn, version(conn, m), through))
                 for m in json.loads(v["members"])]
        days = sorted(set.intersection(*[set(p) for p in paths])) if paths else []
        return [(d, statistics.mean(p[d][1] for p in paths), statistics.mean(p[d][2] for p in paths)) for d in days]
    cfg = json.loads(v["cfg_json"])
    cap = cfg["initial_capital"]
    r = run(conn, v["pair"], v["tf"], cfg, v["hist_start_ts"], through)
    fwd = [t for t in r["trades"] if t["signal_ts"] >= v["freeze_ts"]]
    op = r["open_position"]
    op = op if op and op["signal_ts"] >= v["freeze_ts"] else None
    px0 = close_at(conn, v["pair"], v["freeze_ts"], v["tf"])
    days = bar_days(conn, v["pair"], v["tf"], v["freeze_ts"], through)
    last_d = through // DAY
    out = []
    for d in range(v["freeze_ts"] // DAY, last_d + 1):
        if d not in days and d != v["freeze_ts"] // DAY:
            continue
        end_d = min((d + 1) * DAY - 1, through)
        px = close_at(conn, v["pair"], end_d, v["tf"])
        eq = sum(t["pnl"] for t in fwd if t["exit_ts"] <= end_d)
        held = [t for t in fwd if t["entry_ts"] <= end_d < t["exit_ts"]]
        if op and op["entry_ts"] <= end_d:
            if d == last_d:
                eq += op["unrealised"]
            else:
                held.append(op)
        for t in held:
            eq += (px - t["entry"]) * t["qty"] if t["dir"] == "long" else (t["entry"] - px) * t["qty"]
        bench = (px / px0 - 1) * 100 if px0 and px else 0.0
        out.append((day_of(d * DAY), eq / cap * 100, bench))
    return out


def excess_returns(path):
    """Daily excess returns (version minus benchmark) from a marked path."""
    out, prev = [], (1.0, 1.0)
    for _, total, bench, *_ in path:
        eq, b = 1 + total / 100, 1 + bench / 100
        out.append((eq / prev[0] - 1 if prev[0] > 0 else 0.0) - (b / prev[1] - 1 if prev[1] > 0 else 0.0))
        prev = (eq, b)
    return out


def psr_of(rets):
    """(per-day Sharpe, PSR vs 0) of a return list; (None, None) if it cannot be computed."""
    n = len(rets)
    if n < 3:
        return None, None
    m = statistics.mean(rets)
    sd = statistics.pstdev(rets)
    if sd <= 0:
        return None, None
    skew = sum((x - m) ** 3 for x in rets) / n / sd ** 3
    kurt = sum((x - m) ** 4 for x in rets) / n / sd ** 4
    sr = m / sd
    return sr, validation.probabilistic_sharpe(sr, n, skew, kurt, 0.0)


def screen_version(conn, v):
    """The one look, at exactly freeze + 182 days. Returns the screen row (dict)."""
    look = v["freeze_ts"] + SCREEN_DAYS * DAY
    path = forward_path(conn, v, look)
    total, bench, n = path[-1][1], path[-1][3], path[-1][4]
    sr, psr = psr_of(excess_returns(marked_path(conn, v, look)))
    why = []
    if n < SCREEN_TRADES:
        why.append(f"{n} trades < {SCREEN_TRADES}")
    if not total > bench:
        why.append(f"forward {total:+.2f} % not above hold {bench:+.2f} %")
    if psr is None or psr < SCREEN_PSR:
        why.append(f"PSR {'n/a' if psr is None else f'{psr:.3f}'} < {SCREEN_PSR}")
    return {"version_id": v["id"], "grp": v.get("grp") or "crypto", "look_day": day_of(look), "n_trades": n,
            "total_pct": total, "bench_pct": bench, "excess_sharpe": sr, "psr": psr, "eligible": int(not why),
            "reason": "; ".join(why) or "eligible"}


def screen_pass(conn, grp="crypto", notify=None, log=print):
    """Look once at every live version of the group whose 26 weeks are complete
    and that has no look yet; push for each eligible one (and retry unsent pushes)."""
    through = last_closed(conn, grp)
    if through is None:
        return []
    done = {r[0] for r in conn.execute("SELECT version_id FROM playbox_screen")}
    rows = []
    for v in live_versions(conn, grp):
        if v["id"] in done or v["freeze_ts"] + SCREEN_DAYS * DAY > through:
            continue
        r = screen_version(conn, v)                                     # compute first
        rows.append(r)
        log(f"v{v['id']} {grp}: 26-week look on {r['look_day']}: {r['reason']}")
    at = now_text()
    for r in rows:
        conn.execute("INSERT OR IGNORE INTO playbox_screen (version_id, grp, look_day, n_trades, total_pct,"
                     " bench_pct, excess_sharpe, psr, eligible, reason, notified, done_at)"
                     " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)",
                     (r["version_id"], r["grp"], r["look_day"], r["n_trades"], r["total_pct"], r["bench_pct"],
                      r["excess_sharpe"], r["psr"], r["eligible"], r["reason"], at))
    conn.commit()
    if notify is None:
        import health
        notify = (lambda title, msg: health.send_ntfy(NTFY_TOPIC, title, msg, priority="high", tags="mag"))
    for vid, g in conn.execute("SELECT version_id, grp FROM playbox_screen WHERE eligible=1 AND notified=0"
                               " AND grp=?", (grp,)).fetchall():
        if notify("StrategyForge playbox", f"playbox eligible: v{vid} {g} — human decision needed"):
            conn.execute("UPDATE playbox_screen SET notified=1 WHERE version_id=?", (vid,))
            conn.commit()
    return rows


# ------------------------------------------------------------- rounds ---

def seed_for(round_date):
    return int(hashlib.sha256(f"playbox {round_date}".encode()).hexdigest()[:8], 16)


def round_key(grp, date):
    """crypto keeps part A's plain date; other groups get their own key (and so their own seed)."""
    return date if grp == "crypto" else f"{date} {grp}"


def trials_for(conn, round_date, freeze_ts, live, log=print, n_singles=N_SINGLES, n_combos=N_COMBOS, grp="crypto"):
    """Every trial of the round, computed, nothing written. Deterministic for a
    round key. Combinations are drawn from the group's live single versions."""
    live = [v for v in live if v["kind"] == "single"]
    rng = random.Random(seed_for(round_date))
    hist_start = freeze_ts - g_hist(grp) * DAY
    fams = list(FAMILIES)
    out, rets_of = [], {}
    t0 = time.time()
    for k in range(n_singles):
        fam, pair, tf = rng.choice(fams), rng.choice(g_pairs(grp)), rng.choice(g_tfs(grp))
        cfg, ok = single_cfg(fam, pair, tf, rng)
        row = {"trial": k, "kind": "single", "family": fam, "pair": pair, "tf": tf, "cfg": cfg, "members": None,
               "n_trades": 0, "net_pct": None, "sharpe": None, "note": None}
        if not ok:
            row["note"] = "cfg rejected by the family's cfg_ok"
        else:
            try:
                trades, rets = score_single(conn, pair, tf, cfg, hist_start, freeze_ts)
                row.update(n_trades=len(trades), net_pct=sum(t["pnl"] for t in trades) / cfg["initial_capital"] * 100)
                if len(trades) >= MIN_TRADES:
                    row["sharpe"] = sharpe(rets)
                else:
                    row["note"] = f"{len(trades)} trades < {MIN_TRADES}"
            except Exception as e:  # noqa: BLE001 — a trial that cannot run is still a trial
                row["note"] = f"error: {str(e)[:120]}"
        out.append(row)
        if (k + 1) % 60 == 0:
            log(f"  {k + 1} singles in {time.time() - t0:.0f}s")
    singles_only = len(live) < 2
    for k in range(n_combos):
        row = {"trial": n_singles + k, "kind": "combo", "family": None, "pair": None, "tf": None, "cfg": None,
               "members": None, "n_trades": 0, "net_pct": None, "sharpe": None, "note": None}
        if singles_only:
            row["note"] = f"no combination: {len(live)} live single version(s), 2 needed"
            out.append(row)
            continue
        size = rng.choice([2, 3]) if len(live) >= 3 else 2
        members = sorted(rng.sample([v["id"] for v in live], size))
        row["members"] = members
        parts = []
        for m in members:
            if m not in rets_of:
                v = version(conn, m)
                cfg = json.loads(v["cfg_json"])
                trades, rets = score_single(conn, v["pair"], v["tf"], cfg, hist_start, freeze_ts)
                rets_of[m] = (trades, rets, cfg["initial_capital"])
            parts.append(rets_of[m])
        n = sum(len(t) for t, _, _ in parts)
        avg = [statistics.mean(x) for x in zip(*[r for _, r, _ in parts])]
        row["n_trades"] = n
        row["net_pct"] = statistics.mean(sum(t["pnl"] for t in tr) / cap * 100 for tr, _, cap in parts)
        if n >= MIN_TRADES:
            row["sharpe"] = sharpe(avg)
        else:
            row["note"] = f"{n} trades < {MIN_TRADES}"
        out.append(row)
    return out


def best_of(trials):
    scored = [t for t in trials if t["sharpe"] is not None]
    return max(scored, key=lambda t: (t["sharpe"], -t["trial"])) if scored else None


def do_round(conn, now_ts=None, log=print, n_singles=N_SINGLES, n_combos=N_COMBOS, grp="crypto", notify=None):
    """The weekly round of one group. Restartable: a round key already done is
    skipped; trials are deterministic and written with INSERT OR IGNORE."""
    now_ts = int(now_ts or time.time())
    check_date = day_of(now_ts)
    round_date = round_key(grp, check_date)
    if conn.execute("SELECT done_at FROM playbox_rounds WHERE round_date=? AND done_at IS NOT NULL",
                    (round_date,)).fetchone():
        log(f"round {round_date} already done")
        return None
    freeze_ts = last_closed(conn, grp)
    if freeze_ts is None:
        raise SystemExit(f"no candles for group {grp}")
    latest = forward_pass(conn, log=log, grp=grp)
    screen_pass(conn, grp, notify=notify, log=log)                              # the look comes before any purge
    weekly_checks(conn, latest, now_ts, check_date, log=log, grp=grp)
    live = live_versions(conn, grp)
    log(f"round {round_date}: freeze {iso(freeze_ts)}, {len(live)} live, {n_singles} singles + {n_combos} combinations")
    trials = trials_for(conn, round_date, freeze_ts, live, log=log, n_singles=n_singles,
                        n_combos=n_combos, grp=grp)                             # compute first
    best = best_of(trials)
    rows = [(round_date, t["trial"], t["kind"], t["family"], t["pair"], t["tf"],
             json.dumps(t["cfg"], sort_keys=True) if t["cfg"] else None,
             json.dumps(t["members"]) if t["members"] else None, t["n_trades"], t["net_pct"], t["sharpe"], t["note"])
            for t in trials]
    for i in range(0, len(rows), 100):
        conn.executemany("INSERT OR IGNORE INTO playbox_trials VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         rows[i:i + 100])
        conn.commit()
    vid, note = None, None
    if best is None:
        note = "no trial met the criterion: no new version this week"
    else:
        make_room(conn, latest, now_ts, check_date, log=log, grp=grp)
        if len(live_versions(conn, grp)) >= MAX_LIVE:
            note = f"{MAX_LIVE} live and none old enough to retire: no new version this week"
        else:
            total = conn.execute("SELECT COUNT(*) FROM playbox_trials").fetchone()[0]
            cur = conn.execute(
                "INSERT INTO playbox_versions (round_date, trial, kind, family, pair, tf, cfg_json, members,"
                " hist_start_ts, freeze_ts, hist_sharpe, hist_trades, code_hash, trials_round, trials_total, status,"
                " grp) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'live', ?)",
                (round_date, best["trial"], best["kind"], best["family"], best["pair"], best["tf"],
                 json.dumps(best["cfg"], sort_keys=True) if best["cfg"] else None,
                 json.dumps(best["members"]) if best["members"] else None,
                 freeze_ts - g_hist(grp) * DAY,
                 freeze_ts, best["sharpe"], best["n_trades"], code_hash(), len(trials), total, grp))
            vid = cur.lastrowid
            conn.commit()
    scored = sum(1 for t in trials if t["sharpe"] is not None)
    conn.execute("INSERT OR REPLACE INTO playbox_rounds (round_date, freeze_ts, seed, n_trials, n_scored,"
                 " best_trial, version_id, note, done_at, grp) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (round_date, freeze_ts, seed_for(round_date), len(trials), scored,
                  best["trial"] if best else None, vid, note, now_text(), grp))
    conn.commit()
    log(f"round {round_date}: {scored} of {len(trials)} trials scored; "
        + (f"v{vid} frozen (trial {best['trial']}, {best['kind']}, Sharpe {best['sharpe']:.2f} on history)"
           if vid else note))
    return vid


# ------------------------------------------------------------- report ---

def has_grp(conn):
    return "grp" in [r[1] for r in conn.execute("PRAGMA table_info(playbox_versions)")]


def sign_test_p(k, n):
    """Two-sided exact binomial p for k successes of n at 1/2."""
    if n == 0:
        return None
    probs = [math.comb(n, i) / 2 ** n for i in range(n + 1)]
    return min(1.0, sum(p for p in probs if p <= probs[k] + 1e-12))


def improving(conn):
    """Each version vs its predecessor on the window both ran."""
    g = "COALESCE(grp, 'crypto')" if has_grp(conn) else "'crypto'"     # before part C's first run, no grp column
    vs = [dict(zip([c[0] for c in cur.description], r)) for cur in [conn.execute(
        f"SELECT id, freeze_ts, retired_at, {g} AS grp FROM playbox_versions ORDER BY id")]
          for r in cur.fetchall()]
    path = {}
    for vid, d, total in conn.execute("SELECT version_id, day, total_pct FROM playbox_forward ORDER BY day"):
        path.setdefault(vid, {})[d] = total
    pairs = []
    by_grp = {}
    for v in vs:
        by_grp.setdefault(v["grp"], []).append(v)
    for prev, cur in [p for g in by_grp.values() for p in zip(g, g[1:])]:
        a, b = path.get(prev["id"], {}), path.get(cur["id"], {})
        start = day_of(cur["freeze_ts"])
        days = sorted(set(a) & set(b))
        days = [d for d in days if d >= start and (prev["retired_at"] is None or d <= prev["retired_at"])]
        if len(days) < MIN_COMMON_DAYS or start not in a:
            continue
        end = days[-1]
        ra, rb = a[end] - a[start], b[end] - b.get(start, 0.0)
        pairs.append({"version": cur["id"], "predecessor": prev["id"], "from": start, "to": end,
                      "version_pct": rb, "predecessor_pct": ra, "beat": rb > ra})
    k = sum(p["beat"] for p in pairs)
    return {"pairs": pairs, "n": len(pairs), "beat": k, "share": k / len(pairs) if pairs else None,
            "sign_p": sign_test_p(k, len(pairs))}


def panel(conn):
    """Read-only summary for the dashboard."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='playbox_versions'").fetchone():
        return {"label": LABEL, "versions": [], "rounds": [], "trials_total": 0, "improving": None,
                "missing": "no round yet: the playbox job runs Sundays 20:00 UTC"}
    has_screen = bool(conn.execute("SELECT 1 FROM sqlite_master WHERE name='playbox_screen'").fetchone())
    cur = conn.execute("SELECT * FROM playbox_versions ORDER BY id")
    cols = [c[0] for c in cur.description]
    vs = [dict(zip(cols, r)) for r in cur.fetchall()]
    for v in vs:
        f = conn.execute("SELECT day, total_pct, bench_pct, n_trades, dd_pct FROM playbox_forward WHERE version_id=?"
                         " ORDER BY day DESC LIMIT 1", (v["id"],)).fetchone()
        v["forward"] = dict(zip(("day", "total_pct", "bench_pct", "n_trades", "dd_pct"), f)) if f else None
        v["excess_pct"] = (f[1] - f[2]) if f else None
        v["cfg"] = json.loads(v.pop("cfg_json")) if v.get("cfg_json") else None
        v["members"] = json.loads(v["members"]) if v["members"] else None
        v["grp"] = v.get("grp") or "crypto"
        sc = conn.execute("SELECT look_day, eligible, reason, psr FROM playbox_screen WHERE version_id=?",
                          (v["id"],)).fetchone() if has_screen else None
        v["screen"] = (dict(zip(("look_day", "eligible", "reason", "psr"), sc)) if sc else
                       {"look_day": day_of(v["freeze_ts"] + SCREEN_DAYS * DAY), "eligible": None, "reason": None,
                        "psr": None})
    vs.sort(key=lambda v: (v["status"] != "live", -(v["excess_pct"] if v["excess_pct"] is not None else -1e9)))
    rounds = [dict(zip(("round_date", "n_trials", "n_scored", "version_id", "note"), r)) for r in conn.execute(
        "SELECT round_date, n_trials, n_scored, version_id, note FROM playbox_rounds ORDER BY round_date DESC LIMIT 12")]
    return {"label": LABEL, "versions": vs, "rounds": rounds, "groups": list(GROUPS),
            "screen_rule": (f"One look per version at {SCREEN_DAYS} days after its freeze: eligible with at least "
                            f"{SCREEN_TRADES} forward trades, a forward return above holding, and PSR of daily excess "
                            f"returns of at least {SCREEN_PSR}. Eligible is a screen, not evidence."),
            "trials_total": conn.execute("SELECT COUNT(*) FROM playbox_trials").fetchone()[0],
            "live": sum(v["status"] == "live" for v in vs), "retired": sum(v["status"] == "retired" for v in vs),
            "improving": improving(conn)}


def print_report(conn):
    p = panel(conn)
    print("=" * 78)
    print(LABEL.upper())
    print("=" * 78)
    if p.get("missing"):
        print(p["missing"])
        return
    print(f"trials in the ledger: {p['trials_total']}; versions: {p['live']} live, {p['retired']} retired")
    for v in p["versions"]:
        f = v["forward"]
        what = v["family"] and f"{v['family']} {v['pair']} {v['tf']}" or f"combination of {v['members']}"
        print(f"v{v['id']:<3d} {v['status']:7s} {what:30s} frozen {iso(v['freeze_ts'])[:10]}"
              + (f"  forward {f['total_pct']:+6.2f} % vs hold {f['bench_pct']:+6.2f} %, {f['n_trades']} trades"
                 if f else "  no forward days yet")
              + (f"  [{v['retired_reason']}]" if v["retired_reason"] else ""))
    im = p["improving"]
    if im and im["n"]:
        print(f"\nbeats its predecessor: {im['beat']} of {im['n']} ({100 * im['share']:.0f} %), sign test p = {im['sign_p']:.2f}")
    print("\nRead: every number here is exploration. A version is chosen as the best of many tries on history,")
    print("so its history Sharpe is mostly selection. Only the forward columns, on candles after its freeze,")
    print("say anything, and a version worth trading needs its own pre-registered forward test (V2_PROMPT 8m).")


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--round", action="store_true")
    g.add_argument("--forward", action="store_true")
    g.add_argument("--report", action="store_true")
    ap.add_argument("--group", choices=sorted(GROUPS), help="one group only (default: every group)")
    a = ap.parse_args(argv)
    if a.report:
        conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=60)
        print_report(conn)
        return
    plain = sqlite3.connect(DB_PATH, timeout=60)
    ensure_tables(plain)
    plain.close()
    conn = fenced(sqlite3.connect(DB_PATH, timeout=60))
    groups = [a.group] if a.group else list(GROUPS)
    failed = []
    for grp in groups:                      # one group failing (e.g. stale ETF bars) does not stop the others
        try:
            if a.round:
                do_round(conn, grp=grp)
            else:
                forward_pass(conn, grp=grp)
                screen_pass(conn, grp)
        except (Exception, SystemExit) as e:  # noqa: BLE001 — reported, and the job exits non-zero
            failed.append(f"{grp}: {e}")
            print(f"!! playbox group {grp} failed: {e}")
    print_report(conn)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main_cli())
