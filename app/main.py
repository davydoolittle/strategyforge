"""
StrategyForge — Phase A-1: data foundation
Collects and archives everything the backtesting factory and shadow-feature
analysis will need:

  1) 1h OHLCV candles from Coinbase public API  -> candles table
     (backfills BACKFILL_DAYS on first run, then tops up hourly; if
     BACKFILL_DAYS is later raised, also walks back from the oldest stored
     bar to the new target, or to the pair's listing date if that is later)
  2) External context feeds (polled, ephemeral)  -> context table
     - Kraken Futures: funding rate, predicted funding, open interest,
       perp spread (bps) for BTC/ETH/SOL perps          [US-accessible]
     - Deribit: DVOL implied-volatility index, BTC + ETH [public]
     - Coinbase: order-book imbalance within 1% of mid   [public]
     - alternative.me: Fear & Greed index                [public]
     - CoinGecko: BTC dominance %                        [public]

  3) Research jobs (P4.5) on a schedule  -> jobs table, /data/jobs/*.log
     paper (hourly), health + feature_evals --annotate-new (daily),
     adversary --top 20 (weekly), and the jobs in JOB_SPECS below,
     each as a child process.

All feeds are shadow data: nothing here trades or decides anything.
Every poll is timestamped so signals can later be joined to the market
context that existed at signal time.
"""

import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

DB_PATH = os.environ.get("FORGE_DB", "/data/forge.db")
# The ONE list of traded pairs: collector, optimizer default and per-pair
# seeds (optimizer.seed_for_pair uses each pair's index here). APPEND ONLY —
# reordering or removing a pair silently changes every later pair's seed.
# A PAIRS env var is ignored (a warning is logged at startup).
PAIRS = [
    "BTC-USD",
    "ETH-USD",
    "SOL-USD",
    "XRP-USD",   # P2.4.2, 2026-10-25: ~$78M/day 30d avg on Coinbase, >= 1,100 days hourly
]
# Verified price increment per pair (Coinbase GET /products/{pair}
# quote_increment, checked 2026-10-26). Slippage is slippage_ticks * tick, so a
# wrong tick is a wrong cost model: the 0.01 default made XRP (~$2.5) pay
# ~100x its real slippage (FINDINGS F1). A pair missing here is UNVERIFIED and
# adversary A7 will not use it as transfer evidence.
TICK_SIZE = {
    "BTC-USD": 0.01,
    "ETH-USD": 0.01,
    "SOL-USD": 0.01,
    "XRP-USD": 0.0001,
}
BACKFILL_DAYS = int(os.environ.get("BACKFILL_DAYS", "730"))
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "")

CANDLE_INTERVAL_S = 3600       # top up candles hourly, CANDLE_SETTLE_S after each top of the hour
CANDLE_SETTLE_S = 60           # P4.6: give Coinbase a minute to finish the bar that just closed
CONTEXT_INTERVAL_S = 900       # poll context feeds every 15 minutes
SLOW_INTERVAL_S = 3600         # fear&greed / dominance hourly
LOOP_SLEEP_S = 30              # pause between loop passes; the heartbeat (P7.9) is judged against it

KRAKEN_PERP_MAP = {
    "PF_XBTUSD": "BTC-USD",
    "PF_ETHUSD": "ETH-USD",
    "PF_SOLUSD": "SOL-USD",
}
DVOL_CURRENCIES = ["BTC", "ETH"]

AFTER_CANDLES = "after:candles"   # a job chained to the candle commit, never on a timer

