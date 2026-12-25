"""
StrategyForge Phase 17 part B: list journeys (V2_PROMPT 8m). For every stock
or ETF that made one of our lists: when it made the list, how it rode while
on it (return vs SPY, worst drop, Bull / Flat / Bear each day), the run-up
before it, and run-up "signs" counted against a base rate. Descriptive and
exploratory only: nothing here selects, trades or alerts, and no list's rule
changes.

Lists
  position, swing   trade windows (trade_windows.py): listed = ranked top 10;
                    one step away = eligible, not listed, 4 or 5 of 5 rules
  momentum          stock screen (screens.py): listed = the screen's picks;
                    one step away = in the top 2k by 12m return / vol, not picked
                    (k = the decile size), reversal-excluded names included
  value_quality     stock screen: recorded only (its ratios have no as-of path,
                    fundamentals.derive reads the latest facts)
  insider_cluster   stock screen: reconstructed from 2023-05-29 only (insider_txns
                    starts 2023-04-28), by transaction date; no "one step away"
  etf               ETF momentum screen (screen.py, weekly): listed = rank 1-15
                    (the pushed top PUSH_TOP_N); one step away = rank 16-30

History, two kinds, never mixed
  recorded        what the jobs stored at the time: tw_scores (since the close of
                  2026-11-27), the watchlist's added / lapsed dates for the stock
                  screens, and the ETF screen's weekly ranking, kept by this job
                  from 2026-12-24 (screen.json is overwritten each week)
  reconstructed   each list re-scored as of past closes from 2017 with the lists'
                  own code (trade_windows.score(as_of=), screens.momentum_ranked,
                  screen.compute(as_of_ts=), screens.insider_cluster(today=)):
                  bars and filings dated on or before the close, but TODAY's S&P
                  100 and TODAY's ETF list (RECON_BIAS)

Per stint (one stay on one list): entry and exit day (exit = first scored day
off the list; open if still on), days on the list, why it left (rules failed or
rank on the exit day), return and SPY's over the stay (entry close to exit
close, or the latest close), excess (1+r)/(1+r_spy)-1, worst peak-to-trough
drop, and the 200-day state (market_trend.py's fixed rule) for every session of
the stay, with shares and the states at entry and exit.

Run-up (reconstructed stints): the 60 sessions (12 weeks for the ETF list)
before entry. Trade windows: each rule's last turn from fail to pass ("green
throughout" if it never failed), the last to turn green, each rule's slack at
the start of the run-up and the day before entry. All lists: days one step
away, days listed before (a re-entry), the trend days.

Base rates (FEATURES, fixed here, never fitted). Events are entries (not the
first scored day) and "near stretches that never entered": a run of days one
step away, followed by no entry within 20 list days (4 weeks for ETF), and
ending at least 20 list days before the last one. Each feature is counted at
the entry day or the stretch's last day: "seen before X % of entries" next to
"seen in Y % of stretches that never entered". A gap between the two is a
hypothesis for its own registration, never an alert or a list rule.

Walls: tables lj_scores, lj_days, lj_stints, lj_runup, lj_features and
lj_etf_recorded only, written through an authorizer fenced to lj_* tables;
reconstruction workers use read-only connections. The windows, screens,
baskets and watchlist are untouched.

  python list_journeys.py --reconstruct [--from 2017-01-03] [--workers 4]   # backfill, restartable
  python list_journeys.py --refresh         # daily: keep the ETF ranking, score new days, rebuild
  python list_journeys.py --report [--list swing] [--ticker AAPL]
"""

import argparse
import json
import os
import sqlite3
import statistics
import sys
import time
from bisect import bisect_left, bisect_right
from datetime import date, datetime, timedelta, timezone

DB_PATH = os.environ.get("FORGE_DB", "/data/forge.db")
LABEL = "List journeys: descriptive, not advice"
RECON_BIAS = ("reconstructed: today's S&P 100 and today's ETF list, so names that later shrank or vanished"
              " are missing and winners are over-represented")
