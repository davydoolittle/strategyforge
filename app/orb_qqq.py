"""
StrategyForge Phase 21 (V2_PROMPT 8q, RESEARCH_BACKLOG B25): one pre-registered
test of a QQQ opening-range breakout on 5-minute SIP bars, 2016-01-04 to
2026-12-29. The rule, the costs and the pass are 8q's, approved 2026-12-31.
Nothing is tuned here. Nothing here writes to forge.db. The only output is one
result file, and a second run is refused.

  python orb_qqq.py --run       # once: writes data/reports/p21_orb_qqq.json
  python orb_qqq.py --report    # print the stored result
"""

import argparse
import hashlib
import json
import os
import statistics
import sys
from datetime import date, datetime, timezone

import eq_bars_5m
import stocks
import validation

SYMBOL = "QQQ"
FIRST, LAST = date(2016, 1, 4), date(2026, 12, 29)
VOL_LOOKBACK = 14
LIVE_FROM, LIVE_TO = (9, 35), (11, 25)        # the stop order's live bars (valid to 11:30)
EXIT_BAR = (15, 55)                           # exit at this bar's open
RISK = 0.01
MAX_NOTIONAL = 4.0
STOP_FILL_BP, EXIT_BP = 2.0, 1.0
MIN_TRADES = 300
PSR_BAR = 0.95
HALF_END = date(2019, 12, 31)                 # 2016-2019: condition 2's half
# NYSE 13:00 closes inside the window (8q rule 9)
EARLY_CLOSE = frozenset(date.fromisoformat(d) for d in (
    "2016-11-25",
    "2017-07-03", "2017-11-24",
    "2018-07-03", "2018-11-23", "2018-12-24",
    "2019-07-03", "2019-11-29", "2019-12-24",
    "2020-11-27", "2020-12-24",
    "2021-11-26",
    "2022-11-25",
    "2023-07-03", "2023-11-24",
    "2024-07-03", "2024-11-29", "2024-12-24",
    "2025-07-03", "2025-11-28", "2025-12-24",
    "2026-11-27", "2026-12-24"))
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "reports", "p21_orb_qqq.json")


# ------------------------------------------------------------------ data ---

def load_sessions(conn):
    """{date: [(hh, mm, open, high, low, close, volume), ...]} in time order, plus a hash of the rows read."""
    lo = int(datetime(FIRST.year, FIRST.month, FIRST.day, tzinfo=timezone.utc).timestamp())
    hi = int(datetime(LAST.year, LAST.month, LAST.day, 23, 59, tzinfo=timezone.utc).timestamp())
    rows = conn.execute("SELECT ts, open, high, low, close, volume FROM eq_bars_5m WHERE symbol=? AND ts BETWEEN ? AND ?"
                        " ORDER BY ts", (SYMBOL, lo, hi)).fetchall()
    h = hashlib.sha256()
    out = {}
    for r in rows:
        h.update(repr(r).encode())
        t = datetime.fromtimestamp(r[0], timezone.utc).astimezone(eq_bars_5m.NY)
        out.setdefault(t.date(), []).append((t.hour, t.minute, *r[1:]))
    return out, h.hexdigest(), len(rows)


# ------------------------------------------------------------------ rule ---

def session_trade(bars, avg_vol, cost_x=1.0):
    """One session's trade, or None. bars: [(hh, mm, o, h, l, c, v)]. avg_vol: the
    previous 14 sessions' mean 09:30 volume. Returns a dict with dir, entry, stop,
    exit, how ('stop' | 'time'), and the per-unit cost fractions."""
    by = {(b[0], b[1]): b for b in bars}
    first = by.get((9, 30))
    if first is None or EXIT_BAR not in by:
        return None
    _, _, o, h, l, c, v = first
    if c == o or v < avg_vol:
        return None
    side = 1 if c > o else -1
    level, stop = (h, l) if side == 1 else (l, h)
    entry = None
    for b in bars:
        hm = (b[0], b[1])
        if hm < LIVE_FROM or hm >= EXIT_BAR:
            continue
        bo, bh, bl = b[2], b[3], b[4]
        if entry is None:
            if hm > LIVE_TO:
                return None                                    # never filled by 11:30
            hit = bh >= level if side == 1 else bl <= level
            if not hit:
                continue
            entry = max(bo, level) if side == 1 else min(bo, level)
            if (bl <= stop) if side == 1 else (bh >= stop):    # same bar reaches the stop: worst case
                return _trade(side, entry, stop, stop, "stop", cost_x)
            continue
        if (bl <= stop) if side == 1 else (bh >= stop):
            px = min(bo, stop) if side == 1 else max(bo, stop)
            return _trade(side, entry, stop, px, "stop", cost_x)
    if entry is None:
        return None
    return _trade(side, entry, stop, by[EXIT_BAR][2], "time", cost_x)


def _trade(side, entry, stop, exit_px, how, cost_x):
    return {"dir": side, "entry": entry, "stop": stop, "exit": exit_px, "how": how,
            "entry_cost": STOP_FILL_BP * cost_x / 1e4,
            "exit_cost": (STOP_FILL_BP if how == "stop" else EXIT_BP) * cost_x / 1e4}


def size(equity, t):
    risk_per = abs(t["entry"] - t["stop"])
    qty = RISK * equity / risk_per if risk_per > 0 else float("inf")
    return min(qty, MAX_NOTIONAL * equity / t["entry"])