# P4.5 research jobs: (name, schedule, command in app/, timeout s). A schedule
# is an interval ('1h', '7d': due that long after the last start) or a weekly
# UTC time ('mon@06:00': due once per slot, at once if a slot was missed),
# or a daily one ('daily@02:00', the same rule each day).
# This list is the source of truth for interval and command; the jobs table
# mirrors it and keeps last_run plus an `enabled` switch you may set to 0 by
# hand (it survives restarts).
JOB_SPECS = [
    ("paper", "1h", "paper.py", 1800),
    ("health", "1d", "health.py", 3600),
    ("feature_evals", "1d", "feature_evals.py --annotate-new", 4 * 3600),
    ("adversary", "7d", "adversary.py --top 20", 12 * 3600),
    # pattern ledger: new macro and ETF data, then every pattern re-tested.
    # Sunday 22:00 UTC so Friday's ETF bars are in before the Monday screen.
    ("patterns", "sun@22:00", "patterns.py --refresh", 1800),
    # insider activity from Edgar: pull, then one digest, or a warning if it is down
    ("insider", "1d", "insider_feed.py --notify", 600),
    # the screen's ETF list: top 50 by dollar volume, re-ranked, members' bars
    # fetched; after Sunday's patterns refresh, before Monday's screen
    ("etf_universe", "sun@23:00", "etf_universe.py --refresh", 3600),
    # momentum screen: read-only ranking for the dashboard, pushed via ntfy
    # once per data date, Mondays 06:00 UTC
    ("screen", "mon@06:00", "screen.py --notify", 600),
    # market context for the dashboard (P7.6): VIX, FRED, put/call, CAPE, SPY-derived
    # series, then the equity regime tag. Context only; nothing trades on it
    ("market_context", "1d", "market_context.py --refresh", 3600),
    # P12.2: S&P 500 member bars from Tiingo's free tier, ~15 new tickers a run,
    # inside a monthly symbol budget (stock_bars.py); into stocks.db
    ("stock_bars", "1d", "stock_bars.py", 1800),
    # P13F (route B): current members, their new 8-Ks, Alpaca bars, recorded
    # forward from the first run (filings_forward.py); into stocks.db
    ("filings_forward", "1d", "filings_forward.py", 3600),
    # P9.4 tracker, display only: today's S&P 100, Alpaca bars, SEC company
    # facts and ratios, the declared screens (tracker.py)
    ("tracker", "1d", "tracker.py --refresh", 3600),
    # names just added to the watchlist get their bars, facts and ratios within the hour
    ("tracker_new", "1h", "tracker.py --new", 900),
    # quarterly readings of every running forward test, sent via ntfy; for the
    # record only, never a verdict (forward_readings.py)
    ("forward_readings", "91d", "forward_readings.py --notify", 900),
    # P4.6: engine-native forward signals to davesbridge. No timer: started by
    # candle_pass right after the hourly top-up commits, with the pairs that
    # succeeded (live_signals.py)
    ("live_signals", AFTER_CANDLES, "live_signals.py", 600),
    # Phase 17 (V2_PROMPT 8m): the quarantined playbox. Its own tables only,
    # never a candidate, lineage entry or posted signal. The Sunday round
    # marks forward, applies the fixed purge rule, runs 300 trials (~1 min)
    # and freezes one version; the daily pass marks every live version.
    # part C (8m part C): one round per group (crypto, etf), each with its own freeze, live cap and the 26-week screen
    ("playbox", "sun@20:00", "playbox.py --round", 3600),
    # part C2: 5-minute SIP bars for the nasdaq5m group, appended after each US session;
    # never rewrites a stored bar, refuses a symbol whose split-adjusted history moved
    ("eq_bars_5m", "daily@22:30", "eq_bars_5m.py --topup", 1800),
    # Phase 20 (V2_PROMPT 8p): the research runner. At most one queued event
    # study a night, with a reviewed evaluator and its data present. It writes
    # only research_* tables through a fenced connection, never builds a family,
    # searches parameters or edits a strategy (research_runner.py).
    ("research", "daily@02:00", "research_runner.py --night", 3 * 3600),
    ("playbox_forward", "1d", "playbox.py --forward", 1800),
    # P17.3 list journeys: keep the ETF ranking, score new closes as of then,
    # rebuild stints, run-ups and base rates. Own lj_* tables only.
    ("list_journeys", "1d", "list_journeys.py --refresh", 3600),
    # Phase 18 (V2_PROMPT 8n): 15-minute Coinbase candles for BTC-USD and
    # ETH-USD in their own table; the hourly candle pass is unchanged.
    ("candles_15m", "1h", "candles_15m.py --topup", 600),
]
# Jobs taken out of JOB_SPECS. Their rows stay in the jobs table as the record;
# the scheduler skips any name not in JOB_SPECS and the dashboard hides these.
# tsp: retired 2026-11-08 (V2_PROMPT 8g); app/tsp_*.py and F12/F14 remain.
RETIRED_JOBS = ("tsp",)
JOB_LOG_DIR = os.path.join(os.path.dirname(DB_PATH), "jobs")
DB_TIMEOUT_S = 60    # wait this long for a job's write lock before an error


