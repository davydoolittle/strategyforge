"""
StrategyForge engine — the EXECUTION half of a backtest (P5.2).

Which bars are long/short entries is a strategy family's job
(app/strategies/, picked by cfg["family"], default SMRT Trap-Aware V4.1).
Everything that turns a signal into a trade is here and is the same for
every family: signal on bar close, fill at the next open (+ fill_delay_bars),
tick slippage, percent commission, risk-% sizing, ATR stop + R:R target or
ATR trailing, reverse on opposite, history_start_ts warmup pinning, forced
signals= (paper.py), the cfg["filters"] feature hook, and the entries /
open_position / pending_entry outputs. 1h native, 4h by aggregation.

Sessions (P9.2): a pair with no row in `instruments` is 'crypto', 24/7, costs
from cfg, exactly as before. A 'us_equity' row switches on:
  * daily bars only, and no weekend or unfinished bar. Bars exist only on
    trading days, so a Friday signal fills at Monday's open, or Tuesday's
    after a holiday.
  * costs from the instrument, whatever cfg says: commission 0, slippage
    spread_bps * slippage_frac as a fraction of price, because a fixed cent is
    a different cost on every adjusted price. cfg["cost_x"] scales it (A5).
  * notional capped at max_leverage * equity (default 2, Reg-T): risk sizing
    on a tight stop in a low-vol ETF would otherwise borrow without limit.
A stop gapped through at the open fills at the open, in both sessions. A
target gapped through fills at the target: a real limit fills better, so this
understates winners slightly.

V4.1 is still validated at 73/87 exact trade matches vs TradingView, and
tests/test_regression.py holds every stored result to the cent.

CLI:
  python engine.py --pair BTC-USD --start 2024-09-02 --end 2026-09-01 [--trailing] [--tf 4h]
  python engine.py --family core ...
"""

import argparse
import json
import os
import sqlite3
from bisect import bisect_left
from datetime import datetime, timezone

import strategies
# indicator maths lives in indicators.py; re-exported so engine.ema() etc. keep working
from indicators import (atr, dmi, donchian_prev, ema, htf_confirmed, rma, rsi,  # noqa: F401
                        sma, true_range, vwap_daily)

DB_PATH = os.environ.get("FORGE_DB", "/data/forge.db")
WARMUP_BARS = 300


def default_cfg(family=strategies.DEFAULT_FAMILY):
    return strategies.get(family).default_cfg()


# ------------------------------ data ---------------------------------------