def simulate(sessions, cost_x=1.0, sides=(1, -1)):
    """Daily net returns for every session (0 without a trade), and the trades.
    sides: which trades count (information-only long/short splits)."""
    days = sorted(sessions)
    vols, rets, trades, skipped = [], [], [], {"early_close": 0, "missing_bar": 0}
    equity = 1.0
    for d in days:
        bars = sessions[d]
        first = next((b for b in bars if (b[0], b[1]) == (9, 30)), None)
        r = 0.0
        if len(vols) >= VOL_LOOKBACK:
            avg = statistics.mean(vols[-VOL_LOOKBACK:])
            if d in EARLY_CLOSE:
                skipped["early_close"] += 1
            elif first is None or not any((b[0], b[1]) == EXIT_BAR for b in bars):
                skipped["missing_bar"] += 1
            else:
                t = session_trade(bars, avg, cost_x)
                if t and t["dir"] in sides:
                    q = size(equity, t)
                    gross = q * (t["exit"] - t["entry"]) * t["dir"]
                    cost = q * (t["entry"] * t["entry_cost"] + t["exit"] * t["exit_cost"])
                    pnl = gross - cost
                    r = pnl / equity
                    trades.append({"day": d.isoformat(), **t, "qty_frac": q * t["entry"] / equity, "ret": r,
                                   "R": pnl / (q * abs(t["entry"] - t["stop"]))})
        if first is not None:
            vols.append(first[6])
        rets.append((d, r))
        equity *= 1 + r
    return rets, trades, skipped


# --------------------------------------------------------------- verdict ---

def psr(rs):
    n = len(rs)
    if n < 3:
        return None, None
    m, sd = statistics.mean(rs), statistics.pstdev(rs)
    if sd <= 0:
        return None, None
    skew = sum((x - m) ** 3 for x in rs) / n / sd ** 3
    kurt = sum((x - m) ** 4 for x in rs) / n / sd ** 4
    return m / sd, validation.probabilistic_sharpe(m / sd, n, skew, kurt, 0.0)


def verdict(rets, trades):
    full = [r for _, r in rets]
    first_half = [r for d, r in rets if d <= HALF_END]
    sr, p = psr(full)
    mean_h1 = statistics.mean(first_half) if first_half else None
    if len(trades) < MIN_TRADES:
        v = "NOT TESTABLE"
    else:
        v = "PASS" if (p is not None and p >= PSR_BAR and mean_h1 is not None and mean_h1 > 0) else "FAIL"
    return {"verdict": v, "n_trades": len(trades), "n_sessions": len(full), "daily_sharpe": sr, "psr": p,
            "mean_daily_2016_2019": mean_h1, "cond1_psr_ge_095": p is not None and p >= PSR_BAR,
            "cond2_h1_mean_gt_0": mean_h1 is not None and mean_h1 > 0}


def day_closes(sessions):
    """The close of the last regular bar of each session (12:55 on early-close days), for the hold comparison."""
    out = {}
    for d, bars in sessions.items():
        last = (12, 55) if d in EARLY_CLOSE else (15, 55)
        keep = [b for b in bars if (b[0], b[1]) <= last]
        if keep:
            out[d] = keep[-1][5]
    return out


def information(sessions, rets, trades):
    full = dict(rets)
    halves = {"2016_2019": [r for d, r in rets if d <= HALF_END], "2020_2026": [r for d, r in rets if d > HALF_END]}
    info = {f"psr_{k}": psr(v)[1] for k, v in halves.items()}
    info["mean_daily_2020_2026"] = statistics.mean(halves["2020_2026"]) if halves["2020_2026"] else None
    r2, t2, _ = simulate(sessions, cost_x=2.0)
    info["psr_doubled_costs"] = psr([r for _, r in r2])[1]
    for name, sides in (("longs_only", (1,)), ("shorts_only", (-1,))):
        rs, ts, _ = simulate(sessions, sides=sides)
        info[f"psr_{name}"], info[f"n_{name}"] = psr([r for _, r in rs])[1], len(ts)
    closes = day_closes(sessions)
    days = sorted(closes)
    excess = [full[d] - (closes[d] / closes[p] - 1) for p, d in zip(days, days[1:])]
    info["psr_excess_vs_hold"] = psr(excess)[1]
    eq = 1.0
    for _, r in rets:
        eq *= 1 + r
    info["total_return"] = eq - 1
    info["hold_return"] = closes[days[-1]] / closes[days[0]] - 1 if days else None
    pnl = sorted((t["ret"] for t in trades), reverse=True)
    info["top10_share_of_sum"] = sum(pnl[:10]) / sum(pnl) if pnl and sum(pnl) > 0 else None
    info["median_R"] = statistics.median(t["R"] for t in trades) if trades else None
    info["stopped_share"] = sum(t["how"] == "stop" for t in trades) / len(trades) if trades else None
    return info


# ------------------------------------------------------------------- CLI ---

def run(conn, out=OUT, log=print):
    if os.path.exists(out):
        raise SystemExit(f"{out} exists: 8q is run once. The stored result stands.")
    sessions, digest, n_rows = load_sessions(conn)
    rets, trades, skipped = simulate(sessions)
    res = {"registration": "V2_PROMPT 8q (Phase 21, B25), approved 2026-12-31",
           "run_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "data": {"symbol": SYMBOL, "first": FIRST.isoformat(), "last": LAST.isoformat(), "rows": n_rows,
                    "sha256": digest, "sessions": len(sessions)},
           "skipped": skipped, **verdict(rets, trades), "information_only": information(sessions, rets, trades)}
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        json.dump(res, f, indent=2)
    log(json.dumps(res, indent=2))
    return res


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", action="store_true")
    g.add_argument("--report", action="store_true")
    a = ap.parse_args(argv)
    if a.run:
        run(stocks.connect(ro=True))
        return 0
    if not os.path.exists(OUT):
        print("not run yet")
        return 1
    print(open(OUT).read())
    return 0


if __name__ == "__main__":
    sys.exit(main_cli())