# ----------------------------------------------------------------- helpers ---

def log(msg: str):
    print(f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}Z {msg}", flush=True)


def http_json(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": "strategyforge/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def ntfy(msg: str):
    if not NTFY_TOPIC:
        return
    try:
        req = urllib.request.Request(
            f"https://ntfy.sh/{NTFY_TOPIC}",
            data=msg.encode(),
            headers={"Title": "StrategyForge"},
        )
        urllib.request.urlopen(req, timeout=5)
    except Exception:
        pass


def warn_if_pairs_env() -> bool:
    """PAIRS used to be overridable from the environment; it no longer is
    (one source of truth, stable seeds). Say so loudly if it is still set."""
    if not os.environ.get("PAIRS"):
        return False
    log(f"WARNING: PAIRS env var is set ({os.environ['PAIRS']!r}) and IGNORED. "
        f"The pair list lives only in main.py; remove the env var from the container.")
    return True


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=DB_TIMEOUT_S)
    conn.execute("""CREATE TABLE IF NOT EXISTS candles (
        pair TEXT NOT NULL,
        ts INTEGER NOT NULL,            -- unix seconds, bar OPEN time, UTC
        open REAL, high REAL, low REAL, close REAL, volume REAL,
        PRIMARY KEY (pair, ts)
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS context (
        ts INTEGER NOT NULL,            -- unix seconds of the poll
        metric TEXT NOT NULL,
        pair TEXT NOT NULL,             -- 'GLOBAL' for market-wide metrics
        value REAL,
        PRIMARY KEY (ts, metric, pair)
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS poll_errors (
        ts INTEGER, source TEXT, error TEXT
    )""")
    conn.commit()
    return conn


def record_error(conn, source: str, err: Exception):
    log(f"ERROR [{source}] {err}")
    conn.execute(
        "INSERT INTO poll_errors (ts, source, error) VALUES (?, ?, ?)",
        (int(time.time()), source, str(err)[:500]),
    )
    conn.commit()


def safe_record_error(conn, source: str, err: Exception):
    """record_error that cannot raise (e.g. the database itself is locked)."""
    try:
        record_error(conn, source, err)
    except Exception as e2:
        log(f"ERROR [{source}] {err} (and could not record it: {e2})")


def put_context(conn, ts: int, metric: str, pair: str, value):
    if value is None:
        return
    conn.execute(
        "INSERT OR REPLACE INTO context (ts, metric, pair, value) VALUES (?, ?, ?, ?)",
        (ts, metric, pair, float(value)),
    )


# ----------------------------------------------------------------- candles ---

def fetch_coinbase_candles(pair: str, start: datetime, end: datetime):
    """Coinbase Exchange public candles, granularity 3600, max 300 per call.
    Returns list of [time, low, high, open, close, volume]."""
    url = (
        f"https://api.exchange.coinbase.com/products/{pair}/candles"
        f"?granularity=3600&start={start.isoformat()}&end={end.isoformat()}"
    )
    return http_json(url)