TABLES = ("lj_scores", "lj_days", "lj_stints", "lj_runup", "lj_features", "lj_etf_recorded")
LISTS = ("position", "swing", "momentum", "value_quality", "insider_cluster", "etf")
SOURCES = {"tw": ("position", "swing"), "momentum": ("momentum",), "etf": ("etf",), "insider": ("insider_cluster",)}
WEEKLY = {"etf"}
RECON_FROM = "2017-01-03"
INSIDER_FROM = "2023-05-29"
ETF_TOP, ETF_NEAR = 15, 30
RUNUP = {"daily": 60, "weekly": 12}
FEAT_WIN = {"daily": 20, "weekly": 4}
TREND_WIN = 20
REFRESH_MAX_UNITS = 200
BATCH_UNITS = 10
FEATURES = (
    ("bull_now", "Bull on the day"),
    ("bull_15_of_20", "Bull on 15+ of the last 20 sessions"),
    ("near_5", "one step away on 5+ of the 20 list days before (4 weeks for ETF: 2+)"),
    ("beat_spy_20", "beat SPY over the last 20 sessions"),
    ("above_50d", "close above its 50-day average"),
)
RULES = {"position": ("P1", "P2", "P3", "P4", "P5"), "swing": ("S1", "S2", "S3", "S4", "S5")}


def cadence(lst):
    return "weekly" if lst in WEEKLY else "daily"


def now_text():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


# ------------------------------------------------------------- the walls ---