def instrument(conn, pair):
    """The pair's `instruments` row as a dict, or None for a 24/7 crypto pair.
    An ETF whose row has no costs fails here: falling back would price it on
    crypto costs. Crypto never reads those columns, so it runs on any schema."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='instruments'"
                        ).fetchone():
        return None
    cur = conn.execute("SELECT * FROM instruments WHERE symbol=?", (pair,))
    row = cur.fetchone()
    if row is None:
        return None
    inst = dict(zip((d[0] for d in cur.description), row))
    if inst["session"] != "us_equity":
        raise ValueError(f"{pair}: unknown session {inst['session']}")
    if inst.get("spread_bps") is None:
        raise ValueError(f"{pair}: no spread_bps in instruments, run equities.py --report")
    return inst


def check_session_bars(pair, ts, tf_seconds):
    if tf_seconds != 86400:
        raise ValueError(f"{pair}: us_equity needs daily bars, got tf_seconds={tf_seconds}")
    today = datetime.now(timezone.utc).date()
    for t in ts:
        day = datetime.fromtimestamp(t, tz=timezone.utc)
        if t % 86400 or day.weekday() >= 5 or day.date() >= today:
            raise ValueError(f"{pair}: {day} is not a finished trading day")


# Phase 17 part C2: 5-minute US stock bars (stocks.db eq_bars_5m, regular hours),
# picked by tf_seconds == INTRADAY_TF. Costs: the symbol's `instruments` row if it
# has costs (QQQ), else QQQ's spread and slippage (the tracker's stock rows carry no
# costs, and filling them in would put the stocks in the ETF code paths). Commission 0, Reg-T leverage 2.
# Positions may be held overnight; a stop gapped through at the open fills at the open.
INTRADAY_TF = 300
INTRADAY_COST_PROXY = "QQQ"


def intraday_instrument(conn, pair):
    """The symbol's row if it carries costs (QQQ); else QQQ's costs. The tracker's
    stock rows have no spread_bps, and the engine never prices on crypto costs."""
    try:
        inst = instrument(conn, pair)
    except ValueError:
        inst = None                                     # a row without costs
    inst = inst or instrument(conn, INTRADAY_COST_PROXY)
    if inst is None:
        raise ValueError(f"{pair}: 5m bars need costs: no instruments row for {pair} or {INTRADAY_COST_PROXY}")
    return {**inst, "symbol": pair, "session": "us_equity_5m"}


def load_intraday(pair, end_ts, start_ts=None, stocks_conn=None):
    import stocks                     # here, not at top: stocks imports main
    c = stocks_conn or stocks.connect(ro=True)
    rows = c.execute("SELECT ts, open, high, low, close, volume FROM eq_bars_5m WHERE symbol=? AND ts<=? AND ts>=?"
                     " ORDER BY ts", (pair, end_ts, start_ts or 0)).fetchall()
    if not rows:
        raise RuntimeError(f"no 5m bars for {pair}")
    return tuple([r[k] for r in rows] for k in range(6))


def check_intraday_bars(pair, ts, now=None):
    import eq_bars_5m
    now = now if now is not None else datetime.now(timezone.utc).timestamp()
    for t in ts:
        if not eq_bars_5m.regular(t) or t + INTRADAY_TF > now:
            raise ValueError(f"{pair}: {datetime.fromtimestamp(t, tz=timezone.utc)} is not a finished regular-hours bar")


def session_pairs(conn, pair):
    """Pairs in candles trading the same session as `pair`, itself included, so
    a crypto cross-check never reaches an ETF or the reverse (P9.1)."""
    if "session" not in {r[1] for r in conn.execute("PRAGMA table_info(candles)")}:
        return [r[0] for r in conn.execute("SELECT DISTINCT pair FROM candles ORDER BY pair")]
    return [r[0] for r in conn.execute(
        "SELECT DISTINCT pair FROM candles WHERE session ="
        " (SELECT session FROM candles WHERE pair=? LIMIT 1) ORDER BY pair", (pair,))]


def load_candles(conn, pair, end_ts, tf_seconds=3600, start_ts=None, snapshot=None):
    """snapshot (P9.3): read a frozen copy from bar_snapshots instead. A new
    dividend re-bases adjusted bars, so an ETF candidate names its snapshot in
    cfg["bars_snapshot"] and keeps reproducing after candles are refreshed."""
    source, args = "candles WHERE", ()
    if snapshot:
        source, args = "bar_snapshots WHERE snapshot = ? AND", (snapshot,)
    rows = conn.execute(
        f"SELECT ts, open, high, low, close, volume FROM {source}"
        " pair = ? AND ts <= ? AND ts >= ? ORDER BY ts",
        (*args, pair, end_ts, start_ts if start_ts is not None else 0),
    ).fetchall()
    if not rows:
        raise RuntimeError(f"no candles for {pair}" + (f" in snapshot {snapshot}" if snapshot else ""))
    if tf_seconds == 3600:
        return ([r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows],
                [r[3] for r in rows], [r[4] for r in rows], [r[5] for r in rows])
    buckets = {}
    order = []
    for r in rows:
        b = r[0] // tf_seconds * tf_seconds
        if b not in buckets:
            buckets[b] = [r[1], r[2], r[3], r[4], r[5]]
            order.append(b)
        else:
            agg = buckets[b]
            agg[1] = max(agg[1], r[2])
            agg[2] = min(agg[2], r[3])
            agg[3] = r[4]
            agg[4] += r[5]
    ts = order
    return (ts,
            [buckets[b][0] for b in ts], [buckets[b][1] for b in ts],
            [buckets[b][2] for b in ts], [buckets[b][3] for b in ts],
            [buckets[b][4] for b in ts])


# ------------------------------ backtest -----------------------------------

def trend_before(days, states, bar_ts):
    """Phase 16: the trend state of the latest day strictly before bar_ts's UTC
    day (days sorted ISO dates), or None if there is none yet."""
    day = datetime.fromtimestamp(bar_ts, tz=timezone.utc).date().isoformat()
    k = bisect_left(days, day) - 1
    return states[k] if k >= 0 else None


def gated(long_sig, short_sig, state):
    """Phase 16's gate: longs only in Bull, shorts only in Bear, nothing in Flat
    or before the trend exists. Exits are never gated."""
    return long_sig and state == "Bull", short_sig and state == "Bear"


def backtest(conn, pair, cfg, start_iso, end_iso, tf_seconds=3600, signals=None):
    """Run cfg's strategy family with the given cfg. Returns stats + trades.

    signals (default None = the strategy's own): {bar_ts: "long"|"short"}
    replaces the entry signals, so paper.py can drive positions from the
    TradingView alerts. Fills, sizing, stops, targets, trailing and flips are
    unchanged; a signal on the side already held is ignored, as in Pine."""
    fam = strategies.for_cfg(cfg)    # an unknown family fails before any work
    intraday = tf_seconds == INTRADAY_TF
    inst = intraday_instrument(conn, pair) if intraday else instrument(conn, pair)
    start_ts = int(datetime.fromisoformat(start_iso).replace(tzinfo=timezone.utc).timestamp())
    end_ts = int(datetime.fromisoformat(end_iso).replace(tzinfo=timezone.utc).timestamp())
    # cfg["history_start_ts"] (default None = all history): ignore candles
    # before it, so indicator warmup is the same as when a candidate's windows
    # were pinned even after older candles are backfilled.
    if intraday:
        ts, o, h, l, c, v = load_intraday(pair, end_ts, cfg.get("history_start_ts"))
        check_intraday_bars(pair, ts)
    else:
        ts, o, h, l, c, v = load_candles(conn, pair, end_ts, tf_seconds,
                                         cfg.get("history_start_ts"), cfg.get("bars_snapshot"))
        if inst:
            check_session_bars(pair, ts, tf_seconds)

    n = len(ts)
    # stops and the trailing distance are sized from this ATR for every family
    atr_v = atr(h, l, c, cfg["atr_len"])
    # first bar a signal is asked for: past warmup and inside [start, end]
    from_i = WARMUP_BARS
    while from_i < n and ts[from_i] < start_ts:
        from_i += 1
    if signals is None:
        sig = fam.signals({"ts": ts, "open": o, "high": h, "low": l, "close": c, "volume": v,
                           "atr": atr_v, "from_i": from_i}, cfg)
    # Phase 17 part C, both off unless asked for (no existing family uses them):
    # a family's exit_signals() -> (exit_long, exit_short) per bar closes an open
    # position at the next open; cfg["max_hold_bars"] = H closes it at the open
    # H bars after its entry. An entry or reversal signal on the same bar wins.
    exit_sig = None
    if signals is None and hasattr(fam, "exit_signals"):
        exit_sig = fam.exit_signals({"ts": ts, "open": o, "high": h, "low": l, "close": c, "volume": v,
                                     "atr": atr_v, "from_i": from_i}, cfg)
    max_hold = cfg.get("max_hold_bars")

    tick = inst["tick_size"] if inst else cfg["tick_size"]
    slip = 0.0 if inst else cfg["slippage_ticks"] * tick
    slip_rate = (inst["spread_bps"] * inst["slippage_frac"] * cfg.get("cost_x", 1.0) / 10000.0
                 if inst else 0.0)
    comm = (inst["commission_pct"] if inst else cfg["commission_pct"]) / 100.0
    trailing = cfg.get("use_trailing", False)

    # cfg["swing_stop"] (P19.0, default none): {"n": 20, "buffer_atr": 0.5}. The stop sits
    # buffer_atr x ATR beyond the extreme of the n bars up to and including the signal bar,
    # never closer to the fill than buffer_atr x ATR. Target and sizing follow the new distance.
    swing = cfg.get("swing_stop")
    if swing and set(swing) != {"n", "buffer_atr"}:
        raise ValueError(f"swing_stop needs exactly 'n' and 'buffer_atr': {swing!r}")

    def swing_dist(kind, entry_px, pend):
        j, a = pend["sig_i"], pend["atr"]
        lo_j = max(0, j - swing["n"] + 1)
        if kind == "long":
            d = entry_px - (min(l[lo_j:j + 1]) - swing["buffer_atr"] * a)
        else:
            d = (max(h[lo_j:j + 1]) + swing["buffer_atr"] * a) - entry_px
        return max(d, swing["buffer_atr"] * a)
    trail_atr = cfg.get("trail_atr", 0.0)

    equity = cfg["initial_capital"]
    trades = []
    # every entry DECISION (signal on bar close + position allows it), filled
    # or not by the end of the run. This is the bar where the Pine export
    # calls strategy.entry() and alert(); paper.py reconciles against it.
    entries = []
    pos = None
    pending = None

    # cfg["filters"] (P3.1, default none): shadow features that must hold at
    # the signal bar. Features are only computed when a signal would fire.
    filters = cfg.get("filters") or []
    fc = None

    def filters_pass(i):
        nonlocal fc
        import features  # here, not at top: features imports engine
        if fc is None:
            features.validate_filters(filters)
            fc = features.FeatureComputer(conn, pair, tf_seconds,
                                          cfg.get("history_start_ts"), end_ts)
        return features.check_filters(fc, filters, ts[i])

    # cfg["trend_gate"] (Phase 16, default none): {"market": "BTC-USD"}. A long
    # entry only while that market's dashboard trend (market_trend.py) is Bull,
    # a short only while it is Bear, none while Flat or still warming up. The
    # trend is the one of the last COMPLETED UTC day before the signal bar's.
    gate = cfg.get("trend_gate")
    gate_days = gate_states = None

    def gate_state(i):
        """The latest trend state dated strictly before bar i's UTC day."""
        nonlocal gate_days, gate_states
        if gate_days is None:
            import market_trend  # here, not at top: keeps engine's imports light
            if set(gate) != {"market"}:
                raise ValueError(f"trend_gate needs exactly 'market': {gate!r}")
            m = gate["market"]
            session = "crypto" if instrument(conn, m) is None else "us_equity"
            rows = market_trend.states(market_trend.daily_closes(conn, m, session))
            gate_days, gate_states = [r[0] for r in rows], [r[4] for r in rows]
        return trend_before(gate_days, gate_states, ts[i])

    def bar_signals(i):
        long_sig, short_sig = sig[i]
        if filters and (long_sig or short_sig) and not filters_pass(i):
            return False, False
        if gate and (long_sig or short_sig):
            long_sig, short_sig = gated(long_sig, short_sig, gate_state(i))
        return long_sig, short_sig

    def slip_at(px):
        return slip + px * slip_rate

    def close_position(exit_price, exit_ts, reason, is_market):
        nonlocal equity, pos
        px = exit_price
        if is_market or reason in ("stop", "trail"):
            px = px - slip_at(px) if pos["dir"] == "long" else px + slip_at(px)
        gross = (px - pos["entry"]) * pos["qty"] if pos["dir"] == "long" else (pos["entry"] - px) * pos["qty"]
        fees = (pos["entry"] * pos["qty"] + px * pos["qty"]) * comm
        pnl = gross - fees
        equity += pnl
        trades.append({
            "dir": pos["dir"], "qty": pos["qty"],
            "entry_ts": pos["entry_ts"], "entry": pos["entry"],
            "signal_ts": pos["signal_ts"],
            "exit_ts": exit_ts, "exit": px, "reason": reason, "pnl": pnl,
        })
        pos = None

    for i in range(WARMUP_BARS, n):
        bar_open_ts = ts[i]

        if pending is not None and pending.get("wait", 0) > 0:
            # validation.lookahead_shift: hold the fill back N extra bars.
            # cfg["fill_delay_bars"] defaults to 0 -> identical to v2 behaviour.
            pending["wait"] -= 1
        elif pending is not None:
            if pos is not None and pending.get("flip"):
                close_position(o[i], bar_open_ts, pending.get("reason", "opposite"), True)
            if pos is None and pending["action"] in ("long", "short"):
                kind = pending["action"]
                entry_px = o[i] + slip_at(o[i]) if kind == "long" else o[i] - slip_at(o[i])
                stop_dist = pending["atr"] * cfg["stop_atr"]
                if swing:
                    stop_dist = swing_dist(kind, entry_px, pending)
                risk_amt = equity * cfg["risk_pct"] / 100.0
                qty = risk_amt / max(stop_dist, tick) if cfg["use_risk_sizing"] else equity / entry_px
                if inst:
                    qty = min(qty, equity * inst["max_leverage"] / entry_px)
                pos = {
                    "dir": kind, "qty": qty, "entry": entry_px, "entry_ts": bar_open_ts, "entry_i": i,
                    "signal_ts": pending["signal_ts"], "atr": pending["atr"],
                    "stop": entry_px - stop_dist if kind == "long" else entry_px + stop_dist,
                    "limit": entry_px + stop_dist * cfg["rr_ratio"] if kind == "long"
                             else entry_px - stop_dist * cfg["rr_ratio"],
                    "trail_active": False, "peak": entry_px,
                    "trail_dist": pending["atr"] * trail_atr,
                }
            pending = None

        if pos is not None:
            up_bar = c[i] >= o[i]
            path = [o[i], l[i], h[i], c[i]] if up_bar else [o[i], h[i], l[i], c[i]]
            for seg in range(3):
                a, b = path[seg], path[seg + 1]
                lo_seg, hi_seg = min(a, b), max(a, b)
                if pos["dir"] == "long":
                    if trailing:
                        pos["peak"] = max(pos["peak"], hi_seg)
                        if not pos["trail_active"] and pos["peak"] >= pos["entry"] + pos["trail_dist"]:
                            pos["trail_active"] = True
                        eff = max(pos["stop"], pos["peak"] - pos["trail_dist"]) if pos["trail_active"] else pos["stop"]
                        if lo_seg <= eff:
                            close_position(min(eff, a), ts[i], "trail" if pos["trail_active"] else "stop", False)
                            break
                    else:
                        if lo_seg <= pos["stop"]:
                            close_position(min(pos["stop"], a), ts[i], "stop", False)
                            break
                        if hi_seg >= pos["limit"]:
                            close_position(pos["limit"], ts[i], "target", False)
                            break
                else:
                    if trailing:
                        pos["peak"] = min(pos["peak"], lo_seg)
                        if not pos["trail_active"] and pos["peak"] <= pos["entry"] - pos["trail_dist"]:
                            pos["trail_active"] = True
                        eff = min(pos["stop"], pos["peak"] + pos["trail_dist"]) if pos["trail_active"] else pos["stop"]
                        if hi_seg >= eff:
                            close_position(max(eff, a), ts[i], "trail" if pos["trail_active"] else "stop", False)
                            break
                    else:
                        if hi_seg >= pos["stop"]:
                            close_position(max(pos["stop"], a), ts[i], "stop", False)
                            break
                        if lo_seg <= pos["limit"]:
                            close_position(pos["limit"], ts[i], "target", False)
                            break

        if ts[i] < start_ts:
            continue
        if signals is None:
            long_sig, short_sig = bar_signals(i)
        else:
            long_sig, short_sig = signals.get(ts[i]) == "long", signals.get(ts[i]) == "short"
        delay = cfg.get("fill_delay_bars", 0)
        if long_sig and (pos is None or pos["dir"] == "short"):
            pending = {"action": "long", "atr": atr_v[i], "flip": pos is not None,
                       "signal_ts": ts[i], "sig_i": i, "wait": delay}
            entries.append({"ts": ts[i], "side": "long", "close": c[i]})
        elif short_sig and (pos is None or pos["dir"] == "long"):
            pending = {"action": "short", "atr": atr_v[i], "flip": pos is not None,
                       "signal_ts": ts[i], "sig_i": i, "wait": delay}
            entries.append({"ts": ts[i], "side": "short", "close": c[i]})
        elif pos is not None and pending is None and (exit_sig is not None or max_hold):
            ex = exit_sig is not None and exit_sig[i][0 if pos["dir"] == "long" else 1]
            aged = bool(max_hold) and i - pos["entry_i"] + 1 >= max_hold
            if ex or aged:
                pending = {"action": "flat", "flip": True, "reason": "exit" if ex else "time",
                           "signal_ts": ts[i], "sig_i": i, "wait": delay}

    # still open at the last bar: marked at its close as if closed at market
    open_position = None
    if pos is not None:
        px = c[-1] - slip_at(c[-1]) if pos["dir"] == "long" else c[-1] + slip_at(c[-1])
        gross = (px - pos["entry"]) * pos["qty"] if pos["dir"] == "long" else (pos["entry"] - px) * pos["qty"]
        open_position = {k: pos[k] for k in ("dir", "qty", "entry_ts", "entry", "signal_ts",
                                             "stop", "limit", "trail_active")}
        open_position.update(mark_ts=ts[-1], mark=c[-1],
                             unrealised=gross - (pos["entry"] + px) * pos["qty"] * comm)
    # signalled on the last bar, fills at the next bar's open
    pending_entry = ({"side": pending["action"], "signal_ts": pending["signal_ts"]}
                     if pending is not None and pending["action"] != "flat" else None)

    wins = [t for t in trades if t["pnl"] > 0]
    gross_p = sum(t["pnl"] for t in wins)
    gross_l = abs(sum(t["pnl"] for t in trades if t["pnl"] <= 0))
    pf = (gross_p / gross_l) if gross_l > 0 else (float("inf") if gross_p > 0 else 0.0)
    eq = cfg["initial_capital"]
    peak = eq
    max_dd = 0.0
    for t in trades:
        eq += t["pnl"]
        peak = max(peak, eq)
        max_dd = max(max_dd, peak - eq)

    return {
        "pair": pair, "tf_seconds": tf_seconds,
        "start": start_iso, "end": end_iso,
        "n_trades": len(trades), "n_wins": len(wins),
        "win_rate": 100.0 * len(wins) / len(trades) if trades else 0.0,
        "net": equity - cfg["initial_capital"],
        "pf": pf, "max_dd": max_dd,
        "trades": trades,
        "entries": entries,
        "open_position": open_position,
        "pending_entry": pending_entry,
    }


# ------------------------------ CLI ----------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pair", default="BTC-USD")
    ap.add_argument("--start", default="2024-09-02")
    ap.add_argument("--end", default="2026-09-01")
    ap.add_argument("--tf", default="1h", choices=["1h", "4h", "1d"])
    ap.add_argument("--trailing", action="store_true")
    ap.add_argument("--family", default=strategies.DEFAULT_FAMILY, choices=strategies.names())
    args = ap.parse_args()

    fam = strategies.get(args.family)
    cfg = fam.default_cfg()
    cfg["use_trailing"] = args.trailing
    tf_s = {"1h": 3600, "1d": 86400}.get(args.tf, 14400)
    cfg = fam.for_timeframe(cfg, tf_s)

    conn = sqlite3.connect(DB_PATH)
    r = backtest(conn, args.pair, cfg, args.start, args.end, tf_s)

    print(f"\n=== {fam.name} — {r['pair']} {args.tf} {r['start']} → {r['end']} "
          f"trailing={'ON' if args.trailing else 'OFF'} ===")
    if r["n_trades"] == 0:
        print("trades=0")
        return
    print(f"trades={r['n_trades']}  wins={r['n_wins']}  win_rate={r['win_rate']:.1f}%")
    print(f"net_profit={r['net']:.2f}  profit_factor={r['pf']:.2f}  max_drawdown={r['max_dd']:.2f}")
    print("\n--- trade list (compare with TradingView List of Trades) ---")
    for t in r["trades"]:
        e = datetime.fromtimestamp(t["entry_ts"], tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
        x = datetime.fromtimestamp(t["exit_ts"], tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
        print(f"{t['dir']:5s}  in {e} @ {t['entry']:.2f}   "
              f"out {x} @ {t['exit']:.2f}  [{t['reason']:8s}]  pnl {t['pnl']:+.2f}")

    conn.execute("""CREATE TABLE IF NOT EXISTS backtests (
        id INTEGER PRIMARY KEY AUTOINCREMENT, run_at TEXT, pair TEXT,
        start_iso TEXT, end_iso TEXT, trailing INTEGER, trades INTEGER,
        net REAL, pf REAL, max_dd REAL)""")
    conn.execute(
        "INSERT INTO backtests (run_at, pair, start_iso, end_iso, trailing, trades, net, pf, max_dd)"
        " VALUES (datetime('now'), ?, ?, ?, ?, ?, ?, ?, ?)",
        (args.pair, args.start, args.end, 1 if args.trailing else 0,
         r["n_trades"], r["net"], r["pf"] if r["pf"] != float("inf") else None, r["max_dd"]),
    )
    conn.commit()
    conn.close()


if __name__ == "__main__":
    main()