def store_candles(conn, pair: str, rows) -> int:
    for r in rows:
        conn.execute(
            "INSERT OR REPLACE INTO candles (pair, ts, open, high, low, close, volume)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (pair, int(r[0]), r[3], r[2], r[1], r[4], r[5]),
        )
    conn.commit()
    return len(rows)


# pairs whose history ran out before the BACKFILL_DAYS target (listed later
# than that); remembered per process so the hourly top-up doesn't re-ask
_history_exhausted = set()


def backfill_backwards(conn, pair: str, oldest: datetime, target: datetime) -> int:
    """Walk back from the oldest stored bar to target in 300-bar chunks.
    Stops early when Coinbase returns nothing older than the chunk's end,
    i.e. the pair's listing date has been reached."""
    log(f"[{pair}] history starts {oldest:%Y-%m-%d %H:%M}, BACKFILL_DAYS={BACKFILL_DAYS} "
        f"wants {target:%Y-%m-%d %H:%M} - backfilling backwards")
    inserted = 0
    cursor = oldest
    while cursor > target:
        chunk_start = max(cursor - timedelta(hours=300), target)
        try:
            rows = fetch_coinbase_candles(pair, chunk_start, cursor)
        except Exception as e:
            record_error(conn, f"coinbase-candles-back-{pair}", e)
            break
        if not any(int(r[0]) < cursor.timestamp() for r in rows):
            _history_exhausted.add(pair)
            log(f"[{pair}] no candles before {cursor:%Y-%m-%d %H:%M} - "
                f"that is the start of Coinbase history for this pair")
            break
        inserted += store_candles(conn, pair, rows)
        cursor = chunk_start
        time.sleep(0.35)  # stay far under public rate limits
    if inserted:
        log(f"[{pair}] backward backfill upserted: {inserted}")
    return inserted


def update_candles(conn, pair: str):
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    target = now - timedelta(days=BACKFILL_DAYS)
    lo, hi = conn.execute(
        "SELECT MIN(ts), MAX(ts) FROM candles WHERE pair = ?", (pair,)).fetchone()

    inserted = 0
    if hi is None:
        cursor = target
        log(f"[{pair}] no candles yet - backfilling {BACKFILL_DAYS} days")
    else:
        cursor = datetime.fromtimestamp(hi, tz=timezone.utc)
        oldest = datetime.fromtimestamp(lo, tz=timezone.utc)
        if oldest > target and pair not in _history_exhausted:
            inserted += backfill_backwards(conn, pair, oldest, target)

    while cursor < now:
        chunk_end = min(cursor + timedelta(hours=300), now)
        try:
            rows = fetch_coinbase_candles(pair, cursor, chunk_end)
        except Exception as e:
            record_error(conn, f"coinbase-candles-{pair}", e)
            return inserted
        inserted += store_candles(conn, pair, rows)
        cursor = chunk_end
        time.sleep(0.35)  # stay far under public rate limits
    if inserted:
        log(f"[{pair}] candles upserted: {inserted}")
    return inserted


# ------------------------------------------------------------ context feeds ---

def poll_kraken_futures(conn, ts: int):
    """Funding rate, predicted funding, open interest, perp spread (bps)."""
    data = http_json("https://futures.kraken.com/derivatives/api/v3/tickers")
    for t in data.get("tickers", []):
        pair = KRAKEN_PERP_MAP.get(t.get("symbol"))
        if not pair:
            continue
        put_context(conn, ts, "funding_rate", pair, t.get("fundingRate"))
        put_context(conn, ts, "funding_rate_pred", pair, t.get("fundingRatePrediction"))
        put_context(conn, ts, "open_interest", pair, t.get("openInterest"))
        bid, ask = t.get("bid"), t.get("ask")
        if bid and ask and (bid + ask) > 0:
            mid = (bid + ask) / 2.0
            put_context(conn, ts, "perp_spread_bps", pair, (ask - bid) / mid * 10000.0)
        put_context(conn, ts, "perp_mark_price", pair, t.get("markPrice"))
    conn.commit()


