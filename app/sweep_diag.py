"""
StrategyForge P19.0 (V2_PROMPT 8o, RESEARCH_BACKLOG B18): the sweep diagnostic
on the stop-outs of the two original forward tests, #3214 and #4027. This is
descriptive, plus one declared variant per strategy.

For each strategy, the trades are:
  IS and OOS     the engine on the candidate's pinned windows (ablation.run_cfg,
                 the runs that reproduce its candidates row)
  forward        health.forward_trades: the paper trades from the TradingView alerts

For each stop-out (exit reason "stop"), on the strategy's own bars and engine ATR:
  hold_bars      (exit bar - entry bar), at least 1
  back_k         whether a later bar reached the entry price within k x hold_bars
                 after the stop bar (k = 1, 2, 4; the stop bar itself is excluded)
  kind           the stop bar against X, the extreme of the 20 bars before it, depth in
                 ATR at the bar before:
                   no_break    the stop bar did not go beyond X
                   sweep       beyond by more than 0 and less than 0.3 ATR, closing back inside
                   deep_wick   beyond by 0.3 ATR or more, closing back inside
                   body_close  the close is beyond X

The variant is cfg["swing_stop"] = {"n": 20, "buffer_atr": 0.5}, the engine's
swing stop. It is applied to every trade in the three windows and recorded with
--record as one candidates row per strategy (filter_of = the parent), which A2
counts in its family's N. It is not a forward test, and no verdict is drawn.
The forward tests are not touched.

  python sweep_diag.py             # compute and print; write nothing
  python sweep_diag.py --write     # also write sweep_diag / sweep_stopouts (shown on the autopsy panel)
  python sweep_diag.py --record    # also insert the two variant trials (candidates rows)
"""

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone

import ablation
import engine
import health
import optimizer
import paper
import windows as W

STRATEGIES = (("smrt-v41-eth-3214", 3214), ("core-btc-4027", 4027))
SWING = {"n": 20, "buffer_atr": 0.5}
PRIOR_N, SWEEP_ATR = 20, 0.3
KS = (1, 2, 4)
KINDS = ("no_break", "sweep", "deep_wick", "body_close")
NOTE = ("P19.0 (FINDINGS F33): stop-outs of #3214 and #4027, and one declared variant "
        "(stop 0.5 ATR beyond the 20-bar swing). Descriptive; the variant is a recorded trial, "
        "not a forward test, and nothing here changes the forward tests.")