def ensure_tables(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS lj_scores (
        list TEXT NOT NULL, day TEXT NOT NULL, ticker TEXT NOT NULL, listed INTEGER, near INTEGER,
        rank INTEGER, passed INTEGER, failed TEXT, slacks TEXT,
        PRIMARY KEY (list, day, ticker))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS lj_days (
        source TEXT NOT NULL, day TEXT NOT NULL, n_rows INTEGER, done_at TEXT, PRIMARY KEY (source, day))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS lj_stints (
        kind TEXT NOT NULL, list TEXT NOT NULL, ticker TEXT NOT NULL, entry TEXT NOT NULL, exit TEXT,
        days_listed INTEGER, sessions INTEGER, exit_reason TEXT, ret REAL, spy_ret REAL, excess REAL,
        max_dd REAL, entry_state TEXT, exit_state TEXT, share_bull REAL, share_flat REAL, share_bear REAL,
        strip TEXT, end_day TEXT, PRIMARY KEY (kind, list, ticker, entry))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS lj_runup (
        list TEXT NOT NULL, ticker TEXT NOT NULL, entry TEXT NOT NULL, runup_json TEXT,
        PRIMARY KEY (list, ticker, entry))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS lj_features (
        list TEXT NOT NULL, feature TEXT NOT NULL, label TEXT, n_entries INTEGER, k_entries INTEGER,
        n_stretches INTEGER, k_stretches INTEGER, built_at TEXT, PRIMARY KEY (list, feature))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS lj_etf_recorded (
        as_of TEXT NOT NULL, symbol TEXT NOT NULL, rank INTEGER, vol_adj_12m REAL, kept_at TEXT,
        PRIMARY KEY (as_of, symbol))""")
    conn.commit()


def _fence(action, arg1, arg2, dbname, source):
    S = sqlite3
    if action in (S.SQLITE_INSERT, S.SQLITE_UPDATE, S.SQLITE_DELETE):
        if arg1 == "lj_etf_recorded":
            return S.SQLITE_OK if action == S.SQLITE_INSERT else S.SQLITE_DENY
        return S.SQLITE_OK if arg1 in TABLES else S.SQLITE_DENY
    if action in (S.SQLITE_READ, S.SQLITE_SELECT, S.SQLITE_TRANSACTION, S.SQLITE_FUNCTION, S.SQLITE_RECURSIVE):
        return S.SQLITE_OK
    if action == S.SQLITE_PRAGMA and arg1 == "table_info":
        return S.SQLITE_OK
    return S.SQLITE_DENY


def fenced(conn):
    """Writes to lj_* only. lj_etf_recorded is insert-only: the kept rankings are the record."""
    conn.set_authorizer(_fence)
    return conn


def connect_ro(path=None):
    return sqlite3.connect(f"file:{path or DB_PATH}?mode=ro", uri=True, timeout=60)


# -------------------------------------------------------- reconstruction ---

def sessions(conn):
    import trade_windows as TW
    return [x[0] for x in TW.bars(conn, "SPY")]


def week_ends(days):
    """The last session of each finished week (the newest week counts once its Friday is in)."""
    out = []
    for i, d in enumerate(days):
        wk = date.fromisoformat(d).isocalendar()[:2]
        if i + 1 < len(days):
            if date.fromisoformat(days[i + 1]).isocalendar()[:2] != wk:
                out.append(d)
        elif date.fromisoformat(d).weekday() == 4:
            out.append(d)
    return out


def end_ts(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()) + 86399


def score_tw(conn, day):
    import trade_windows as TW
    as_of, rows = TW.score(conn, as_of=day)
    if as_of != day:
        return []
    out = []
    for r in rows:
        if not r.get("eligible"):
            continue
        rules = r.get("rules") or {}
        listed = r.get("rank") is not None
        near = not listed and not r.get("excluded") and r.get("passed", 0) >= 4
        out.append((r["window"], day, r["ticker"], int(listed), int(near), r.get("rank"), r.get("passed"),
                    json.dumps(r.get("failed") or ([] if listed or r.get("passed") != 5 else ["rank > 10"])),
                    json.dumps({k: (round(v["slack"], 5) if v["slack"] is not None else None) for k, v in rules.items()})))
    return out


def score_momentum(conn, day, symbols):
    import screens
    picks, ranking, hot = screens.momentum_ranked(conn, symbols, end_ts(day))
    if not ranking:
        return []
    k = max(1, round(len(ranking) * screens.MOMENTUM_DECILE))
    picked = {s for s, _ in picks}
    out = []
    for i, (s, m) in enumerate(ranking[:2 * k], 1):
        why = [] if s in picked else (["reversal: top 1-month return"] if s in hot and i <= k else
                                      [f"rank {i} > {k}" if i > k else "over the cap"])
        out.append(("momentum", day, s, int(s in picked), int(s not in picked), i, None, json.dumps(why),
                    json.dumps({"vol_adj_12m": round(m["vol_adj_12m"], 4)})))
    return out


def score_etf(conn, day):
    import screen
    c = screen.compute(conn, as_of_ts=end_ts(day))
    out = []
    for r in c["rows"]:
        if r["rank"] > ETF_NEAR:
            break
        if r.get("stale"):
            continue
        listed = r["rank"] <= ETF_TOP and not r["cash_like"]
        out.append(("etf", day, r["symbol"], int(listed), int(not listed), r["rank"], None,
                    json.dumps([] if listed else [f"rank {r['rank']} > {ETF_TOP}"]),
                    json.dumps({"vol_adj_12m": round(r["vol_adj_12m"], 4) if r["vol_adj_12m"] is not None else None})))
    return out


def score_insider(conn, day, symbols):
    import screens
    picks = screens.insider_cluster(conn, symbols, date.fromisoformat(day))
    return [("insider_cluster", day, s, 1, 0, i, None, "[]", json.dumps(t)) for i, (s, t) in enumerate(picks, 1)]


def units(conn, start=RECON_FROM, end=None):
    """Every (source, day) the reconstruction covers, not yet done."""
    days = [d for d in sessions(conn) if d >= start and (end is None or d <= end)]
    done = set(conn.execute("SELECT source, day FROM lj_days").fetchall())
    out = [("tw", d) for d in days]
    out += [("momentum", d) for d in days]
    out += [("insider", d) for d in days if d >= INSIDER_FROM]
    out += [("etf", d) for d in week_ends(days)]
    return [u for u in out if u not in done]


_W = {}


def _init(path):
    import tracker
    _W["conn"] = connect_ro(path)
    _W["symbols"] = tracker.active(_W["conn"])


def _work(u):
    src, day = u
    c = _W["conn"]
    t0 = time.time()
    rows = (score_tw(c, day) if src == "tw" else score_momentum(c, day, _W["symbols"]) if src == "momentum"
            else score_etf(c, day) if src == "etf" else score_insider(c, day, _W["symbols"]))
    return src, day, rows, time.time() - t0


def write_units(conn, results):
    at = now_text()
    for src, day, rows, _ in results:
        conn.executemany("INSERT OR REPLACE INTO lj_scores VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
        conn.execute("INSERT OR REPLACE INTO lj_days VALUES (?, ?, ?, ?)", (src, day, len(rows), at))
    conn.commit()


def reconstruct(conn, path, start=RECON_FROM, workers=4, limit=None, log=print):
    """Compute in worker processes (read-only), write here in batches; restartable."""
    todo = units(conn, start)
    if limit is not None:
        todo = todo[-limit:] if start == RECON_FROM else todo[:limit]
    log(f"reconstruct: {len(todo)} (source, day) units to score with {workers} workers")
    if not todo:
        return 0
    t0, batch, n = time.time(), [], 0
    if workers <= 1:
        _init(path)
        it = map(_work, todo)
        pool = None
    else:
        import multiprocessing as mp
        pool = mp.get_context("fork").Pool(workers, initializer=_init, initargs=(path,))
        it = pool.imap_unordered(_work, todo, chunksize=4)
    try:
        for res in it:
            batch.append(res)
            n += 1
            if len(batch) >= BATCH_UNITS:
                write_units(conn, batch)
                batch = []
            if n % 200 == 0:
                log(f"  {n} of {len(todo)} in {time.time() - t0:.0f}s")
        write_units(conn, batch)
    finally:
        if pool:
            pool.close()
            pool.join()
    log(f"reconstruct: {n} units in {time.time() - t0:.0f}s")
    return n


def keep_etf_ranking(conn, path=None):
    """Keep the ETF screen's current ranking (screen.json is overwritten weekly)."""
    import screen
    p = screen.default_out(path or DB_PATH)
    if not os.path.exists(p):
        return 0
    with open(p) as f:
        s = json.load(f)
    if not s.get("as_of"):
        return 0
    rows = [(s["as_of"], r["symbol"], r["rank"], r.get("vol_adj_12m"), now_text()) for r in s.get("rows", [])]
    cur = conn.executemany("INSERT OR IGNORE INTO lj_etf_recorded VALUES (?, ?, ?, ?, ?)", rows)
    conn.commit()
    return cur.rowcount


# ----------------------------------------------------------- price data ---

class Prices:
    """Daily closes and 200-day states per symbol, loaded on first use."""

    def __init__(self, conn):
        self.conn, self.cache = conn, {}

    def get(self, sym):
        if sym not in self.cache:
            import market_trend as MT
            cl = MT.daily_closes(self.conn, sym, "us_equity")
            st = {d: s for d, _, _, _, s in MT.states(cl)}
            self.cache[sym] = ([d for d, _ in cl], [c for _, c in cl], st)
        return self.cache[sym]

    def idx(self, sym, day):
        """Index of the last session at or before day, or None."""
        days = self.get(sym)[0]
        i = bisect_right(days, day) - 1
        return i if i >= 0 else None

    def close(self, sym, day):
        i = self.idx(sym, day)
        return self.get(sym)[1][i] if i is not None else None


def ride(px, sym, entry, end, exit_day):
    """Return, SPY's, excess, worst drop and the trend strip from entry to end."""
    days, closes, st = px.get(sym)
    i0, i1 = px.idx(sym, entry), px.idx(sym, end)
    if i0 is None or i1 is None or i1 < i0:
        return None
    seg = closes[i0:i1 + 1]
    ret = seg[-1] / seg[0] - 1
    s0, s1 = px.close("SPY", entry), px.close("SPY", end)
    spy = s1 / s0 - 1 if s0 and s1 else None
    peak, dd = seg[0], 0.0
    for c in seg:
        peak = max(peak, c)
        dd = max(dd, 1 - c / peak)
    stay = days[i0:i1 + 1] if exit_day is None else [d for d in days[i0:i1 + 1] if d < exit_day] or days[i0:i0 + 1]
    strip = "".join({"Bull": "B", "Flat": "F", "Bear": "R"}.get(st.get(d), ".") for d in stay)
    known = [ch for ch in strip if ch != "."]
    share = (lambda ch: known.count(ch) / len(known) if known else None)
    return {"ret": ret, "spy_ret": spy, "excess": (1 + ret) / (1 + spy) - 1 if spy is not None else None, "max_dd": dd,
            "entry_state": st.get(days[i0]), "exit_state": st.get(days[px.idx(sym, exit_day)]) if exit_day else None,
            "share_bull": share("B"), "share_flat": share("F"), "share_bear": share("R"), "strip": strip,
            "sessions": len(stay)}


# --------------------------------------------------------------- stints ---

def stints_from_days(cal, listed_days):
    """[(entry, last_listed, exit or None, days listed)] from a calendar and the days listed."""
    pos = {d: i for i, d in enumerate(cal)}
    idx = sorted(pos[d] for d in listed_days if d in pos)
    out, k = [], 0
    while k < len(idx):
        j = k
        while j + 1 < len(idx) and idx[j + 1] == idx[j] + 1:
            j += 1
        exit_i = idx[j] + 1
        out.append((cal[idx[k]], cal[idx[j]], cal[exit_i] if exit_i < len(cal) else None, j - k + 1))
        k = j + 1
    return out


def load_list(conn, lst):
    """(calendar, {ticker: {day: row}}) of reconstructed scores for one list."""
    src = next(s for s, ls in SOURCES.items() if lst in ls)
    cal = [d for (d,) in conn.execute("SELECT day FROM lj_days WHERE source=? ORDER BY day", (src,))]
    by = {}
    for day, t, listed, near, rank, passed, failed, slacks in conn.execute(
            "SELECT day, ticker, listed, near, rank, passed, failed, slacks FROM lj_scores WHERE list=?", (lst,)):
        by.setdefault(t, {})[day] = (listed, near, rank, passed, json.loads(failed or "[]"), json.loads(slacks or "{}"))
    return cal, by


def exit_reason(row):
    if row is None:
        return "not scored that day (ineligible: under $20M a day, too few bars, stale filings, or outside the ranking)"
    listed, near, rank, passed, failed, _ = row
    return ", ".join(failed) if failed else (f"rank {rank}" if rank else "off the list")


def runup(lst, cal, rows, entry, px, ticker):
    """The run-up before an entry, from reconstructed scores and daily bars."""
    n = RUNUP[cadence(lst)]
    i = cal.index(entry)
    win = cal[max(0, i - n):i]
    near = sum(1 for d in win if rows.get(d) and rows[d][1])
    before = sum(1 for d in win if rows.get(d) and rows[d][0])
    out = {"window": [win[0], win[-1]] if win else None, "days_near": near, "days_listed_before": before,
           "scored_days": sum(1 for d in win if d in rows)}
    days, _, st = px.get(ticker)
    j = px.idx(ticker, entry)
    if j is not None:
        tw = days[max(0, j - n):j]
        out["trend_days"] = {k: sum(1 for d in tw if st.get(d) == k) for k in ("Bull", "Flat", "Bear")}
    if lst in RULES:
        seq = [d for d in win + [entry] if d in rows]
        turns, start, last = {}, {}, {}
        for r in RULES[lst]:
            passes = [(d, (rows[d][5].get(r) is not None and rows[d][5][r] >= 0)) for d in seq]
            flips = [passes[k][0] for k in range(1, len(passes)) if passes[k][1] and not passes[k - 1][1]]
            turns[r] = flips[-1] if flips else ("green throughout" if all(p for _, p in passes) else None)
            start[r] = rows[seq[0]][5].get(r) if seq else None
            last[r] = rows[seq[-2]][5].get(r) if len(seq) > 1 else None
        dated = {r: d for r, d in turns.items() if d and d != "green throughout"}
        latest = max(dated.values(), default=None)
        out.update(turned_green=turns, last_rules=sorted(r for r, d in dated.items() if d == latest),
                   last_turn_day=latest, slack_start=start, slack_before_entry=last)
    else:
        ranks = [rows[d][2] for d in win if d in rows and rows[d][2]]
        out.update(best_rank=min(ranks) if ranks else None,
                   median_rank=statistics.median(ranks) if ranks else None)
    return out


def features_at(lst, cal, rows, day, px, ticker):
    days, closes, st = px.get(ticker)
    j = px.idx(ticker, day)
    if j is None or j < 50:
        return None
    w = days[j - TREND_WIN + 1:j + 1]
    sj0, sj1 = px.close("SPY", days[j - TREND_WIN]), px.close("SPY", days[j])
    i = cal.index(day)
    fw = FEAT_WIN[cadence(lst)]
    prior = cal[max(0, i - fw):i]
    need = 5 if fw == 20 else 2
    f = {"bull_now": st.get(days[j]) == "Bull",
         "bull_15_of_20": sum(1 for d in w if st.get(d) == "Bull") >= 15,
         "near_5": sum(1 for d in prior if rows.get(d) and rows[d][1]) >= need,
         "beat_spy_20": (closes[j] / closes[j - TREND_WIN] - 1) > (sj1 / sj0 - 1) if sj0 and sj1 else None,
         "above_50d": closes[j] > sum(closes[j - 49:j + 1]) / 50}
    return f


def near_stretches(cal, rows):
    """(start, end) of runs of days one step away and not listed."""
    out, run = [], []
    for d in cal:
        r = rows.get(d)
        if r and r[1] and not r[0]:
            run.append(d)
        else:
            if run:
                out.append((run[0], run[-1]))
            run = []
    if run:
        out.append((run[0], run[-1]))
    return out


def build_reconstructed(conn, lst, px):
    """(stints, runups, feature counts) for one list's reconstructed history."""
    cal, by = load_list(conn, lst)
    if not cal:
        return [], [], []
    stints, runs = [], []
    fe = {k: [0, 0, 0, 0] for k, _ in FEATURES}
    rules = RULES.get(lst, ())
    for r in rules:
        fe[f"last_rule_{r}"] = [0, 0, 0, 0]
    look = FEAT_WIN[cadence(lst)]
    pos = {d: i for i, d in enumerate(cal)}
    for t, rows in by.items():
        listed = [d for d, r in rows.items() if r[0]]
        for entry, last, exit_day, n_listed in stints_from_days(cal, listed):
            end = exit_day or cal[-1]
            rd = ride(px, t, entry, end, exit_day)
            if rd is None:
                continue
            stints.append(("reconstructed", lst, t, entry, exit_day, n_listed, rd["sessions"],
                           exit_reason(rows.get(exit_day)) if exit_day else None, rd["ret"], rd["spy_ret"],
                           rd["excess"], rd["max_dd"], rd["entry_state"], rd["exit_state"], rd["share_bull"],
                           rd["share_flat"], rd["share_bear"], rd["strip"], end))
            if entry == cal[0]:
                continue                                # left-censored: no run-up, not an event
            ru = runup(lst, cal, rows, entry, px, t)
            runs.append((lst, t, entry, json.dumps(ru)))
            f = features_at(lst, cal, rows, entry, px, t)
            if f:
                for k, v in f.items():
                    if v is not None:
                        fe[k][0] += 1
                        fe[k][1] += int(v)
                for r in rules:
                    fe[f"last_rule_{r}"][0] += 1
                    fe[f"last_rule_{r}"][1] += int(r in ru.get("last_rules", []))
        listed_idx = sorted(pos[d] for d in listed)
        for s0, s1 in near_stretches(cal, rows):
            k = pos[s1]
            if k + look >= len(cal):
                continue                                # outcome not known yet
            nxt = bisect_left(listed_idx, k + 1)
            if nxt < len(listed_idx) and listed_idx[nxt] <= k + look:
                continue                                # a run-up to an entry, not a stretch that never entered
            f = features_at(lst, cal, rows, s1, px, t)
            if not f:
                continue
            for key, v in f.items():
                if v is not None:
                    fe[key][2] += 1
                    fe[key][3] += int(v)
            for r in rules:
                fe[f"last_rule_{r}"][2] += 1
                fe[f"last_rule_{r}"][3] += int(r in rows[s1][4])
    labels = dict(FEATURES)
    labels.update({f"last_rule_{r}": f"{r} the last rule to turn green (stretches: {r} the rule still failing)"
                   for r in rules})
    feats = [(lst, k, labels[k], *v, now_text()) for k, v in fe.items()]
    return stints, runs, feats


def recorded_days(conn, lst):
    """(calendar, {ticker: set of listed days}) from what the jobs stored at the time."""
    if lst in ("position", "swing"):
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='tw_scores'").fetchone():
            return [], {}
        cal = [d for (d,) in conn.execute("SELECT DISTINCT as_of FROM tw_scores WHERE window=? ORDER BY as_of", (lst,))]
        by = {}
        for d, t in conn.execute("SELECT as_of, ticker FROM tw_scores WHERE window=? AND rank IS NOT NULL", (lst,)):
            by.setdefault(t, set()).add(d)
        return cal, by
    if lst == "etf":
        cal = [d for (d,) in conn.execute("SELECT DISTINCT as_of FROM lj_etf_recorded ORDER BY as_of")]
        by = {}
        for d, t in conn.execute("SELECT as_of, symbol FROM lj_etf_recorded WHERE rank<=?", (ETF_TOP,)):
            by.setdefault(t, set()).add(d)
        return cal, by
    return None, None


def build_recorded(conn, lst, px):
    out = []
    cal, by = recorded_days(conn, lst)
    if cal is None:                                     # stock screens: the watchlist's own dates
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='watchlist'").fetchone():
            return []
        last = px.get("SPY")[0][-1]
        for t, added, status, on in conn.execute(
                "SELECT ticker, added_on, status, status_on FROM watchlist WHERE added_by=? ORDER BY added_on", (lst,)):
            exit_day = on if status != "active" and on else None
            rd = ride(px, t, added, exit_day or last, exit_day)
            if rd:
                out.append(("recorded", lst, t, added, exit_day, None, rd["sessions"],
                            f"{status} on {on}" if exit_day else None, rd["ret"], rd["spy_ret"], rd["excess"],
                            rd["max_dd"], rd["entry_state"], rd["exit_state"], rd["share_bull"], rd["share_flat"],
                            rd["share_bear"], rd["strip"], exit_day or last))
        return out
    for t, days in by.items():
        for entry, _, exit_day, n in stints_from_days(cal, days):
            rd = ride(px, t, entry, exit_day or cal[-1], exit_day)
            if rd:
                out.append(("recorded", lst, t, entry, exit_day, n, rd["sessions"],
                            "off the list" if exit_day else None, rd["ret"], rd["spy_ret"], rd["excess"], rd["max_dd"],
                            rd["entry_state"], rd["exit_state"], rd["share_bull"], rd["share_flat"], rd["share_bear"],
                            rd["strip"], exit_day or cal[-1]))
    return out


def build(conn, log=print):
    """Recompute every derived row (compute first), then replace them list by list."""
    px = Prices(conn)
    for lst in LISTS:
        t0 = time.time()
        rec = build_recorded(conn, lst, px)
        st, ru, fe = build_reconstructed(conn, lst, px) if lst != "value_quality" else ([], [], [])
        conn.execute("DELETE FROM lj_stints WHERE list=?", (lst,))
        conn.execute("DELETE FROM lj_runup WHERE list=?", (lst,))
        conn.execute("DELETE FROM lj_features WHERE list=?", (lst,))
        conn.executemany("INSERT INTO lj_stints VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         rec + st)
        conn.executemany("INSERT INTO lj_runup VALUES (?, ?, ?, ?)", ru)
        conn.executemany("INSERT INTO lj_features VALUES (?, ?, ?, ?, ?, ?, ?, ?)", fe)
        conn.commit()
        log(f"{lst}: {len(rec)} recorded stints, {len(st)} reconstructed, {len(ru)} run-ups ({time.time() - t0:.0f}s)")


def refresh(conn, path, workers=2, log=print):
    kept = keep_etf_ranking(conn, path)
    log(f"ETF ranking kept: {kept} new rows")
    todo = units(conn, RECON_FROM)
    if len(todo) > REFRESH_MAX_UNITS:
        log(f"{len(todo)} units missing: run --reconstruct once from claude-dev; scoring the newest {REFRESH_MAX_UNITS}")
    reconstruct(conn, path, RECON_FROM, workers=workers, limit=REFRESH_MAX_UNITS, log=log)
    build(conn, log)


# --------------------------------------------------------------- report ---

def panel(conn, lst="swing", kind=None, ticker=None, limit=150):
    """Read-only, for the dashboard: one list's stints, its base rates, and counts."""
    out = {"label": LABEL, "bias": RECON_BIAS, "lists": LISTS, "list": lst, "features": [], "stints": [],
           "counts": {}}
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='lj_stints'").fetchone():
        out["missing"] = "no journeys yet: the list_journeys job builds them daily"
        return out
    out["counts"] = {f"{k}:{l}": n for l, k, n in conn.execute(
        "SELECT list, kind, COUNT(*) FROM lj_stints GROUP BY list, kind")}
    q = "SELECT * FROM lj_stints WHERE list=?"
    args = [lst]
    if kind:
        q += " AND kind=?"
        args.append(kind)
    if ticker:
        q += " AND ticker=?"
        args.append(ticker.upper())
    q += " ORDER BY entry DESC, ticker LIMIT ?"
    args.append(int(limit))
    cur = conn.execute(q, args)
    cols = [c[0] for c in cur.description]
    stints = [dict(zip(cols, r)) for r in cur.fetchall()]
    for s in stints:
        r = conn.execute("SELECT runup_json FROM lj_runup WHERE list=? AND ticker=? AND entry=?",
                         (s["list"], s["ticker"], s["entry"])).fetchone() if s["kind"] == "reconstructed" else None
        s["runup"] = json.loads(r[0]) if r else None
    out["stints"] = stints
    cur = conn.execute("SELECT feature, label, n_entries, k_entries, n_stretches, k_stretches FROM lj_features"
                       " WHERE list=? ORDER BY rowid", (lst,))
    out["features"] = [dict(zip(("feature", "label", "n_entries", "k_entries", "n_stretches", "k_stretches"), r))
                       for r in cur.fetchall()]
    out["recon_span"] = conn.execute("SELECT MIN(day), MAX(day) FROM lj_days").fetchone()
    return out


def print_report(conn, lst, ticker=None):
    p = panel(conn, lst, ticker=ticker, limit=40)
    print("=" * 78)
    print(f"{LABEL.upper()}: {lst}")
    print("=" * 78)
    if p.get("missing"):
        print(p["missing"])
        return
    print(f"stints: { {k: v for k, v in p['counts'].items() if k.endswith(':' + lst)} }")
    for s in p["stints"]:
        print(f"{s['kind'][:5]} {s['ticker']:6s} {s['entry']} -> {s['exit'] or 'on list':10s} {s['sessions']:4d} sess"
              f"  {100 * s['ret']:+6.1f} % vs SPY {100 * (s['spy_ret'] or 0):+6.1f} %  dd {100 * s['max_dd']:4.1f} %"
              f"  bull {100 * (s['share_bull'] or 0):3.0f} %  {s['exit_reason'] or ''}")
    if p["features"]:
        print("\nrun-up signs (reconstructed): entries vs near stretches that never entered")
        for f in p["features"]:
            e = f"{f['k_entries']}/{f['n_entries']}" + (f" ({100 * f['k_entries'] / f['n_entries']:.0f} %)" if f['n_entries'] else "")
            s = f"{f['k_stretches']}/{f['n_stretches']}" + (f" ({100 * f['k_stretches'] / f['n_stretches']:.0f} %)" if f['n_stretches'] else "")
            print(f"  {f['label'][:60]:60s} {e:>16s}  {s:>16s}")
    print(f"\nRead: {RECON_BIAS}. Each sign is shown beside how often it appeared before near stretches that")
    print("never entered; only a clear gap means anything, and then it is a hypothesis for its own")
    print("registration, never an alert or a list rule. Descriptive, not advice.")


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--reconstruct", action="store_true")
    g.add_argument("--refresh", action="store_true")
    g.add_argument("--build", action="store_true", help="rebuild stints, run-ups and base rates only")
    g.add_argument("--report", action="store_true")
    ap.add_argument("--from", dest="start", default=RECON_FROM)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--list", default="swing", choices=LISTS)
    ap.add_argument("--ticker")
    ap.add_argument("--db", default=DB_PATH)
    a = ap.parse_args(argv)
    if a.report:
        print_report(connect_ro(a.db), a.list, a.ticker)
        return
    plain = sqlite3.connect(a.db, timeout=60)
    ensure_tables(plain)
    plain.close()
    conn = fenced(sqlite3.connect(a.db, timeout=60))
    if a.reconstruct:
        reconstruct(conn, a.db, a.start, workers=a.workers)
        build(conn)
    elif a.build:
        build(conn)
    else:
        refresh(conn, a.db, workers=min(a.workers, 2))


if __name__ == "__main__":
    sys.exit(main_cli())