def poll_deribit_dvol(conn, ts: int):
    """DVOL implied-volatility index (annualized %, e.g. 55.3)."""
    end_ms = ts * 1000
    start_ms = (ts - 7200) * 1000
    for cur in DVOL_CURRENCIES:
        url = (
            "https://www.deribit.com/api/v2/public/get_volatility_index_data"
            f"?currency={cur}&resolution=3600&start_timestamp={start_ms}&end_timestamp={end_ms}"
        )
        data = http_json(url)
        candles = (data.get("result") or {}).get("data") or []
        if candles:
            # each entry: [ts_ms, open, high, low, close]
            put_context(conn, ts, "dvol", f"{cur}-USD", candles[-1][4])
    conn.commit()


def poll_orderbook_imbalance(conn, ts: int):
    """Bid/ask depth ratio within 1% of mid, from Coinbase public book.
    Value > 0.5 means more resting bid volume than ask volume."""
    for pair in PAIRS:
        url = (
            "https://api.coinbase.com/api/v3/brokerage/market/product_book"
            f"?product_id={pair}&limit=250"
        )
        try:
            data = http_json(url)
        except Exception as e:
            record_error(conn, f"coinbase-book-{pair}", e)
            continue
        book = data.get("pricebook") or {}
        bids = book.get("bids") or []
        asks = book.get("asks") or []
        if not bids or not asks:
            continue
        best_bid = float(bids[0]["price"])
        best_ask = float(asks[0]["price"])
        mid = (best_bid + best_ask) / 2.0
        lo, hi = mid * 0.99, mid * 1.01
        bid_vol = sum(float(b["size"]) for b in bids if float(b["price"]) >= lo)
        ask_vol = sum(float(a["size"]) for a in asks if float(a["price"]) <= hi)
        total = bid_vol + ask_vol
        if total > 0:
            put_context(conn, ts, "ob_imbalance_1pct", pair, bid_vol / total)
        put_context(conn, ts, "spot_spread_bps", pair, (best_ask - best_bid) / mid * 10000.0)
    conn.commit()


def poll_fear_greed(conn, ts: int):
    data = http_json("https://api.alternative.me/fng/?limit=1")
    entries = data.get("data") or []
    if entries:
        put_context(conn, ts, "fear_greed", "GLOBAL", entries[0].get("value"))
    conn.commit()


def poll_btc_dominance(conn, ts: int):
    data = http_json("https://api.coingecko.com/api/v3/global")
    pct = ((data.get("data") or {}).get("market_cap_percentage") or {}).get("btc")
    put_context(conn, ts, "btc_dominance", "GLOBAL", pct)
    conn.commit()


# -------------------------------------------------------------------- jobs ---

def parse_interval(spec: str) -> int:
    """'15m' / '1h' / '1d' / '7d' -> seconds."""
    units = {"m": 60, "h": 3600, "d": 86400}
    if len(spec) < 2 or spec[-1] not in units or not spec[:-1].isdigit() or int(spec[:-1]) < 1:
        raise ValueError(f"bad job interval {spec!r}: use e.g. 15m, 1h, 1d, 7d")
    return int(spec[:-1]) * units[spec[-1]]


WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def parse_weekly(spec: str):
    """'mon@06:00' -> (0, 6, 0): weekday (Monday = 0), hour, minute, UTC.
    'daily@02:00' -> (None, 2, 0): every day at that time."""
    day, _, hm = spec.partition("@")
    h, _, m = hm.partition(":")
    if day not in WEEKDAYS + ["daily"] or not (h.isdigit() and m.isdigit()) or int(h) > 23 or int(m) > 59:
        raise ValueError(f"bad weekly schedule {spec!r}: use e.g. mon@06:00 or daily@02:00 (UTC)")
    return (None if day == "daily" else WEEKDAYS.index(day)), int(h), int(m)