def classify(ts_idx, o, h, l, c, atr, t, tf_s):
    """The stop-out measures for one trade (see the docstring)."""
    d = 1 if t["dir"] == "long" else -1
    i, e = ts_idx[t["exit_ts"]], ts_idx[t["entry_ts"]]
    hold = max(1, (t["exit_ts"] - t["entry_ts"]) // tf_s)
    out = {"dir": t["dir"], "entry_ts": t["entry_ts"], "exit_ts": t["exit_ts"], "hold_bars": hold}
    for k in KS:
        seg = range(i + 1, min(len(c), i + 1 + k * hold))
        out[f"back_{k}"] = int(any((h[j] >= t["entry"]) if d > 0 else (l[j] <= t["entry"]) for j in seg))
        out[f"complete_{k}"] = int(i + k * hold < len(c))
    lo = max(0, i - PRIOR_N)
    X = min(l[lo:i]) if d > 0 else max(h[lo:i])
    a = atr[i - 1] or atr[i]
    depth = (X - l[i]) / a if d > 0 else (h[i] - X) / a
    inside = (c[i] > X) if d > 0 else (c[i] < X)
    if depth <= 0:
        kind = "no_break"
    elif not inside:
        kind = "body_close"
    else:
        kind = "sweep" if depth < SWEEP_ATR else "deep_wick"
    out.update(kind=kind, depth_atr=depth)
    _ = e, o
    return out


def window_stats(trades, cap, rets=None):
    n = len(trades)
    wins = [t["pnl"] for t in trades if t["pnl"] > 0]
    losses = [-t["pnl"] for t in trades if t["pnl"] <= 0]
    pf = (sum(wins) / sum(losses)) if losses and sum(losses) > 0 else None
    sr = optimizer.trade_stats(trades, cap)[0] if n >= 2 else None
    return {"n": n, "stops": sum(t["reason"] == "stop" for t in trades), "net": sum(t["pnl"] for t in trades),
            "pf": pf, "win_rate": len(wins) / n if n else None, "sr": sr,
            "ret_sum_pct": sum(x for _, x in rets) if rets is not None else None}


def runs(conn, name, cid, extra=None):
    """{window: (trades, stats)} for one strategy, with cfg extra applied (None = as registered)."""
    strat = paper.strategy_by_name(conn, name)
    if extra:
        strat = {**strat, "cfg": {**strat["cfg"], **extra}}
    tf_s = W.tf_seconds(strat["tf"])
    win = W.for_candidate(conn, cid)
    cfg = W.pin_cfg(strat["cfg"], win[0], tf_s)
    is_r, oos_r = ablation.run_cfg(conn, strat["pair"], cfg, win, tf_s)
    source, _, fwd = health.forward_trades(conn, strat)
    cap = cfg["initial_capital"]
    out = {"IS": (is_r["trades"], window_stats(is_r["trades"], cap)),
           "OOS": (oos_r["trades"], window_stats(oos_r["trades"], cap)),
           f"forward ({source})": ([t for t, _ in fwd], window_stats([t for t, _ in fwd], cap, fwd))}
    return strat, cfg, win, (is_r, oos_r), out


def diagnose(conn, log=print):
    """[(strategy, window, summary)], [stop-out rows], {name: variant raw for --record}."""
    summary, stopouts, raw = [], [], {}
    for name, cid in STRATEGIES:
        strat, cfg, win, _, base = runs(conn, name, cid)
        _, vcfg, _, vraw, var = runs(conn, name, cid, {"swing_stop": dict(SWING)})
        raw[name] = (cid, strat, vcfg, win, vraw)
        tf_s = W.tf_seconds(strat["tf"])
        newest = conn.execute("SELECT MAX(ts) FROM candles WHERE pair=?", (strat["pair"],)).fetchone()[0]
        ts, o, h, l, c, v = engine.load_candles(conn, strat["pair"], newest + tf_s, tf_s,
                                                cfg.get("history_start_ts"), cfg.get("bars_snapshot"))
        idx = {t: k for k, t in enumerate(ts)}
        atr = engine.atr(h, l, c, cfg["atr_len"])
        for wname, (trades, st) in base.items():
            rows = [classify(idx, o, h, l, c, atr, t, tf_s) for t in trades if t["reason"] == "stop"]
            for r in rows:
                r.update(strategy=name, window=wname)
            stopouts += rows
            n = len(rows)
            vw = [k for k in var if k.split(" ")[0] == wname.split(" ")[0]][0]
            s = {"stops": n, "kinds": {k: sum(r["kind"] == k for r in rows) for k in KINDS},
                 "sweep_share": (sum(r["kind"] == "sweep" for r in rows) / n) if n else None,
                 "back": {str(k): (sum(r[f"back_{k}"] for r in rows) / n) if n else None for k in KS},
                 "incomplete": {str(k): sum(1 - r[f"complete_{k}"] for r in rows) for k in KS},
                 "base": st, "variant": var[vw][1]}
            summary.append((name, wname, s))
            log(f"{name} {wname}: {st['n']} trades, {n} stop-outs; kinds {s['kinds']}; back to entry"
                f" {s['back']}; net {st['net']:+.0f} -> variant {var[vw][1]['net']:+.0f}"
                f" ({var[vw][1]['n']} trades, {var[vw][1]['stops']} stops)")
    return summary, stopouts, raw


def ensure_tables(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS sweep_diag (
        strategy TEXT NOT NULL, window TEXT NOT NULL, detail_json TEXT NOT NULL, run_at TEXT NOT NULL,
        PRIMARY KEY (strategy, window))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS sweep_stopouts (
        strategy TEXT NOT NULL, window TEXT NOT NULL, entry_ts INTEGER NOT NULL, exit_ts INTEGER NOT NULL,
        dir TEXT, hold_bars INTEGER, back_1 INTEGER, back_2 INTEGER, back_4 INTEGER,
        kind TEXT, depth_atr REAL, PRIMARY KEY (strategy, window, entry_ts))""")
    conn.commit()


def write(conn, summary, stopouts):
    ensure_tables(conn)
    at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("DELETE FROM sweep_diag")
    conn.execute("DELETE FROM sweep_stopouts")
    conn.executemany("INSERT INTO sweep_diag VALUES (?, ?, ?, ?)",
                     [(n, w, json.dumps(s, sort_keys=True), at) for n, w, s in summary])
    conn.executemany("INSERT INTO sweep_stopouts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     [(r["strategy"], r["window"], r["entry_ts"], r["exit_ts"], r["dir"], r["hold_bars"],
                       r["back_1"], r["back_2"], r["back_4"], r["kind"], r["depth_atr"]) for r in stopouts])
    conn.commit()


def record(conn, raw):
    """One candidates row per strategy (filter_of = the parent): A2 counts it in the family's N."""
    import filters
    filters.ensure_tables(conn)
    out = {}
    for name, (cid, strat, vcfg, win, vr) in raw.items():
        params = {k: v for k, v in vcfg.items() if k != "history_start_ts"}
        out[name] = ablation.insert_child(conn, cid, strat["pair"], strat["tf"], params,
                                          {"is_start": win[0], "split": win[1], "end": win[2]}, vr, "filter_of")
    conn.commit()
    return out


def panel(conn):
    """The rows the autopsy panel shows (read-only); None before --write has run."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='sweep_diag'").fetchone():
        return None
    rows = [{"strategy": n, "window": w, **json.loads(j)} for n, w, j in
            conn.execute("SELECT strategy, window, detail_json FROM sweep_diag ORDER BY strategy DESC, rowid")]
    return {"note": NOTE, "rows": rows}


def main_cli(argv=None):
    import main
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--db", default=main.DB_PATH)
    a = ap.parse_args(argv)
    conn = sqlite3.connect(a.db, timeout=main.DB_TIMEOUT_S)
    summary, stopouts, raw = diagnose(conn)
    if a.write:
        write(conn, summary, stopouts)
    if a.record:
        for name, (new_id, created) in record(conn, raw).items():
            print(f"{name}: variant trial candidate #{new_id} ({'inserted' if created else 'already there'})")
    return 0


if __name__ == "__main__":
    sys.exit(main_cli())