def parse_schedule(spec: str):
    """A job's schedule: (interval_s, weekly) where weekly is None for an
    interval ('15m', '1h', '1d', '7d') or (weekday, hour, minute) UTC for a
    fixed weekly time ('mon@06:00'). AFTER_CANDLES -> (CANDLE_INTERVAL_S,
    AFTER_CANDLES): never due on its own, started by candle_pass."""
    if spec == AFTER_CANDLES:
        return CANDLE_INTERVAL_S, AFTER_CANDLES
    if "@" in spec:
        w = parse_weekly(spec)
        return (86400 if w[0] is None else 7 * 86400), w
    return parse_interval(spec), None


def last_weekly_slot(now: float, weekly) -> float:
    """Unix ts of the latest weekday hh:mm UTC at or before now."""
    wd, h, m = weekly
    t = datetime.fromtimestamp(now, timezone.utc).replace(hour=h, minute=m, second=0, microsecond=0)
    if wd is None:                                   # daily@hh:mm
        return (t - timedelta(days=1) if t.timestamp() > now else t).timestamp()
    t -= timedelta(days=(t.weekday() - wd) % 7)
    if t.timestamp() > now:
        t -= timedelta(days=7)
    return t.timestamp()


class JobRunner:
    """Starts due jobs as child processes (python -u <script> <args>, cwd =
    app dir) and checks on them; the collector loop calls step() every pass.
    step() never raises and never waits on a job, so a crash, a hang or a
    long adversary run cannot stop or stall candle and context collection.

    - one process per job at a time; different jobs may overlap
    - last_run is set when a job STARTS: a failing job retries after one full
      interval, not every pass
    - stdout + stderr of the latest run -> <log_dir>/<name>.log
    - non-zero exit, a timeout (process killed) or a failure to start ->
      poll_errors with source 'job-<name>' and the tail of the log"""

    def __init__(self, conn, specs=None, app_dir=None, log_dir=None, db_path=None):
        self.conn = conn
        self.specs = {}
        for name, interval, command, timeout in (JOB_SPECS if specs is None else specs):
            iv, weekly = parse_schedule(interval)
            self.specs[name] = {"interval": iv, "weekly": weekly, "spec": interval,
                                "command": command, "timeout": timeout}
        self.app_dir = app_dir or os.path.dirname(os.path.abspath(__file__))
        self.log_dir = log_dir or JOB_LOG_DIR
        self.env = {**os.environ, "FORGE_DB": db_path or DB_PATH}
        self.running = {}          # name -> (Popen, started, log file)
        self.ensure_table()

    def ensure_table(self):
        self.conn.execute("""CREATE TABLE IF NOT EXISTS jobs (
            name TEXT PRIMARY KEY,
            cron_like_interval TEXT,        -- 15m / 1h / 1d / 7d / mon@06:00 (UTC)
            command TEXT,                   -- script in app/ + args
            enabled INTEGER DEFAULT 1,      -- set 0 by hand to pause a job
            last_run INTEGER,               -- unix ts the latest run STARTED
            last_exit INTEGER,              -- exit code; -9 = killed on timeout
            last_duration_s REAL,
            last_error TEXT
        )""")
        for name, s in self.specs.items():
            self.conn.execute(
                "INSERT INTO jobs (name, cron_like_interval, command) VALUES (?, ?, ?)"
                " ON CONFLICT(name) DO UPDATE SET cron_like_interval=excluded.cron_like_interval,"
                " command=excluded.command", (name, s["spec"], s["command"]))
        self.conn.commit()

    def _tail(self, name, n=400):
        try:
            with open(os.path.join(self.log_dir, f"{name}.log"), "rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - n))
                return f.read().decode("utf-8", "replace").strip()
        except OSError:
            return ""

    def _finish(self, name, now, code, why=None):
        proc, started, fh = self.running.pop(name)
        fh.close()
        err = None
        if why or code != 0:
            err = f"{why or f'exit {code}'}: {self._tail(name)}"
            safe_record_error(self.conn, f"job-{name}", RuntimeError(err))
        else:
            log(f"job {name} done in {now - started:.0f}s")
        self.conn.execute("UPDATE jobs SET last_exit=?, last_duration_s=?, last_error=? WHERE name=?",
                          (code, round(now - started, 1), err and err[:500], name))
        self.conn.commit()

    def trigger(self, name, args="", now=None):
        """Start a chained job now (if it is enabled and not still running).
        Returns True if it started. Never raises."""
        now = time.time() if now is None else now
        try:
            row = self.conn.execute("SELECT enabled FROM jobs WHERE name=?", (name,)).fetchone()
            if name not in self.specs or name in self.running or not (row and row[0]):
                return False
            self._start(name, now, args)
            return True
        except Exception as e:
            safe_record_error(self.conn, f"job-{name}", RuntimeError(f"could not start: {e}"))
            return False

    def _start(self, name, now, args=""):
        s = self.specs[name]
        self.conn.execute("UPDATE jobs SET last_run=? WHERE name=?", (int(now), name))
        self.conn.commit()
        os.makedirs(self.log_dir, exist_ok=True)
        fh = open(os.path.join(self.log_dir, f"{name}.log"), "w", encoding="utf-8")
        try:
            fh.write(f"# {datetime.now(timezone.utc).isoformat()} {s['command']} {args}".rstrip() + "\n")
            fh.flush()
            proc = subprocess.Popen([sys.executable, "-u"] + s["command"].split() + args.split(),
                                    cwd=self.app_dir, env=self.env, stdin=subprocess.DEVNULL,
                                    stdout=fh, stderr=subprocess.STDOUT)
        except Exception:
            fh.close()
            raise
        self.running[name] = (proc, now, fh)
        log(f"job {name} started: {s['command']} {args}".rstrip())

    def step(self, now=None):
        now = time.time() if now is None else now
        for name in list(self.running):
            try:
                proc, started, _ = self.running[name]
                code = proc.poll()
                if code is not None:
                    self._finish(name, now, code)
                elif now - started > self.specs[name]["timeout"]:
                    proc.kill()
                    proc.wait(timeout=30)
                    self._finish(name, now, -9,
                                 f"timed out after {self.specs[name]['timeout']}s, killed")
            except Exception as e:
                safe_record_error(self.conn, f"job-{name}", e)
        try:
            rows = self.conn.execute("SELECT name, enabled, last_run FROM jobs").fetchall()
        except Exception as e:
            safe_record_error(self.conn, "jobs", e)
            return
        for name, enabled, last_run in rows:
            if name not in self.specs or name in self.running or not enabled:
                continue
            weekly = self.specs[name]["weekly"]
            if weekly == AFTER_CANDLES:
                continue                     # only trigger() starts it
            if weekly is not None:
                # due once per slot; a job never run (or a missed slot) runs at once
                if last_run is not None and last_run >= last_weekly_slot(now, weekly):
                    continue
            elif last_run is not None and now - last_run < self.specs[name]["interval"]:
                continue
            try:
                self._start(name, now)
            except Exception as e:
                safe_record_error(self.conn, f"job-{name}", RuntimeError(f"could not start: {e}"))


# -------------------------------------------------------------------- main ---

def heartbeat(conn, loop_count, started_at, chash, now=None):
    """P7.9: one row, rewritten at the end of every loop pass, so the
    dashboard can tell a running collector from a stopped one."""
    conn.execute("""CREATE TABLE IF NOT EXISTS heartbeat (
        role TEXT PRIMARY KEY, ts INTEGER, loop_count INTEGER, code_hash TEXT,
        started_at INTEGER, loop_sleep_s INTEGER)""")
    conn.execute("INSERT OR REPLACE INTO heartbeat VALUES ('collector', ?, ?, ?, ?, ?)",
                 (int(time.time() if now is None else now), loop_count, chash, int(started_at), LOOP_SLEEP_S))
    conn.commit()


def candle_due(now, last_candle):
    """The hourly top-up is due CANDLE_SETTLE_S after each top of the hour
    (P4.6: so the bar that just closed is fetched whole, and the forward
    signals go out a minute after the close, not up to an hour later), and
    at once on start-up."""
    if last_candle == 0:
        return True
    slot = (now - CANDLE_SETTLE_S) // CANDLE_INTERVAL_S
    return slot > (last_candle - CANDLE_SETTLE_S) // CANDLE_INTERVAL_S


def candle_pass(conn, pairs, jobs=None, update=None):
    """Top up every pair, then, only after each top-up has returned (its
    rows committed by store_candles), chain the forward signals for the pairs
    that succeeded. A pair whose top-up failed is not evaluated this hour.
    Returns the pairs that succeeded."""
    update = update or update_candles
    ok = []
    for pair in pairs:
        try:
            update(conn, pair)
            ok.append(pair)
        except Exception as e:      # e.g. a job held the write lock > DB_TIMEOUT_S
            safe_record_error(conn, f"candles-{pair}", e)
    if ok and jobs is not None:
        jobs.trigger("live_signals", "--pairs " + ",".join(ok))
    return ok


def main():
    log(f"StrategyForge A-1 starting. pairs={PAIRS} backfill_days={BACKFILL_DAYS}")
    warn_if_pairs_env()
    conn = db()
    chash = "unknown"
    try:                                   # which code this image runs, for the dashboard's stale-code banner
        import code_version
        code_version.record(conn, "collector")
        chash = code_version.code_hash(code_version.fingerprint())
    except Exception as e:                 # noqa: BLE001 — never stop the collector over it
        safe_record_error(conn, "code-version", e)
    started_at, loop_count = time.time(), 0

    last_candle = 0.0
    last_ctx = 0.0
    last_slow = 0.0
    announced = False
    jobs = None

    while True:
        now = time.time()
        ts = int(now)

        if candle_due(now, last_candle):
            if jobs is None:
                try:
                    jobs = JobRunner(conn)
                except Exception as e:
                    safe_record_error(conn, "jobs", e)
            candle_pass(conn, PAIRS, jobs)
            last_candle = now
            if not announced:
                n = conn.execute("SELECT COUNT(*) FROM candles").fetchone()[0]
                log(f"initial candle store: {n} rows")
                ntfy(f"StrategyForge online. Candle store: {n} rows across {len(PAIRS)} pairs.")
                announced = True

        if now - last_ctx >= CONTEXT_INTERVAL_S or last_ctx == 0:
            for name, fn in (
                ("kraken-futures", poll_kraken_futures),
                ("deribit-dvol", poll_deribit_dvol),
                ("coinbase-book", poll_orderbook_imbalance),
            ):
                try:
                    fn(conn, ts)
                except Exception as e:
                    record_error(conn, name, e)
            last_ctx = now
            log("context poll complete")

        if now - last_slow >= SLOW_INTERVAL_S or last_slow == 0:
            for name, fn in (
                ("fear-greed", poll_fear_greed),
                ("btc-dominance", poll_btc_dominance),
            ):
                try:
                    fn(conn, ts)
                except Exception as e:
                    record_error(conn, name, e)
            last_slow = now

        # jobs start only after the first candle top-up, so they see fresh bars
        try:
            if jobs is None:
                jobs = JobRunner(conn)
            jobs.step()
        except Exception as e:
            safe_record_error(conn, "jobs", e)

        loop_count += 1
        try:
            heartbeat(conn, loop_count, started_at, chash)
        except Exception as e:             # a held write lock must not stop the loop
            safe_record_error(conn, "heartbeat", e)
        time.sleep(LOOP_SLEEP_S)


if __name__ == "__main__":
    main()