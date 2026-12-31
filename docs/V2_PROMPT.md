# StrategyForge v2 — Development Prompt

> Hand this file to a coding agent working in `/mnt/user/appdata/strategyforge` on Matrix
> (mounted at `/work` inside the `claude-dev` container; see §10.9 and `docs/V2_INSTALL.md`).
> It replaces the "APEX" master prompt. Everything APEX wanted that survives contact
> with a 16 GB box and 2 years of hourly data is in here; everything that doesn't is in
> §9 "Not in scope", with the reason.

---

## 0. Your role

You are extending an **existing, working** quant research pipeline, not starting one.
Read §1 before writing a line of code. Every module you add must plug into the tables
and conventions already there. Pure Python, stdlib first; add a dependency only when
it replaces more than ~200 lines or does something stdlib cannot (Optuna is the one
pre-approved addition). No React, no Postgres, no Redis, no Celery. One container,
one SQLite file, one Dockerfile.

The system's purpose is to tell its owner the truth about whether a trading strategy
has edge. Its most important output is the word **REJECTED**.

---

## 1. What already exists (ground truth as of 2026-10-19)

### Containers on Matrix (Unraid, i7, 16 GB)
| container | role | port | notes |
|---|---|---|---|
| `strategyforge` | data collector + research CLI | — | `python -u main.py` loop; DB at `/data/forge.db` |
| `davesbridge` | TradingView webhook receiver | 8090 | FastAPI; `DRY_RUN=true`; dedup by sha256(payload+minute); logs to `/data/signals.db`; ntfy |

Public ingress: `davesbridge.xyz` → Cloudflare Tunnel → Matrix:8090.
Alerts: ntfy topic `sforge-alert-8js5ck`.
Outbound SMTP is blocked on Matrix; anything that emails must use an HTTPS API.

### Modules in `strategyforge/app/`
| file | lines | what it does |
|---|---|---|
| `main.py` | 290 | Collector loop. Hourly Coinbase OHLCV for BTC/ETH/SOL (730-day backfill → `candles`). Every 15 min: Kraken Futures funding/predicted funding/OI/perp spread/mark, Deribit DVOL (BTC, ETH), Coinbase order-book imbalance ±1%, spot spread. Hourly: Fear & Greed, BTC dominance (→ `context`). Errors → `poll_errors`. |
| `engine.py` | 465 | SMRT Trap-Aware V4.1 as a parameterised backtester. Validated 73/87 exact trade matches vs TradingView. Signal on bar close, fill at next open, ATR stop + R:R target or ATR trail, risk-% sizing, reverse on opposite. 1h native, 4h by aggregation. `backtest(conn, pair, cfg, start_iso, end_iso, tf_seconds)` → dict with stats + trade list. **New in v2:** `cfg["fill_delay_bars"]` (default 0) for the look-ahead test. |
| `optimizer.py` | 225 | Random search over 13 numeric + 8 toggle params. 70/30 IS/OOS split. IS gate (≥20 trades, PF ≥ 1.05) then OOS gate (≥8 trades, PF ≥ 1.2, net > 0). Every trial → `candidates`. Top 3 survivors per pair get shadow-feature annotation. |
| `features.py` | 300 | ~31 shadow features per trade at the signal bar: OHLCV-derived (ATR%, vol regime percentile, trend age, BB width, realized vol, vol-of-vol, autocorr, session, ETH/BTC RS…) and context-joined (funding z-score, OI Δ24h, DVOL, IV–RV spread, OB imbalance, F&G, dominance). → `trade_features`. |
| `analyze.py` | 214 | Three honesty checks: survivor parameter clustering, feature AUC winners-vs-losers (with the 31-feature multiple-comparison warning), cross-pair transfer. |
| `validation.py` | **new** | Per-trade Sharpe/Sortino, skew/kurtosis, PSR, **deflated Sharpe** (Bailey & López de Prado), **embargoed walk-forward** folds, Monte Carlo (shuffle for drawdown, bootstrap for outcome), parameter-plateau sensitivity, cost stress, look-ahead delay test, cached trial-SR variance. Stdlib only. |
| `adversary.py` | **new** | Runs 8 attacks on a candidate, writes `adversarial_reports`, prints verdict REJECTED / FRAGILE / SURVIVED. A1 A2 A6 are hard fails. ~8–20 s per candidate. |
| `lineage.py` | **new** | `strategies` + `promotions` tables. DNA = sha256 of trading-logic params (costs/capital excluded). Ladder `hypothesis → backtest_winner → oos_validated → paper_validated → approved`, one rung at a time, evidence required, `oos_validated` only on a SURVIVED report with matching DNA, `approved` only with `--i-am-a-human`. |
| `pine_export.py` | **new** | Candidate or strategy → Pine Script v6 `strategy()` with all params as inputs, non-repainting HTF via `request.security(..., close[1], lookahead_on)`, alert() JSON for davesbridge. |
| `tests/test_validation.py` | **new** | 22 unit tests, no DB needed. `python -m unittest discover -s tests`. |

### Tables in `/data/forge.db` (counts as of today)
| table | rows | key columns |
|---|---|---|
| `candles` | 55,974 | (pair, ts) PK; 1h bars from 2024-09-02; 3 pairs × 18,658 |
| `context` | 107,170 | (ts, metric, pair); since 2026-09-01 |
| `candidates` | 2,700 | 1,800 @1h (86 passed) + 900 @4h (11 passed); params_json, IS/OOS stats |
| `trade_features` | 1,505 | candidate_id, signal_ts, pnl, features_json |
| `backtests` | 2 | engine CLI runs |
| `poll_errors` | 30 | |
| `sr_trials` | new | cached per-trial IS Sharpe for DSR variance |
| `adversarial_reports` | new | candidate_id, verdict, report_json |
| `strategies`, `promotions` | new | lineage |

### What the data says (findings from running the new adversary on 2026-10-19)
These are facts the next phases must be designed around, not opinions:

1. **Every top survivor is REJECTED on sample size and deflated Sharpe.** Top-10 at 1h and top-5 at 4h, all 15. The best candidate (#1033) is structurally excellent — 100% parameter plateau, transfers to ETH and SOL, survives 3× costs, decays correctly when delayed — and still cannot be distinguished from the best of 600 random draws, because it has 31 trades. Per-trade Sharpe 0.21 vs a 600-trial noise ceiling of ~1.0.
2. **The 1,800 1h trials are 600 unique parameter sets × 3 pairs.** `optimizer.py` uses the same seed for every pair, so trial *k* is identical across pairs. The DNA hash caught this on the first registration. Cross-pair "transfer" is therefore partly the same draw scored three times.
3. **Stored OOS stats drift.** #1033's OOS PF was 2.86 when stored and reads 1.73 now, because the collector added six weeks of candles and the 70/30 split point moved. `candidates` does not record its windows.
4. **Candidate #590 improves when its fills are delayed one bar** (+2,942 → +3,368). That is the signature of noise or leakage. It is in the top 10 by OOS PF.
5. **The trial-SR variance is dominated by degenerate trials.** With all trials included, var = 54.8; excluding trials with < 10 trades, var = 0.105. `validation.MIN_TRADES_FOR_SR_VARIANCE = 10` is the documented choice.
6. Mean per-trade Sharpe across all trials is **−0.25**. Most of the parameter space loses money after costs.

**Conclusion that drives the roadmap:** the bottleneck is not optimisation technique; it is *trades per unit of evidence*. More optimizer trials make validation harder (they raise the DSR bar). The only ways forward are more independent observations (more pairs, more history, finer timeframe) and fewer, hypothesis-driven trials.

---

## 2. Non-negotiable principles (unchanged from APEX, now enforced in code)

- **No future-data leakage.** Every signal uses only bars with `ts < fill bar`. HTF data is the previous *completed* HTF bar. `adversary.py` A6 tests this; keep it passing.
- **Deflated, not raw.** No Sharpe, PF or win-rate is reported without the trial count that produced it. `A2` is a hard fail. Never loosen `MIN_DSR` without a written reason in the commit.
- **Promotion is evidence-gated and one rung at a time.** `lineage.promote()` is the only path. Do not add a bypass. Do not let any scheduled job call it with `--i-am-a-human`.
- **The optimizer records its windows.** Every candidate stores `is_start, split, oos_end` so results are reproducible after the collector adds data.
- **Simplicity wins ties.** When two candidates survive, the one with fewer active toggles ranks higher.
- **Human-controlled deployment.** Nothing in this repo places orders. `davesbridge` stays `DRY_RUN=true` until a human flips it, and v2 does not touch that flag.
- **No fabricated capability.** TradingView has no API for pushing scripts. `pine_export.py` writes a file; the human pastes it. Say so in every doc that mentions export.

---

## 3. Hardware budget

Matrix: Intel i7, 16 GB, Unraid, shared with ~15 other containers.

- StrategyForge gets **≤ 2 CPU cores and ≤ 2 GB RAM** (`deploy.resources.limits` in compose). One engine backtest is 0.14 s single-threaded; an adversarial battery is ~100 backtests. Budget accordingly: a nightly job may run ≤ 4,000 backtests (~10 min).
- SQLite stays. At current growth (3 pairs × 24 bars/day) `candles` adds 26k rows/year. Adding 10 pairs at 15 m adds ~350k rows/year. Still trivial. Enable WAL mode on first connect in v2.
- No local LLM. A 7B model at Q4 wants 5–6 GB and reasons poorly about statistics. If a research assistant is built (Phase 8), it calls the Claude API with read-only tools over the DB; cost is cents per question.

---

## 4. Phase 1 — Validation layer  ✅ DONE 2026-10-19

Delivered and tested in this repo: `validation.py`, `adversary.py`, `lineage.py`, `pine_export.py`, `tests/`. Remaining Phase 1 item for the agent:

- [x] **P1.1** *(done 2026-10-25: #1033 BTC-USD 1h, 30/30 trades matched, see `docs/PINE_PARITY.md`)* Paste `exports/SF_c1033_BTC-USD_1h.pine` into TradingView on COINBASE:BTCUSD 1h and compare its List of Trades with `python engine.py --pair BTC-USD --start 2025-01-01 --end 2026-10-01`. Record the match rate in `docs/PINE_PARITY.md`. If below 70/87-class agreement, fix the Pine, not the engine.

---

## 5. Phase 2 — Optimizer v2 and more evidence  (build this next)

Goal: make it *possible* for something to survive the adversary, by changing what is searched and how much data it is searched on. Definition of done: at least one candidate reaches `oos_validated` **or** a written finding that the V4.1 family has no validatable edge at 1h/4h on these pairs.

- [x] **P2.1 Window pinning.** *(done 2026-10-25: `app/windows.py`; backfill reproduces stored IS+OOS stats for 97/97 passed candidates)* Add `is_start, split_ts, oos_end` columns to `candidates`; populate on insert; `adversary.py` and `analyze.py` read them instead of recomputing from `MAX(ts)`. Backfill the 2,700 existing rows from `run_at` + the candle range at that time (approximate; mark `windows_backfilled=1`).
- [x] **P2.2 Seed per pair.** *(done 2026-10-25: index = position in `main.PAIRS`, append-only; `candidates.base_seed` + `dna`; existing 2,700 rows = 900 DNAs × 3 pairs, `base_seed` NULL)* `seed_for_pair = base_seed * 1000 + index_of(pair)`. Store `base_seed`. Log the DNA of every trial so duplicate parameter sets across runs are visible.
- [x] **P2.3 Store per-trial Sharpe.** *(done 2026-10-25: all 2,700 rows backfilled on pinned windows, 0 unreproducible; DSR variance now uses every trial; `sr_trials` no longer read or written — table left in the DB, drop when convenient)* `is_sharpe, oos_sharpe, is_skew, is_kurt` in `candidates`. Retire `sr_trials` once backfilled.
- [ ] **P2.4 More data, in this order, each one measured by "trades per survivor":**
  1. [x] *(done 2026-10-25: backward backfill in `update_candles`; history now starts 2021-05-05 on BTC and ETH)* Extend history: Coinbase has BTC-USD hourly back to 2015. Backfill to **2,000 days** (`BACKFILL_DAYS=2000`). This alone roughly triples trade counts.
  2. Add pairs from Coinbase with ≥ $50 M daily volume and ≥ 2 years of history: start with `AVAX-USD, LINK-USD, DOGE-USD, ADA-USD, DOT-USD, LTC-USD`. Make `PAIRS` the only place this list lives. *(2026-10-25: none of those six clears $50 M/day on Coinbase (30-day avg $2.5–11 M). Of 403 USD pairs only BTC, ETH, XRP, SOL and ZEC do; ZEC only for the last ~5 months. Added **XRP-USD** only. `PAIRS` in `main.py` is now the single, append-only source: env var ignored, optimizer default derived from it.)*
  3. **Only then** consider 15 m candles (`granularity=900`). It multiplies rows 4× and the engine's `WARMUP_BARS`, `htf_seconds`, and `vwap_daily` all assume 1h; audit each before enabling.
- [x] **P2.5 Ablation, not random search.** *(done 2026-10-26: `app/ablation.py`, 8 toggles + 6 traps (`min_rel_vol, max_compression, max_dist_ema, max_big_bars, min_ema_sep, adx_threshold`), verdicts earns/hurts/decoration/inactive on pinned IS and OOS, `--register` stores the pruned cfg with `ablation_of`; results in `docs/FINDINGS.md` F2)* Add `ablation.py`: take one parameter set, run it with each of the 8 toggles flipped one at a time and each of the 6 "trap" thresholds removed; report which filters *earn their place* (PF or DSR drops when removed) and which are decoration. This is 14 backtests per candidate, not 600, so the DSR bar stays low. Feed survivors of ablation into the adversary.
- [ ] **P2.6 Optuna (optional).** Replace `sample_cfg(rng)` with an Optuna TPE study, ≤ 200 trials per pair, objective = **OOS deflated Sharpe**, with `n_trials` passed into the DSR so the objective deflates itself as the study grows. Store `study_name` on each candidate. Keep the random sampler as `--sampler random` for comparison.
- [ ] **P2.7 Ranking.** `rank.py`: score = DSR × walk-forward consistency × plateau score × transfer fraction, minus 0.02 per active toggle. Print top 20 with every component. Replace the "LEADERBOARD by OOS PF" block in `optimizer.py` with a call to it.
- [ ] **P2.8 Tests.** Window pinning round-trip; per-pair seed uniqueness; ablation on a known cfg flags `use_trailing` (extinct among survivors) as decoration.

---

## 6. Phase 3 — Shadow features → candidate filters, and event fingerprinting

Goal: turn `trade_features` from a report into a pipeline. Definition of done: a feature can be proposed, tested, promoted to a filter, and that filter's candidate goes through the adversary — with no step requiring a human to edit `engine.py`.

- [x] **P3.1 Filter hooks.** *(done 2026-10-26: `features.check_filters` + lazy `FeatureComputer` in `engine.backtest`, only consulted when a signal would fire; a None feature blocks, an unknown name raises; `app/filters.py --candidate N --filter "vol_of_vol>=12" [--register]` stores the child with `filter_of` and a lineage child; `pine_export` refuses filtered cfgs)* Add `cfg["filters"]: list of {"feature": name, "op": ">="|"<=", "value": x}` to the engine. `bar_signals()` evaluates them via a `FeatureComputer` lazily built per backtest. A candidate with a filter is a child in `lineage` of the candidate without it (`parent_id` set, `note="filter: vol_of_vol >= 12"`).
- [x] **P3.2 Feature promotion rule.** *(done 2026-10-26: `app/feature_evals.py`, table `feature_evals`; trades deduplicated on (pair, tf, signal bar, direction); holdout = signals after the gate sample's latest signal, >= 50 of them, decided once; `--annotate-new` extends annotated candidates to the newest candle. vol_of_vol: AUC 0.576 on 1,871 distinct signals (0.598 on 3,111 raw rows) — below the gate, not a candidate. FINDINGS F5)* A shadow feature becomes a *candidate filter* only when: AUC ≥ 0.60 or ≤ 0.40 on ≥ 200 annotated trades **and** the same direction holds on trades that did not exist when the AUC was first measured (store `measured_at` per feature in a new `feature_evals` table). `vol_of_vol` (AUC 0.611 today) is the first test case.
- [x] **P3.3 Event fingerprinting.** *(done 2026-10-26: `app/fingerprint.py`, table `fingerprints`; moves and non-moves labelled on one 24-bar grid; features at the window start + context deltas 24h/7d/30d; Table A = OHLCV features 2021-, Table B = context era. At K = 3 hourly ATRs 30-33% of windows are 'moves', so `--k` is exposed and the report warns; context era is ~8 weeks, not ~1 month. FINDINGS F6)* `fingerprint.py`: define a "move" as a close-to-close change ≥ 3 × ATR over 24 bars. For every move, collect the context vector 24 h / 7 d / 30 d before. For every *non*-move window of the same length, collect the same. Report per-feature AUC move-vs-non-move with the multiple-comparison warning. Nothing here affects trading; it is a research table (`fingerprints`) and a report. Note that `context` only begins 2026-09-01, so this will have ~1 month of usable data; say so in the output instead of pretending.
- [x] **P3.4 Regime tag.** *(done 2026-10-26: `features.RegimeTagger` on DAILY bars — last completed day's 50-EMA 5-day slope, ADX(14) < 20 = chop — because at 1h signal time V4.1's own entry rule forces ADX above threshold, so a 1h tag is never chop and repeats the trade direction; `trade_features.regime` column, `python features.py --backfill-regime`; A9 fails if the trades outside the most profitable regime net <= 0. FINDINGS F7)* Add `regime` to `trade_features`: `trend_up / trend_down / chop` from the slow EMA slope and ADX at signal time. `adversary.py` gains attack **A9 regime** (soft): fails if all profit comes from one regime.

---

## 7. Phase 4 — Paper-trading loop and decay monitor

Goal: close the loop between TradingView alerts and the engine, so `paper_validated` can actually be earned. Definition of done: a strategy registered in lineage receives live alerts via davesbridge, the engine's expected signals are reconciled against them, and a rolling health score is written daily.

- [x] **P4.1 Signal reconciliation.** *(done 2026-10-26: `app/paper.py`; `engine.backtest` now returns `entries` = every entry decision, the bar where the Pine export calls `strategy.entry()`/`alert()`; alert bar = the bar that closed before `received_at`; `paper_trades` adds `signal_id` (idempotence), `bar_ts`, `symbol`, `tf`, `note`; report also lists engine entries with no alert. `sf.sh` mounts davesbridge's data dir read-only at `/bridge`. signals.db holds one manual test alert and no strategy alerts: nothing is deployed yet)* `davesbridge` payloads now carry `"strategy"` (set by `pine_export.py`). New `paper.py` in strategyforge reads `/data/signals.db` (mount it read-only), matches each alert to the strategy by name, and checks: did the engine, run on the same candles up to that bar, also fire? Store `paper_trades (strategy_id, alert_ts, engine_fired, side, price_alert, price_engine)`.
- [x] **P4.2 Paper P&L.** *(done 2026-10-26: in `app/paper.py`, run after reconciliation. The paper position is the one TradingView holds: the strategy's own-symbol/tf alerts, agreed or not, drive `engine.backtest(signals=...)` (new kwarg replacing the entry signals; fills, sizing, stop/target/trail, flips, fees unchanged; `open_position` / `pending_entry` now returned). Rebuilt from scratch every run. `paper_positions` = one row per alert, closed / open (marked to newest hourly close, unrealised net of fees+slip) / pending / ignored (already on that side). `paper_summary` adds `rolling_30d_trades`, `rolling_30d_net`, `cum_net`; trades count on exit day; pf NULL = no losing trade. No live alerts yet)* Mark-to-market open paper positions hourly from `candles`; close them by the engine's own stop/target logic. `paper_summary (strategy_id, day, n_trades, net, pf, rolling_30d_pf)`.
- [x] **P4.3 Promotion evidence.** *(done 2026-10-26: `paper.evidence()`, called by `lineage promote`; `paper.py --evidence N` prints the checks read-only. Evidence must name the strategy being promoted. Agreement = engine-agreed / (reconciled alerts + engine entries in the alert span that never got an alert). Span = first to last reconciled alert bar. Rolling PF = 30-day PF of the alert-driven paper P&L, re-simulated at promote time; zero closed trades in 30 days fails, wins-only passes. The promotions row stores the measured numbers)* `lineage promote --to paper_validated --evidence paper:<strategy_id>` is accepted only if `paper_trades` for that strategy has ≥ 30 reconciled trades over ≥ 60 days with engine/alert agreement ≥ 90 % and rolling PF ≥ 1.2.
- [x] **P4.4 Decay monitor.** *(done 2026-10-26: `app/health.py`, CLI for now; P4.5 schedules it daily. Baseline = per-trade returns (pnl / equity before, %) of the engine on the pinned OOS window (split_ts..oos_end); >= 10 trades or no baseline. Forward = alert-driven paper trades when the strategy has alerts, else the engine's own trades with signal >= oos_end (`source` column). "CUSUM breaches -3 sigma" implemented as a lower tabular CUSUM of z = (r - mu)/sigma with slack K = 0.5, alarm at S <= -3, recomputed over the whole forward path each run so a breach that recovers between runs is kept. Simulated: no decay false-alarms after ~117 trades (normal) to ~390 (40%-win 2.4R mix); a decay to zero edge takes ~105 trades on average. ntfy pushes once per strategy (retried until delivered; no topic is printed, not silently skipped). `health` table adds source, n_baseline, mu, sigma, n_forward, min_cusum, breach_ts, notified, detail. 2026-10-31: strategies with `forward_test = 1` are watched too, at any status short of retired; the marker promotes nothing)*  `health.py`, run daily by the collector loop: for each strategy at `oos_validated` or above, compute a CUSUM of per-trade returns against its validation-window mean. Alert via ntfy when the CUSUM breaches −3 σ. Write `health (strategy_id, day, cusum, alert)`.
- [x] **P4.5 Scheduler.** *(done 2026-10-26, needs a container rebuild + recreate: `main.JobRunner`, called once per 30 s collector pass after the first candle top-up. `JOB_SPECS` in main.py is the source of truth: paper 1h, health 1d, `feature_evals --annotate-new` 1d, `adversary --top 20` 7d. The `jobs` table mirrors it (`cron_like_interval` = 15m/1h/1d/7d) and keeps `last_run` (set at start, so a failing job retries after one interval), last_exit, last_duration_s, last_error and an `enabled` switch that survives restarts. Each job is a child process (`python -u <script>`), so the loop never waits on it and a crash cannot stop it. One process per job; different jobs may overlap. Non-zero exit, a timeout kill (paper 30 min, health 1 h, feature_evals 4 h, adversary 12 h) or a failure to start -> `poll_errors` source `job-<name>` with the log tail. Latest output in `/data/jobs/<name>.log`. Hardening for the concurrent writers: the collector connects with a 60 s busy timeout and wraps each pair's candle top-up in record_error (it used to be able to crash the loop); paper.update_pnl, health.run and features.annotate_trades now compute before they write, so no job holds the write lock across a backtest. The collector container needs `-v /mnt/user/appdata/davesbridge/data:/bridge:ro` or the paper job fails hourly into poll_errors; health reads the container's NTFY_TOPIC)*  Extend `main.py`'s loop with a `JOBS` table of `(name, cron_like_interval, last_run)` and run `health`, `paper`, and a weekly `adversary --top 20` from it. No external scheduler.
- [x] **P4.6 Engine-native forward signals.** *(done 2026-12-22, owner's spec, F27; needs a collector rebuild)* `app/live_signals.py`, started by `main.candle_pass` right after the hourly candle top-up commits (job `live_signals`, schedule `after:candles`, never on a timer; only the pairs whose top-up succeeded). The top-up now runs `CANDLE_SETTLE_S` = 60 s after each top of the hour. For each `forward_test` strategy: bars after its last logged one through the newest closed bar (`paper.last_closed_bar`; catch-up up to 48 bars, flagged `late`), one engine run with the stored cfg pinned as paper.py pins it, every bar logged to `signals_log` (kind none / entry / exit, UNIQUE per strategy, bar and kind) before anything is posted; entries and exits POSTed to davesbridge as the Pine alert JSON + `source: "engine"`, `code_hash` (git blob ids of engine.py and the family file), `bar`, exits `position`/`reason`. Three tries, then `failed` + ntfy; a row is marked `posting` before the request, so it is never sent twice. Settings in `/data/bridge.env` (BRIDGE_URL, BRIDGE_SECRET, BRIDGE_SECRET_IN = json:/header:/query:), never the repo; without it signals are logged `not_configured`. `paper.py`: `paper_trades.source`; engine rows are recorded as the forward signal (engine_fired NULL), never judged and never counted in P4.3; the paper position follows TradingView alerts up to the first engine signal, engine signals after. `health.py` switches to the paper source only on TradingView alerts (keeps #5833 on engine trades). Dashboard: Forward-test candles panel (`/api/candles/<id>`, Lightweight Charts 5.4.0 from cdnjs with SRI) with paper entry/exit markers.

---

## 8. Phase 5 — Pluggable engine and a second family

Goal: stop every module assuming V4.1. Definition of done: a second strategy
family runs through optimizer, adversary, ablation, lineage, paper, health and
Pine export with no V4.1-specific code outside its own file, and every stored
V4.1 result still reproduces to the cent. Rules in §10 apply: bulk writes to
forge.db commit in batches and hold the write lock briefly (§10.9).

- [x] **P5.1 Regression harness first.** *(done 2026-10-28: 127/127 passed candidates to the cent, #3214 = 112 IS + 50 OOS trades identical field for field against `tests/fixtures/c3214_trades.json` (written from the pre-split engine), plus every stored DNA equals `dna_of(params)` (3,900/3,900). Copies forge.db with the backup API into `SF_SCRATCH_DIR` or the temp dir; skips loudly if no forge.db exists. ~5.5 min, so the full suite now takes ~6 min)* `tests/test_regression.py`: against a scratch copy of forge.db, every candidate with `passed=1` must reproduce its stored `is_trades, is_net, oos_trades, oos_net` to the cent on its pinned windows, and strategy #1 (candidate 3214) must reproduce its exact trade list. This test must pass before and after every later step.
- [x] **P5.2 Split engine.py into execution and strategy.** *(done 2026-10-28: indicator maths in `app/indicators.py` (re-exported by engine); `app/strategies/` = `base.Strategy` interface + registry, `smrt_v41.py` holds V4.1's signals, sampler, ablation/sensitivity/analyze lists and Pine template verbatim. A cfg names its family in `cfg["family"]`; no key = V4.1, so stored params and DNAs are unchanged (DNA hashes the family only when it is not the default). `candidates.family`, `strategies.family`, `effective_trials.family` added by `ADD COLUMN ... DEFAULT 'smrt_v41'` (no row writes). engine looks the family up first, passes it `bars` + `from_i` and keeps execution; `use_trailing`/`trail_atr` are optional. A2's N and SR variance, N_eff, analyze section 1 and `adversary --top --family` are per family; the "all trials" DSR stays global, information only. paper/health check the strategies.family column against the cfg. Pine output byte-identical to the pre-split render for #3214, #2716, #1033 and the default cfg. P5.1 still passes, plus a new check that every seeded optimizer row (1,200) regenerates its exact params from its family's sampler)* Execution (fills at next open, slippage, commission, risk sizing, ATR stop / R:R target / trailing, reverse-on-opposite, `fill_delay_bars`, `history_start_ts`, forced `signals=`, filters hook, `entries` / `open_position` / `pending_entry` outputs) stays in `engine.py`. The V4.1 signal logic moves to `app/strategies/smrt_v41.py` as a class with: `name`, `default_cfg()`, `sample_cfg(rng)`, `dna_keys`, numeric/toggle param lists for ablation and sensitivity, `signals(bars, cfg)` -> per-bar (long, short), and `pine_template()`. `app/strategies/__init__.py` is a registry keyed by family name. `candidates` and `strategies` get a `family` column (default `'smrt_v41'`, backfilled); DNA includes family. optimizer, adversary, ablation, pine_export, lineage, paper, health dispatch by family. P5.1 must still pass.
- [x] **P5.3 Second family.** *(done 2026-10-28, run pending on Matrix: `app/strategies/core.py`. Long = EMA fast > mid > slow, ADX(14) > `adx_threshold`, volume / SMA(`vol_ma_len`) >= `min_rel_vol`, |close − EMA fast| <= `max_dist_ema` %, close > previous 20-bar high and > open and > previous high; short mirrored; fixed ATR(14) stop `stop_atr` and target `rr_ratio`. 10 searched parameters (3 EMAs, adx_threshold, vol_ma_len, min_rel_vol, max_dist_ema, stop_atr, rr_ratio, use_shorts); use_longs on, ADX 14, Donchian 20, 1% risk fixed. Dropped beyond the spec list: V4.1's RSI, 3-bar momentum, EMA separation/slope gates, HTF and its hardcoded ADX 22/26/28/30 extras; longs and shorts are symmetric. cfg carries `"family": "core"`. Ablation: toggle use_shorts, traps min_rel_vol / max_dist_ema / adx_threshold. Pine template = V4.1's minus the removed parts. The optimizer now sets each cfg's `tick_size` from `main.TICK_SIZE` (the F4 one-liner; first family run since F4, no stored row changes). Dry run on scratch, 5 trials/pair: ~3.7 s/trial over SMB; ablation, adversary (A2 = "E[max SR | 5 core trials]"), Pine export all ran on a core candidate. Command for Matrix: `sf.sh optimizer.py --family core --tf 1h --trials 300 --seed 5301`, after rebuilding the collector image)* `app/strategies/core.py` = the F2 earned-its-place subset: EMA stack (fast/mid/slow), ADX threshold, volume filter (`vol_ma_len`, `min_rel_vol`), late-entry distance trap (`max_dist_ema`), breakout confirmation, fixed ATR stop and R:R, longs and shorts toggles. No VWAP, no chop filter, no big-bar trap, no trailing. Aim for <= 10 parameters. Its own `sample_cfg` ranges. Pine template derived from the V4.1 one with the removed parts gone. Tests. Then hand over the `sf.sh` optimizer command for 300 trials per pair at 1h with a new base seed, with the note that A2's trial count for this family is its own search, not V4.1's 900.
- [x] **P5.4 Regime filter on V4.1, via `filters.py`.** *(done 2026-10-28 on a scratch copy: `regime` is a categorical filter feature (`==`/`!=`, values trend_up/trend_down/chop), evaluated by `FeatureComputer.regime()` with the backtest's own history bounds, i.e. A9's tag. Children #3901 (of #3214) and #3902 (of #2716) on scratch: SR/trade doubles, PSR vs 0 unchanged (0.95), trades fall 3–5×, A1 now fails on both; all four REJECTED. Not a filter. FINDINGS F8)* Register children of #3214 and #2716 with the filter `regime == chop` (daily ADX14 < 20 at signal time, the tag from P3.4), compare parent vs child on the pinned windows against a scratch copy, and run the adversary on both children. Write the result as FINDINGS F8 whatever it shows.

---

## 8a. Phase 6 — Portfolio view and a third family  (added 2026-10-29)

Goal: two questions FINDINGS F9 leaves open. (1) Does a candidate that fails on its home pair become validatable as a book across all pairs, i.e. does more data per hypothesis rescue it? (2) Does a family built from a measured pattern (F6: big moves follow low volatility, and start near the 30-day extreme in their direction), not from V4.1, have a higher per-trade SR? Definition of done: F10 and F11 written whatever they show. Rules in §10 apply; §10.9 for the live-DB run in P6.3.

- [x] **P6.1 Portfolio evaluation.** *(done 2026-10-29: `app/portfolio.py`, read-only. Each pair runs standalone through `engine.backtest`; the book re-sizes every trade as its return x the pool's realised equity at entry, because signals, stops and exits never depend on equity, only size does. An exit at the open (reverse) is realised before entries at that open; a stop/target exit comes after them. One pair = its own backtest to the cent. Daily returns spread each trade's P&L pro rata over its days (the `bucket_returns` convention), not mark-to-market. Book A2 = per-trade SR of the book's full-window trades against the home pair's own-family E[max SR], since the trials' SRs are per-trade; the daily Sharpe gets PSR vs 0 only. A trade's return is the same in the book as alone, so the book's per-trade SR is the pooled SR of the pairs. #4027 and #3214 on scratch: both books worse than the home pair alone, both still REJECTED. FINDINGS F10)* `app/portfolio.py --candidate N`: run the candidate's cfg on every pair in `main.PAIRS` with a verified tick (home pair on its pinned windows; other pairs on their windows as of the candidate's pin, as A7 cuts them), with engine execution unchanged and one shared capital pool at `risk_pct` per trade, and build one equity curve. Report per pair and for the book: trades, net, PF, max DD, per-trade Sharpe, annualised daily-return Sharpe, and the mean pairwise correlation of daily returns. A2 for the book: deflate by the trial count of the candidate's own family on its home pair (the selection happened once, there). Run on #4027 and #3214 against a scratch copy. FINDINGS F10: what the book does that the single pair doesn't, and whether any verdict changes. Tests.
- [x] **P6.2 Third family `squeeze`.** *(done 2026-10-29: `app/strategies/squeeze.py`. bb_bw_pctile is recomputed in the family exactly as `features.py` does (same sample std, previous 90 days, bar i excluded; equal on every bar in the tests), rolled with a sorted window and cached per price history because it does not depend on cfg. Taken at the signal (breakout) bar. No signal before 90 days of bars. 30-day range includes bar i, as `dist_30d_high/low`. extreme_bias = minimum position in the 30-day range, (close − low30)/(high30 − low30) for longs, mirrored for shorts; sampled 0.5..0.95, so every draw is at least "nearer the extreme". Ranges: compression_pctile 5–50, breakout_len 10–72 bars, stop_atr and rr_ratio 1.5–3.5, use_shorts 50/50. Ablation: toggle use_shorts; traps compression_pctile → 100, extreme_bias → 0. Pine uses `ta.percentrank(bbBw, 90 days)` and `ta.stdev(..., false)` to match. Regression harness passes)* `app/strategies/squeeze.py`, built from F6, not from V4.1. Long when `bb_bw_pctile` (90-day, as `features.py` computes it) is at or below `compression_pctile` AND close breaks above the highest high of the previous `breakout_len` bars AND price sits nearer the 30-day high than the 30-day low (`extreme_bias` in 0..1); shorts mirrored; fixed ATR stop and R:R target; longs/shorts toggles. Six searched parameters: `compression_pctile, breakout_len, extreme_bias, stop_atr, rr_ratio, use_shorts`. Its own `sample_cfg` ranges, ablation lists, Pine template. Tests, including the regression harness.
- [x] **P6.3 Squeeze search, run from the claude-dev container.** *(done 2026-10-29 on the live DB: candidates #5101–#6300, 6 min; optimizer now skips (seed, trial, tf, family, dna) rows already stored, so an interrupted run resumes by re-running it; one row per transaction as before. 44 passed the OOS gate, 14 with >= 30 OOS trades (5 ETH, 9 SOL; none on BTC or XRP); adversary reports #49–#62, all REJECTED on A2, SR 0.07–0.20 vs E[max] 0.38 on SOL. ETH's and XRP's E[max] (3.49, 7.81) are inflated by one 10-trade all-stops trial each; rechecked at a >= 20-trade variance, no result changes; the variance rule is left as is. FINDINGS F11)* On the live DB, following §10.9: `optimizer.py --family squeeze --tf 1h --trials 300 --seed 6101`, then `adversary.py` on every squeeze survivor with >= 30 OOS trades. FINDINGS F11 with the result, whatever it is.

---

## 8b. Phase 7 — Minimal dashboard  (renumbered from Phase 5 on 2026-10-28 and from Phase 6 on 2026-10-29; only after Phase 4 produces data worth looking at)

- [x] **P7.1** *(done 2026-10-29: `app/web.py`. **Standard-library `http.server`, not FastAPI** (decided with the owner 2026-10-29): the repo has no pip dependencies, the Dockerfile installs nothing, and stdlib runs in plain python:3.12-slim the way `sf.sh` does, with no image to build. Every request opens forge.db with SQLite `mode=ro`; only GET/HEAD, others 405. `/api/candidates` adds each candidate's latest report numbers (DSR, A3 consistency, A4 plateau, A8 p95 DD) and takes `reported=` and `limit=` too; reported candidates sort first. `/api/reports/{id}?equity=1` re-runs the candidate on its pinned windows (as the adversary does) for closed-trade equity and drawdown, cached per candidate since pinned windows make it deterministic. inf/NaN serialise as null. Tests: tests/test_web.py)* `web.py`: FastAPI, read-only, port 8091, LAN only (no Cloudflare route). Endpoints: `/api/strategies`, `/api/candidates?tf=&passed=`, `/api/reports/{id}`, `/api/health`, `/api/paper/{strategy_id}`.
- [x] **P7.2** *(done 2026-10-29: `app/static/index.html`, served by `web.py` at `/` with a CSP (scripts only from the page and cdnjs, fetches only to the same origin). Chart.js 4.4.1. Lineage tree (parent → child, verdict badge, status, promotions); candidate table, sortable on every column, default sort DSR, filters tf / family / OOS gate / adversary-reported; click a reported row → equity (IS blue, OOS purple) + drawdown charts and the nine attacks with their key number; paper vs engine table + latest paper P&L; one CUSUM sparkline per watched strategy. All DB strings are inserted as text nodes. On today's data health and paper are empty (one plumbing-test strategy, nothing promoted), and the page says so)* One static `index.html` (vanilla JS + Chart.js from cdnjs, dark theme): lineage tree with verdict badges, candidate table with sortable DSR / WF / plateau columns, equity + drawdown chart for a selected report, paper vs engine reconciliation table, health sparkline.
- [x] **P7.3** *(done 2026-10-29: every `/api/` request needs `Authorization: Bearer $WEB_TOKEN`, compared in constant time; 401 with `WWW-Authenticate` otherwise. `web.py` refuses to start without a WEB_TOKEN of >= 16 characters. The page at `/` holds no data and is served without a token (a browser cannot send a bearer header on navigation); on the first 401 it shows a token box and keeps the token in that browser's localStorage. Deployment, LAN + Tailscale only, no router forward or Cloudflare route: `docs/V2_INSTALL.md` "Dashboard")* Auth: single bearer token from env. Tailscale is the remote-access path; nothing public.
- [x] **P7.4 Jobs, forward tests, 1d.** *(done 2026-11-02: `/api/jobs` and a Jobs panel: each collector job's schedule, last start, duration, exit, next due (interval after last start, or the next weekly slot) and state (ok / failed / overdue more than 2 h past due / paused / never run), plus the newest crypto candle as a collector heartbeat, flagged after 3 h. Lineage shows a "forward test" badge with the forward-trade count from health.py's latest row. Candidates tf filter gained 1d. Read-only like the rest; needs only `docker restart strategyforge-web`.)*
- [x] **P7.5 TSP, patterns, insider panels.** *(done 2026-11-03: `/api/tsp` (latest report text, recorded IFTs, newest backtest batch on official prices if any, else proxies), `/api/patterns` (the F18 ledger, SUPPORTED > SUGGESTIVE > OPPOSITE > NOT SUPPORTED > TOO FEW, then p), `/api/insider` (clusters and open-market buys >= insider_feed.MIN_BUY_USD, last 90 days, newest 50; sales not shown). Each panel carries its caveat as static text in the page: TSP "analysis only, you place every IFT", patterns "history, not advice", insider "UNTESTED, no prediction". Read-only; `docker restart strategyforge-web`.)*

- [x] **P7.11 Systemic crash-risk panel** *(owner's spec, filed as P7.11 because P7.7 is the trend strip; started 2026-12-02; context only, no strategy logic, nothing names an instrument to buy or sell).*
  - [x] **(1)+(2) Series and zones** *(done 2026-12-02: `app/crash_risk.py`, tests/test_crash_risk.py; series added to `market_context.py` and its daily job).* T10Y2Y, CAPE, breadth (6-month % change of RSP/SPY; RSP's Alpaca bars, 2016 on, refreshed daily), NEWORDER as YoY %, BAMLH0A0HYM2 (FRED serves only from 2023-12), funding spread DCPF3M - DTB3 (1997 on) with SOFR - EFFR alongside, STLFSI4, VIX (CBOE), SAHMREALTIME; full history. As-of dates: daily series from their own date, STLFSI4 7 days after its week, monthly ones from the month's first day plus fixed release lags (CAPE 35 days, NEWORDER 58, Sahm 38), each shown; values past a maximum age count as missing. Zones as specified, NEWORDER's from the 40th / 20th percentiles of its own YoY history (shown), the "un-inverted within 90 days" badge on the yield curve. Points 0-33 / 34-66 / 67-100 by linear interpolation inside each zone between conventional anchors (shown), clamped.
  - [x] **(3)+(4) Composite and calibration** *(done 2026-12-02: F26; tables `crash_composite`, `crash_calibration`, rewritten by the daily market-context job).* Weighted mean of points (2x HY spread, STLFSI4, yield curve, Sahm), on every trading day with >= 7 of 9 published (missing ones listed per day), 1997-01-02 on; labels < 35 normal, 35-50 elevated, 50-65 stress, > 65 crisis range. Peaks per crash window and alarm tables at 65 and 50 (first crossing after 63 sessions without one; SPY's max fall over the next 252 sessions; hit >= 20%, partial 10-20%, false alarm < 10%; plus how far SPY was already down).
  - [x] **(5) Dashboard** *(done 2026-12-02: `/api/crash` in web.py, read-only; the panel at the top of index.html; explain.json `panel_crash`, `cr_*` and `cr_composite`, glossary `panel_crash`).* Nine radial gauges in the listed order (title, value, as-of and release lag, series ID, weight, zone edges, zone colour, (i)); the un-inverted badge; SOFR - EFFR under the funding gauge; a 0-100 meter with a green-amber-crimson gradient, a pointer at today's score and label, ticks at the computed crash peaks (year and value) and a bracket from the lowest of them to 100, "range reached in past crashes (computed)". The composite's (i) appends the alarm tables and crash peaks from `crash_calibration`. Footer as specified. main.py unchanged: the existing daily `market_context` job runs it.
  - [x] **Fixes 2026-12-13 (owner).** (1) Plain traffic-light zone colours, green #22c55e, yellow #facc15, red #ef4444, set once in the page's --good / --warn / --bad, so the gauges, journal and trade-window statuses, trend arrows, trend strip and status badges all use them; needle neutral; the meter's gradient unchanged. (2) Funding spread from two sources: SOFR - EFFR primary when <= 3 trading days old, else DCPF3M - DTB3, else SOFR - EFFR up to 10; stale and out of the score only when both are older than 10 trading days (VIX calendar plus weekdays past it); both values and dates on the card. History: DCPF3M - DTB3 before 2018-04, the same rule after. Composite and calibration recomputed; F26 revised (2020 peak 64.8 to 56.6, 2022 42.3 to 38.4, the May 2020 alarm at 65 gone). **2026-12-15 (owner): commercial paper primary again** (DCPF3M - DTB3 when <= 3 trading days old, else SOFR - EFFR up to 10, else DCPF3M - DTB3 up to 10; stale when both are older than 10), because SOFR - EFFR stayed calm in March 2020; recomputed, F26 revised (alarms as first computed; 2020 peak 63.7).
- [x] **P7.12 Breadth-trend gauge on the crash-risk panel** *(owner's spec 2026-12-31, filed as P7.12 because P7.10 is the quarterly readings; it replaces the proposed death-cross gauge; done 2026-12-31, F35; context only).*
  - **Series:** daily % of today's S&P 100 members above their 200-day and 50-day SMAs (`breadth_sp100`), from 2016-10-17, survivor-biased.
  - **Gauge 10:** green above 60 %, yellow 40-60 %, red below 40 %, weight 1x. Also shown: the % above the 50-day, the 20-session change, and the "narrow rally" and "washout (< 20%)" badges.
  - **Composite:** 7 of 10 gauges must be published; history, peaks and alarms are recomputed.
  - **The (i):** the standalone record (entries into red and into a washout, worst fall over 12 months, median 6-month return), plus explain.json `cr_breadth200`.
  - **Where it runs:** inside the existing daily `market_context` job (`crash_risk.run`), so main.py is unchanged.
- [x] **P7.10 Quarterly forward-test readings.** *(done 2026-11-27: `app/forward_readings.py`, job `forward_readings` every 91 days (main.py), tests/test_forward_readings.py.)* Sends via ntfy each strategy forward test's forward trades, CUSUM and alert (from health.py) and P10.5's month count of 72; for the record only, never a verdict.
- [x] **P7.9 Provenance and plain-language glossary.** *(done 2026-11-27: `app/static/glossary.json`, 89 entries, served without a token like explain.json; tests/test_glossary.py.)* Every panel heading, table column, adversary attack, lineage status, trend word and pattern verdict has an (i) that opens one shared popup: a one-line "remember it as" (20 words at most), a plain explanation (60 at most), the deeper explain.json entry where one exists, and for every panel where its data comes from, which module makes it and how often it updates. A Glossary panel lists every term A to Z. Column headers get their (i) from one label map applied as tables are drawn, and the test fails if a panel or a key the page uses has no entry.
- [x] **P7.8 Forward-trade autopsy.** *(done 2026-11-27: `app/autopsy.py`, `/api/autopsy`, a dashboard panel: one descriptive row per forward trade of #3214 and #4027 (regime tag at the signal, VIX band, weekday, hold time, return, exit), from `health.forward_trades`, the decay monitor's own list. Display only and explicitly not an input to any candidate (section 9, declined directions); a test fails if any module but web.py imports it.)*
- [x] **P7.9 System status strip.** *(done 2026-12-24, owner's spec; main.py changed, needs a collector rebuild)* `app/system_status.py`, `/api/status`, a strip of six pills at the very top of the dashboard, read-only and computed on each load. Collector: `main.heartbeat` rewrites one `heartbeat` row (ts, loop_count, code_hash, started_at, loop_sleep_s) at the end of every loop pass; green under 2 x `LOOP_SLEEP_S` (30 s), yellow under 15 min, red otherwise. Candles (newest crypto bar by open time) and Live signals (last `signals_log` evaluation, plus posted and undelivered counts over 7 days): green <= 75 min, yellow <= 3 h, red beyond. davesbridge: GET https://bridge.davesbridge.xyz/health, 3 s timeout, cached 60 s; green on 200 + JSON, red otherwise; DRY RUN ON shown in amber, never green. Equities: nothing polls Alpaca intraday, so the newest daily stock bar, judged only 09:30-16:00 New York on weekdays (US DST rule computed, no tz data needed): green from the previous weekday, yellow one weekday older, red beyond, grey when closed; holidays are not known, so the day after one shows yellow. Dashboard: web.py start time and code hash. Code hashes are `code_version.code_hash` (a digest of app/*.py): the containers have no git history. Any red pill adds one line: "<item> looks down — check: docker ps / docker logs strategyforge".
- [x] **P7.7 Market trend strip.** *(done 2026-11-20: `app/market_trend.py`, `/api/trend`, a strip at the top of the dashboard: Bull / Flat / Bear for US stocks (SPY), crypto (BTC-USD), Treasuries (IEF), gold (GLD) and the dollar (UUP), from regime_equity's fixed 200-day rule on each market's own daily closes, with the date the state began, distance from the 200-day average, changes in the last 12 months and a 12-month state bar. Read-only, computed on request. Context only: Phase 16 tested switching on it and found no edge (F22).)*
- [x] **P7.6 Market context panel with explanations.** *(done 2026-11-08: `app/market_context.py` (daily job `market_context`) stores VIX (CBOE), T10Y2Y, BAMLH0A0HYM2, SAHMREALTIME, FEDFUNDS (FRED API, key in `data/fred.env`), the CBOE equity put/call ratio (CBOE's archive to 2019-10, then CBOE's daily files) and Shiller's CAPE (`ie_data.xls` from shillerdata.com, which his Yale data page links to; the Yale copy stops at 2023-09), plus SPY's 200-day average, 50/200 crosses and weekly RSI(14), in `context` as `ctx:<name>`. `app/xls.py` reads the .xls with the standard library; it matched xlrd on all 36,236 cells. `app/regime_equity.py` tags each day trend_up/down/range x calm/vol into `equity_regime`. The dashboard's Market context panel shows each series with a fixed-rule status word, the regime tag and a sizing line from fixed VIX-percentile bands, each with an explanation from `app/static/explain.json`. FRED serves only 3 years of the high-yield spread. Context only: none of it is an entry signal (section 9).)* Context only, no strategy logic changes.
---

## 8c. Phase 9 — Equities and ETFs  (added 2026-11-01)

Goal: test the systematic-macro / CTA hypothesis on liquid ETFs under a declared trial budget, on data and execution that respect a trading session. Definition of done: F16 written whatever it shows. Rules in §10 apply throughout, the crypto regression harness (P5.1) must pass after every step, and work stops for review after each item.

- [x] **P9.1 Data layer.** *(done 2026-11-01: `app/equities.py`, tests/test_equities.py. Bars are in `candles` with `pair` = symbol and a new `session` column, added by `ADD COLUMN ... DEFAULT 'crypto'` (no crypto row rewritten; hash of the 171,735 crypto rows before a cutoff identical before and after). `ts` is 00:00 UTC of the trading date. `instruments` also records `data_start`, `data_end`, `n_bars`, `feed`, `adjustment`, `fetched_through`. Feed SIP, adjustment=all; a symbol is always re-fetched whole, because a new dividend re-bases the adjusted series. `engine.session_pairs()` scopes A7 and analyze's transfer list to the candidate's own session. Alpaca's history starts 2016-01-04 (10.82 years), so the owner added **Tiingo** (key in `data/tiingo.env`) for depth: bars are now Tiingo's adjusted series for every symbol, 19.67 years (UUP) to 33.75 years (SPY), all ten overlapping from 2007-03-01; `instruments.source` records the vendor and one symbol never mixes vendors. `--compare` on the 2,723 shared dates: same dates, 21 daily returns differ by > 0.5%, nearly all March 2020 closes, where Tiingo matches the index's real moves and Alpaca does not. Tiingo's series is the one to use. Market data is on data.alpaca.markets for paper and live keys alike; the paper endpoint is used only for GET /v2/assets.)* `app/equities.py`: daily, split- and dividend-adjusted bars from Alpaca's market data API (credentials from `/work/data/alpaca.env`, never from the repo; paper endpoint only) for a universe table `instruments` (symbol, asset_class, exchange, tick_size=0.01, session='us_equity', listed_from). Seed with 10 ETFs: SPY QQQ IWM EFA EEM TLT IEF GLD DBC UUP. Store bars in forge.db alongside crypto with a `session` column; candles for existing pairs are untouched. Backfill as far as Alpaca's free data allows and record the start date per symbol; if under 10 years, say so and propose Tiingo's free tier for deeper history (owner supplies a key). Do not scrape Yahoo. Batch commits per §10.9. Tests. Stop and report the history depth per symbol.
- [x] **P9.1b Momentum screen, read-only.** *(done 2026-11-02: `app/screen.py`, tests/test_screen.py. 1/3/6/12 months = 21/63/126/252 trading days of adjusted closes; vol = stdev of 252 daily log returns x sqrt(252); ranked by 12-month return / vol. "Top or bottom 10%" on 1-month return = the round(n x 10%) highest and lowest, at least one each: one each side with 10 ETFs. Fewer than 253 bars: skipped and listed. Rows more than 5 days behind the freshest are marked stale; the screen fetches nothing, ETF bars come from the `patterns` job, pinned to `sun@22:00` (was `7d`, which drifted) so Friday's bars are in before the screen. Output: stdout table and `screen.json` next to forge.db (atomic rename); dashboard panel "Screen" via `/api/screen`, with the caveat in the static page. Job `screen` at `mon@06:00`: `main.JobRunner` gained weekly fixed-time schedules (due once per slot; a missed slot runs at once). Takes effect after a collector rebuild. 2026-11-02 later: the job runs `screen.py --notify` and pushes a short ranking via ntfy (NTFY_TOPIC, default priority), once per data date; the date pushed is kept in `screen_notified.json` next to forge.db so the DB stays read-only; a failed push is retried next run. Also needs the rebuild.)* `app/screen.py`: for every instrument in the equities universe, total return over 1, 3, 6 and 12 months and 12-month return / 12-month realised volatility; rank by the vol-adjusted figure; flag a 1-month return in the top or bottom 10% as "short-term extreme (reversal risk)". Table to stdout, JSON for the dashboard, a "Screen" panel with the note "ranking, not a validated signal". Weekly in the collector JOBS, Monday 06:00 UTC. Tests.
- [x] **P9.1c Screen universe: top 50 US ETFs, re-ranked weekly.** *(done 2026-11-03, owner's choice of basis: `app/etf_universe.py`, tests/test_etf_universe.py. Listed = Tiingo's free supported_tickers.zip (assetType ETF, USD, NYSE/ARCA/MKT/NASDAQ/BATS, a bar in the file's last week) ∩ active tradable Alpaca assets (names). Excluded by name: ETNs, leveraged (2x/3X/Ultra/Bull/Bear/daily target), inverse ("Short" unless Short-Term/Treasury/Duration..., long/short funds kept). Ranked by median close×volume over the last 20 sessions (≥ 15), unadjusted, Alpaca SIP. Most liquid, not largest: not AUM. Every run kept in `etf_universe_runs` / `etf_universe`; the screen uses the latest list and reports who entered and left since the previous one. Members outside the research ten get Alpaca bars (2016 on, adjusted), one vendor per symbol; their `instruments` rows have no spread_bps, so engine.py refuses to backtest them. **The research universe is unchanged:** `equities.py --backfill/--snapshot/--report` and the patterns job now touch only `equities.UNIVERSE`, since a list chosen from funds that survived to today would bias any backtest. `store_bars` writes only rows that changed. `fetch_bars` ends at 21:00 UTC on the last date (a bare date was refused as recent SIP data until ~05:00 UTC). Job `etf_universe` at `sun@23:00`, timeout 1 h; the push now carries the top 15, flagged ETFs below them, and the list changes. Needs a collector rebuild.)*
- [x] **P9.2 Session-aware execution.** *(done 2026-11-01: `engine.instrument()` reads the `instruments` row; none = crypto, the old code path, and crypto never reads the cost columns. `us_equity`: daily bars only, weekend or unfinished bars refused, costs taken from the instrument whatever cfg says, so every caller (A5, A7, portfolio) gets them. Commission 0; slippage = `spread_bps` x `slippage_frac` (default 0.5) as a fraction of price, because adjusted prices make a fixed cent meaningless; spreads are set wide in `equities.SPREAD_BPS` to cover 1993-2026. `cfg["cost_x"]` carries A5's stress. Added beyond the brief: notional capped at `max_leverage` x equity (default 2, Reg-T). Gap-through stop fill at the open was already right in both sessions (`min(stop, open)`), now tested; a target gapped through still fills at the target, slightly understating winners. `windows.tf_seconds` knows 1d; optimizer, adversary and A7's tick gate are P9.3 wiring. Tests: tests/test_sessions.py.)* `engine.py`: a session model: 'crypto' (24/7, current behaviour, default) and 'us_equity' (no fills outside trading days; a stop gapped through at the open fills at the open price, not the stop price; no partial-day bars). Tick size and a cost model per instrument (commission 0, slippage as a fraction of spread; defaults documented). The crypto regression harness must reproduce to the cent. New tests for gap-through-stop and weekend/holiday handling. Stop and report.
- [x] **P9.3 First equities hypothesis under a declared budget.** *(done 2026-11-01: FINDINGS F16, all 8 testable candidates REJECTED on A2. Wiring: `--tf 1d` in optimizer, adversary, analyze; `equities.py --snapshot` writes `bar_snapshots`, and each ETF candidate names its snapshot in `cfg["bars_snapshot"]` (not DNA), so a refresh that re-bases adjusted prices cannot move its results; `optimizer.DECLARED_BUDGETS` refuses more than 100 trials or a second seed; ETF seeds come from `equities.UNIVERSE`; A7 reads ETF ticks from `instruments`; shadow features are not annotated for ETFs, which also keeps the collector's baked `annotate_new` off them. A2 for an ETF counts every core 1d trial (N = 1,000) as the brief says, stricter than crypto's per-pair count; `n_trials_home_pair` records the per-ETF 100.)* The existing `core` family on daily bars across the 10 ETFs (the systematic-macro / CTA test). Budget: 100 trials per ETF, seed 9101, 1d, declared here and not to be exceeded. Pinned IS/OOS windows per symbol by the same rule as crypto. Adversary on every survivor with >= 30 OOS trades, A2 deflated by this family's 1d trial count; A7 transfer across the other ETFs. Write FINDINGS F16 with per-trade SR, ceiling, verdicts, and how trades-per-hypothesis compares to crypto 1h. Stop and summarise.

- [x] **P9.4 Stock tracker (watchlist), display only** *(done 2026-11-27; needs a collector rebuild for the daily `tracker` job and a dashboard restart).* Facts and traditional readings for today's S&P 100, never a validated signal.
  - [x] **Universe** *(done 2026-11-27: `app/tracker.py`, tests/test_tracker.py).* The current S&P 100 from Wikipedia's constituents table (101 symbols, two share classes for Alphabet), stored in `sp100_members` with the source and the date read; a leaver is kept with `active = 0`. Each is an `instruments` row (asset_class `equity`, session `us_equity`, no spread, so the engine refuses to backtest it), with Alpaca adjusted daily bars from 2016 via `equities.backfill`. **This list is for screening today's names only.** It holds only today's members, so any history read from it is survivorship-biased: backtests on individual stocks still need a registration on P12's point-in-time member list (`stocks.db`, as Phase 15 used), never this one.
  - [x] **Fundamentals** *(done 2026-11-27: `app/fundamentals.py`, tests/test_fundamentals.py).* SEC company facts (and the SIC code from submissions) for every equity instrument, owner's User-Agent, 8 requests a second, a company fetched today skipped, only new facts written; 361k facts with filing dates in `fund_facts`. Trailing ratios in `fund_metrics`: P/E, P/S, P/B, EV/EBITDA, gross/operating/net margin, ROE, ROA, debt/equity, net debt/EBITDA, interest coverage, current ratio, FCF and FCF yield, 3-year revenue and EPS growth, 1-year share-count change, Piotroski F (9 tests), Altman Z (not for SIC 6000-6999), each with its percentile in the S&P 100 and in its 2-digit SIC group (3+ peers). Flow items are the last four quarters, Q4 derived as the year minus Q1-Q3; the tag with the most recent data wins (companies switch tags); market cap uses diluted weighted shares (the cover-page count is per class); Berkshire's price-based ratios are left out (facts per class-A share, price class B). Missing facts show as a dash, never estimated; forward P/E, PEG and estimates say "not available (paid estimates)". Daily job `tracker` (main.py).
  - [x] **Watchlist** *(done 2026-11-27: table `watchlist` (ticker, added_by 'user' or a screen name, added_on, trigger_values JSON, status active / lapsed / removed, status_on, notes); `watchlist.py add / remove / list`; token-gated `POST /api/watchlist` and `DELETE /api/watchlist/<ticker>` that validate the ticker against `instruments` (equities only) and write through `web.connect_watchlist()`, the one read-write connection, fenced by an SQLite authorizer to inserts and updates of `watchlist`; everything else in web.py stays mode=ro. Rows are never deleted: a user's remove marks the row removed, a screen's row lapses. tests/test_watchlist_tracker.py.)*
  - [x] **Screens** *(done 2026-11-27: `app/screens.py`, tests/test_screens.py; thresholds declared in RESEARCH_BACKLOG "Tracker screens" and shown on screen).* Daily in the `tracker` job: momentum (top decile of the S&P 100 by 12-month return / volatility, excluding the top 10% by 1-month return), value_quality (Piotroski F >= 7, P/E below its 2-digit SIC median in the S&P 100, FCF yield > 0), insider_cluster (>= 3 open-market purchases by >= 2 insiders in 30 days, by transaction date, from Edgar Alert's data already pulled into `insider_txns` by `insider_feed.py`: no new mount needed). At most 10 names each; a name that stops qualifying lapses; user rows are never touched; nothing is deleted. First run: momentum 9 names, value_quality 6, insider_cluster 2.
  - [x] **Tracker panel** *(done 2026-11-27: `/api/tracker`, the dashboard's Tracker panel, tests/test_tracker_panel.py).* One row per watchlist ticker: price, 1-day / 1-month / 12-month change, the ratios with their S&P 100 and SEC-sector percentiles, F-score, Altman Z, forward P/E and PEG as "n/a" (paid estimates), who added it and why (trigger values on hover), an add form and a remove button for the owner's rows; an (i) button per metric and screen from `explain.json` (23 new `t_` entries, written for a reader with no finance background). Footer: "Facts and traditional readings, not recommendations. Nothing here is a validated signal." The no-"buy"/"sell"-plus-ticker test covers every string the endpoint returns and the page's text.
  - [x] **Any US-listed name** *(done 2026-11-28, owner's request).* The watchlist accepts any active, tradable US-listed symbol (stocks and funds), checked against Alpaca's list kept in `tradable_assets` (13,520 symbols, refreshed by the daily `tracker` job; the dashboard's fenced connection may read it, never write it). An added name gets an `instruments` row (no spread: never backtested), Alpaca bars and SEC facts within the hour (job `tracker_new`, hourly), and percentiles computed against the S&P 100 without joining that group. The screens stay on the S&P 100.
- [x] **P9.5 Trade windows on the Tracker** *(done 2026-11-29; owner's spec and amendment, display and journal only, no order routing, no change to strategy logic or forward tests).*
  - [x] **(1)+(2) Universe, floors, screens, trend arrows** *(done 2026-11-29: `app/trade_windows.py`, tests/test_trade_windows.py; daily inside the `tracker` job).* Universe: tracked names with bars and SEC facts, 50-session average dollar volume >= $20M; POSITION also needs a 10-K/10-Q with usable SEC facts within 120 days, else grey with that date. POSITION P1-P5 and SWING S1-S5 as specified, top 10 each; position near-misses (4 of 5) grey with the failed rule named; sector warning above 4 of 10 in one 2-digit SIC; earnings-within-10-days flag from last year's filing dates (+-3); "why listed" and "what would remove it" on every row; swing method stop. Arrows per the amendment: each name is scored as of a date (bars to that day, facts filed by then), so the comparison states are recomputed, not reconstructed: price rules 5 sessions back, fundamental rules the state before the latest filing, P/E both; sector medians and the RS cut held at today's values; projection only when green and under 60 sessions or 2 quarters. Stored per close: `tw_scores` (full JSON per window and ticker) and `tw_gaps` (every rule's value, threshold, slack, comparison slack, comparison date, arrow). First run (close 2026-11-27): POSITION 1 listed (MU), 13 near-misses; SWING 7 listed. Day trading declined for this data (RESEARCH_BACKLOG).
  - [x] **(3) Paper baskets** *(done 2026-11-29: `trade_windows.run_baskets`, inside the daily `tracker` job).* One equal-weight basket per window from its top 10: POSITION rebalanced at the first trading day's open each month, SWING at each week's first trading day's open, each with the list scored at the latest close before; 5 bps slippage on traded value, no commission; cash (earning nothing) when nothing is listed. Replayed whole from inception each run and stored in `tw_basket_nav` (daily NAV, SPY from the same inception, holdings), `tw_basket_rebal` (list used, constituents, turnover) and `tw_basket_periods` (each holding's start, end, return: the hit rate). Inception: the close of 2026-11-27; the first fills are 2026-11-30 (swing) and 2026-12-01 (position). Label: "paper basket, forward record from <inception date>; not a validated strategy".
  - [x] **(4) Journal** *(done 2026-11-29: `app/journal.py`, tests/test_journal.py).* `trades_journal` (ticker, window, entry date and price, optional size, notes, exit date and price) written only through `POST /api/journal` and `POST /api/journal/<id>/close` (token; the fenced connection now allows inserts and updates on `watchlist` and `trades_journal` only; the entry or exit price defaults to the last close, read on a mode=ro connection) or `journal.py add/close`. Daily status in `journal_status` (history kept) by the fixed POSITION and SWING rules, each reason with its triggering number; open trades show P&L, drawdown from peak, days held; closed trades P&L and SPY over the same dates.
  - [x] **(5) Evaluation** *(done 2026-11-29: `app/screens_report.py`, inside the daily `tracker` job).* After each month ends, `data/reports/screens_<YYYY-MM>.md` (written once): each basket's and the journal's return, hit rate, max drawdown and turnover against SPY, for the month and since inception. When a basket first has six full months, the FINDINGS entry with its numbers is written to `data/reports/findings_auto_<window>.md` and an ntfy notice sent; the collector cannot write `docs/FINDINGS.md` (it mounts only `data/` and must not commit), so `screens_report.py --append-findings`, run from claude-dev, appends it unchanged under the next F number for a commit.
  - [x] **(6) Dashboard** *(done 2026-11-29: `/api/windows`, `/api/journal`, panels "Trade windows" and "Trade journal" above the Tracker; tests/test_windows_panel.py, tests/test_journal.py).* Each window: listed rows with "why listed" (the five values), "what would remove it" (value, bar, margin, arrow, comparison date and projection on hover), earnings flag, swing method stop, "mark as traded"; position near-misses and stale-fact names in grey; sector warning; the paper basket's curve against SPY with return, max DD, hit rate, turnover and its label. Journal: open and closed trades with status colour and reason, history on hover, "close trade". (i) on each window (the method and its source), each criterion P1-P5 and S1-S5, the arrows, the basket, the journal and the flags: 22 new `explain.json` entries; the panels are in the glossary with provenance. Footer: "Screens rank by stated rules; nothing here is a validated signal. Baskets and marked trades are the forward record."

---

## 8d. Phase 10 — Pre-registered ETF portfolio test  (added 2026-11-01, done 2026-11-01: FAIL, FINDINGS F17)

Goal: the test F16 says is the honest next one: a diversified, volatility-scaled book, scored against buy-and-hold so drift cannot pass for skill. Definition of done: F17 written whatever it shows. This rule is written down before any portfolio backtest exists. It is one hypothesis, N = 1: no search, no parameter changes after the first run. A fix to rule semantics is allowed only with a written reason, as in F12.

- [x] **P10.1 Portfolio evaluator.** *(done 2026-11-01: `app/etf_portfolio.py`, tests/test_etf_portfolio.py. Read-only; PSR is `validation.probabilistic_sharpe`. A sleeve is 1/10 of equity; the rule's cap makes 2x total notional automatic. The first signal is 2008-03-31, the first month-end with a month-end 12 back, so the first fill is 2008-04-01.)* `app/etf_portfolio.py`, read-only on forge.db, reads snapshot `etf-2026-10-30` only. Tests with known answers.
- [x] **P10.2 The test.** Stop and report. Rule, fixed here:
  - Universe: the ten ETFs. Window: 2007-03-01 (all ten trading) to 2026-10-30, trading from 12 months later.
  - Signal, on each month's last trading day: an ETF is held if its 12-month adjusted return is > 0, otherwise that sleeve is in cash. Long or flat, no shorts (F16: shorts lost).
  - Size: each held ETF targets 10% annualised volatility, from 60 trading days of returns, capped at 1/10 of equity x 2 per sleeve; total notional at most 2x equity.
  - Fills: next trading day's open, costs from `instruments`. Cash earns nothing, which is against the rule.
  - Benchmark: equal-weight buy-and-hold of the same ten, rebalanced monthly, same costs.
  - Pass: PSR vs 0 >= 0.95 on monthly returns of book minus benchmark, N = 1 (about annualised excess Sharpe 0.38 over 18.6 years). Report also: CAGR, max drawdown, 2x cost, fills one day later, each sleeve's share of return, and a benchmark volatility-matched to the book.
  - A pass earns a forward test on data after 2026-10-30, not a promotion.

- [x] **P10.3 Calendar-effects study on the ETF universe** *(planned 2026-11-27; registration written and approved by the owner as written 2026-11-27; done 2026-11-27: 2 of 39 scored tests pass, both month end in Treasuries (IEF p 0.000016, TLT p 0.00041); everything else fails. FINDINGS F24.)* Mechanical note fixed before the run: each ETF's first and last calendar month in the data are left out of every test, since a partial month cannot say which days are its first three or last five. The hypothesis list is RESEARCH_BACKLOG B8, fixed before this registration. One test per hypothesis and ETF, run once.
  - **Data:** the research ten (`equities.UNIVERSE`) in snapshot `etf-2026-10-30`, each from its first bar to 2026-10-30; daily close-to-close returns of adjusted closes. Calendar days are those ETF's own trading days; the third Friday is the calendar's (if it was a holiday, the week still counts).
  - **Hypotheses**, each "on" days against all other days of that ETF:
    - C1 turn of month: the last trading day and first three of each month; one-sided, higher.
    - C2 day of week: each weekday against the other four, two-sided; the hypothesis's p is the smallest of the five times 5.
    - C3 options-expiration week: the Monday-Friday week holding the month's third Friday; one-sided, higher.
    - C4 month end: the last five trading days of the month; one-sided, higher.
  - **Statistic:** Welch's t on mean daily return, on days against off days, with the normal tail for p (n is in the thousands). Effect reported in basis points a day and in percent a year of on days.
  - **Pass, per test:** p < 0.05 / 40 = 0.00125 (Bonferroni over 4 hypotheses x 10 ETFs), **and** the same sign in both halves of that ETF's history. F18 already tested C1 on SPY: that row is reported but counts as a repeat, not new evidence (it can neither pass nor fail anew); the bar stays 0.05/40.
  - **Also reported, information only:** each test's p before correction, the halves, and 2x the ETF's quoted spread charged on entering and leaving the on-days (whether an effect would survive trading it).
  - **What follows:** a pass is a calendar fact, not a strategy: it earns a cost-inclusive trading-rule registration of its own, never a direct entry signal (section 9). Written up as a FINDINGS entry whatever the result. A further calendar idea (Halloween, holidays, pre-FOMC) is a new registration counted against this family. *(Code: `app/calendar_effects.py`, tests/test_calendar_effects.py, committed before the run.)*

- [x] **P10.4 Treasury month-end rule, cost-inclusive** *(backlog B10, earned by F24; registration written and approved by the owner as written 2026-11-27; done 2026-11-27: FAIL for IEF and TLT against buy-and-hold (PSR 0.677, 0.674), though the rule earned more with far less risk and beats cash at PSR 0.999+. FINDINGS F25.)* N = 1 per fund, IEF and TLT, run once each. It counts F24 as trial 1 of this family; a variant (other days, other funds, leverage) is a new registration.
  - **Rule:** hold the fund from the open of the month's fifth-last trading day through the close of its last trading day; otherwise hold cash earning the 3-month Treasury yield (`macro_series` y3m, the latest value usable that day). The days are known in advance from the exchange calendar, so the entry is placed on the open of the fifth-last day, not after seeing anything. Costs: the instrument's quoted spread (half per side, from `instruments`), on every entry and exit; about 12 round trips a year.
  - **Benchmark:** buy-and-hold of the same fund over the same days, same costs.
  - **Data:** snapshot `etf-2026-10-30`, each fund from its first full month (2002-08) to 2026-09, the months F24 used.
  - **Pass, per fund:** PSR vs 0 >= 0.975 (0.95 corrected for two funds) on monthly returns of the rule minus buy-and-hold. Also reported, information only: CAGR, max drawdown, volatility, time in the market, 2x costs, entry a day later (the open of the fourth-last day), both halves, and the rule against cash alone.
  - **Caveat stated now:** most of a bond fund's return is its yield, earned every day; the rule gives up roughly three quarters of that, so against buy-and-hold it starts behind and the month-end edge must make it up. A FAIL against buy-and-hold with a PASS against cash would mean "a real but small effect, not worth the yield given up", and would be written so.
  - **What follows:** a pass earns a forward test on data after the snapshot, never a direct entry signal. Written up as a FINDINGS entry whatever the result. *(Code: `app/treasury_month_end.py`, tests/test_treasury_month_end.py, committed before the run.)*
- [ ] **P10.5 Month-end Treasury exposure vs cash, forward only** *(backlog B11, from F25; registration written and approved by the owner as written 2026-11-27).* Trial 2 of the Treasury month-end family (F24/F25 are trial 1). A different question from P10.4: not "beats holding bonds" but "beats sitting in cash".
  - **Rule:** P10.4's, unchanged: hold the fund from the open of the month's fifth-last trading day through the close of its last trading day, half the quoted spread on every entry and exit; otherwise cash at the 3-month Treasury yield (`macro_series` y3m, latest value usable that day).
  - **Benchmark:** cash alone at the same yield, every day.
  - **Funds:** IEF and TLT, each its own test.
  - **Forward only:** the first month is **December 2026**, the first whose month-end window opens after this registration could be approved (November's opened on 2026-11-20). Bars are the live Tiingo adjusted closes in `candles` (refreshed weekly by the patterns job), never the snapshot, which ends 2026-10-30.
  - **Fixed size, one verdict:** the verdict is read once, on the first **72 forward months (December 2026 to November 2032)**, and never earlier. Quarterly readings may be printed for the record; none of them can end the test, pass it or change it. At F25's historical strength (excess Sharpe vs cash about +0.85 IEF, +0.67 TLT) the bar needs about 64 and 103 months respectively, so IEF would be expected to clear it and TLT may not; that is stated now so neither result is a surprise.
  - **Pass, per fund:** PSR vs 0 >= 0.975 (0.95 over two funds) on the 72 monthly returns of rule minus cash.
  - **Caveats stated now:** the effect is published (bond index extension at month end) and may fade; the forward window may hold very different rate moves from 2002-2026. Neither is a reason to change the rule once registered.
  - **What follows:** a pass means month-end Treasury exposure is a validated cash alternative for that fund, and may be shown as such on the dashboard with its numbers; it is still never a trading signal for anything else. A fail ends this family. Written up as a FINDINGS entry either way.
  - [x] **P10.5.1 Evaluator.** *(done 2026-11-27, before any forward month exists; tests/test_treasury_month_end.py.)* `treasury_month_end.py --forward`: the P10.4 code with the window fixed to December 2026 on and the cash benchmark, read-only on `candles`; refuses to print a verdict before 72 forward months exist. Tests.
---

## 8e. Noteworthy: the pattern ledger  (added 2026-11-01, done, FINDINGS F18)

- [x] **Ledger.** `app/macro_data.py` (Treasury, CBOE, BLS, NY Fed, Tiingo; each value carries its release date) and `app/patterns.py`, list committed before the first run. The `patterns` job re-tests weekly; `tsp_report.py` prints live patterns with their evidence and label under "Noteworthy". All of this takes effect only after a rebuild. A new pattern needs a commit before it runs, and the failures stay in the ledger.

---

## 8f. Edgar insider feed  (added 2026-11-01)

- [x] **Stage 1, feed and digest.** `app/insider_feed.py` pulls Edgar's read-only `/api/export` into `insider_txns` and `insider_clusters` and sends one daily ntfy digest of clusters and open-market buys of at least $100K, or a warning if Edgar is down or stale. Lines say UNTESTED and predict nothing. The S&P 100 and four crypto-linked tickers are muted in Edgar, so they store data without pushing. Crypto tokens have no insiders; only listed companies link to them.
- [ ] **Stage 2, the event study.** Pre-register a rule on SEC's Form 4 history before testing. Score each stock against the market. The universe must include companies that later shrank or vanished. Only a pass may change the message. *(Folded into P13 below, as its Form 4 family.)*

---

## 8g. Modules and roadmap  (added 2026-11-02)

Roadmap only: nothing here is built until it gets its own section with checklist items. Phase numbers 9 and 10 are used, so the deferred phases start at 11.

### Modules

| module | state | evidence |
|---|---|---|
| **crypto** | Live research. Forward tests #3214, #4027 and #5833 (SOL squeeze, F19) running (`forward_test`). No further 1h family searches. | F9-F11, F13 |
| **equities** | Phase 14's cross-sectional momentum on 26 sector and country ETFs FAILED (F20). Phase 9 done: Tiingo adjusted daily bars for 10 ETFs, frozen in snapshot `etf-2026-10-30`; core 1d budget spent, all 8 testable candidates REJECTED. Phase 10's pre-registered ETF trend book FAILED against buy-and-hold. | F16, F17 |
| **tsp** | **Retired 2026-11-08.** No tactical rule (timing to G, or C/S/I rotation) beat 100% C on 2003–2026 data; too few events to validate any rare-trigger rule; decision is a holding preference, not a research question. The `tsp` job and the dashboard panel are gone; `app/tsp_*.py`, the `tsp_*` tables and F12/F14 stay as the record. | F12, F14 |

**TSP: drawdown control stated as a risk preference.** *(done 2026-11-02: `tsp_report.cost_line` prints the cost from the stored backtests; the framing note is `report.framing` in `tsp_config.json`.)* `trend_filter` already is a monthly drawdown-control rule (at most 1 move a month, inside the 2-a-month limit). What is missing is the report saying what it costs. On official prices (F14): CAGR 9.8% vs 11.2% for 100% C, max drawdown 34% vs 55%. The cost is not even over time: it won 2004-09 (10.9 vs 2.0) and trailed by 4.2 and 5.5 points a year in 2010-19 and 2020-. The daily report should present it as "you give up return to avoid deep drawdowns", with those numbers, never as a way to beat C. A different drawdown rule would be a new hypothesis, registered before it runs, max 2 transfers a month.

### Deferred phases

| phase | scope | deferred because |
|---|---|---|
| **P11** Portfolio / regime mode across asset classes | One book over crypto, ETFs and TSP funds, sized by volatility or regime. | Needs a fresh rationale. F16 (no timing skill per ETF) and F17 (the ETF trend book failed against buy-and-hold) remove the case it was meant to build on. Needs its own pre-registration and a benchmark that drift cannot beat by itself. |
| **P12** S&P 100 stocks *(superseded by §8i: S&P 500 on free data, revised rule awaiting approval)* | Daily bars for the S&P 100 with a **point-in-time** constituent list (members as of each date, including names later dropped, merged or bankrupt). | Survivorship bias: today's list only contains the winners. Needs a constituent-history source first; a vendor will be proposed when the phase starts. Follows P11's verdict, not its success. |
| **P13** EDGAR event study *(first test planned in §8i, awaiting approval)* | Measure what each SEC filing type does to the filer's price before any notification claims it means anything. Universe P12's. | Needs P12's point-in-time universe and daily bars. |
| Derivatives (options, futures) | Out of scope. | No engine (no greeks, expiries, margin or roll model) and no evidence of an edge in the underlyings to express. |

### P13 in detail: filing types to study

Data: Edgar Alert's data where it carries the type; otherwise SEC EDGAR's own free submissions and full-index files (declared User-Agent, within SEC's rate limit). Every event is timestamped by EDGAR's **acceptance time**, not the period it covers: a filing accepted after 16:00 ET or on a non-trading day enters at the next open. No pushing of any of these until their study passes.

| family | forms / items | why it might move the price |
|---|---|---|
| Insider trades | Form 4 (open-market buy P, sale S, option exercise, 10b5-1 flag), Form 3, Form 5, Form 144 (proposed sale) | Insiders know the business; clustered buys are the classic claim. Absorbs §8f Stage 2. |
| Ownership and activists | SC 13D and 13D/A (≥5% with intent to influence), SC 13G/13G/A (passive ≥5%), 13F-HR (quarterly holdings, 45 days late) | An activist stake often moves the stock; 13G and 13F mostly do not, which is itself worth measuring. |
| 8-K: results and guidance | Item 2.02 results of operations (earnings), 7.01 Reg FD, 8.01 other events | Earnings surprise and post-announcement drift. |
| 8-K: deals and financing | 1.01 material agreement, 1.02 termination of one, 2.01 acquisition or disposal completed, 2.03 new debt, 2.04 debt accelerated, 3.02 unregistered share sales, 3.03 change to holders' rights | Financing and dilution, deal risk, default triggers. |
| 8-K: distress and accounting | 1.03 bankruptcy, 2.05 exit or restructuring costs, 2.06 impairments, 3.01 delisting notice or listing-rule failure, 4.01 auditor change, 4.02 prior financials can no longer be relied on (restatement) | The largest negative moves; 4.02 and 3.01 are the classic red flags. |
| 8-K: people and control | 5.01 change in control, 5.02 officer or director departure or appointment (CEO and CFO exits separately), 5.03 bylaw or charter change, 5.07 shareholder vote results | Surprise CFO exits are a known negative signal. |
| 8-K: cyber | 1.05 material cybersecurity incident | New item since Dec 2023, few events; may stay too thin to test. |
| Periodic reports | 10-K, 10-Q (going-concern language, material weaknesses), NT 10-K and NT 10-Q (late filing) | A late-filing notice is a known negative signal. |
| Offerings | S-1, S-3, 424B prospectuses, S-8 | New shares mean dilution; shelf takedowns often drop the price on the day. |
| M&A and tender offers | S-4, 425, SC TO-T (third-party tender), SC TO-I (issuer buyback tender), SC 14D9 (target's response), DEFM14A | Target premium, acquirer discount, arbitrage spread. |
| Proxy | DEF 14A, PRE 14A, DEFA14A, DFAN14A (proxy fight material from dissidents) | Proxy fights and contested votes. |
| Exits and structure | Form 25 (delisting), Form 15 (deregistration), Form 10 (spin-off registration) | Delisting and going dark are negative; spin-offs have a documented post-spin drift claim. |
| SEC correspondence | CORRESP and UPLOAD (SEC comment letters, released with a delay) | Comment letters on revenue recognition are a claimed warning sign. |
| Foreign filers | 6-K, 20-F, 40-F | Same events for non-US issuers; kept separate because timing and content differ. |

Rules for P13, written now so they cannot be bent later:

- **Each (filing type × direction × horizon) is one trial.** The list above is roughly 50 types; at three horizons (1, 5 and 20 trading days) that is ~150 trials, and the significance bar is deflated by that count, the same way A2 is. Adding a type later adds to the count; dropping a type that failed does not remove it.
- **Score against the market**, as abnormal return over a beta-adjusted benchmark, with costs. Overlapping events for the same stock in the same window are flagged, not double-counted.
- **Registered before the first run**: the type list, the horizons, the benchmark and the pass rule are committed first; the results, including every type that shows nothing, go into FINDINGS.
- **Notifications only quote measured numbers.** A type that passes may say "historically, N events, mean abnormal return X% over D days, CI ...". A type that has not been tested says UNTESTED. Nothing says "buy" or "sell".

---

## 8h. Phase 14 — Pre-registered cross-sectional momentum, sectors and countries  (added 2026-11-07, approved by the owner as written 2026-11-08, done 2026-11-08: FAIL, FINDINGS F20)

Goal: the breadth test F9-F17 point to. Every timing test so far had too few
independent bets per hypothesis. A cross-sectional rule ranks many assets at
once, so one hypothesis makes about 26 bets a month. Definition of done: F20
written whatever it shows. **This rule is written before any of its data is
fetched or any backtest exists. Nothing in P14.1-P14.3 starts until the owner
approves this section as written.** One hypothesis, N = 1: no search, no
parameter changes after the first run. A fix to rule semantics is allowed only
with a written reason, as in F12.

Prior evidence, stated so a fail is not a surprise: industry momentum
(Moskowitz and Grinblatt 1999) and country momentum (Richards 1997;
Asness, Moskowitz and Pedersen 2013). The effect was published before or near
the start of this window and is reported to have weakened since, so most of
this sample is out-of-sample to the literature. A FAIL is a likely outcome.

The rule, fixed here:
- **Universe, 26 ETFs, fixed by launch cohort, not by later success:**
  - the 9 original Select Sector SPDRs, launched 1998-12-22: XLB XLE XLF XLI XLK XLP XLU XLV XLY;
  - the 17 original iShares MSCI country funds (WEBS), launched 1996: EWA EWO EWK EWC EWQ EWG EWH EWI EWJ EWM EWW EWN EWS EWP EWD EWL EWU.

  All 26 still trade (Tiingo's list, checked 2026-11-07), so no delisted fund
  is missing and the cohort has no survivorship bias. Later funds (XLRE 2015,
  XLC 2018, EWZ, EWY, EWT...) are outside the cohort and stay out. The top-50
  screen list is **not** used: it was chosen from funds that exist today.
- **Data:** Tiingo adjusted daily bars, one vendor per symbol, frozen in a new
  snapshot `xsmom-<date>` before the run.
- **Signal**, on each month's last trading day: momentum = adjusted return from
  the close 12 month-ends back to the close one month-end back ("12-1": the
  latest month is skipped, the standard guard against short-term reversal).
- **Selection:** the top 3 of the 9 sectors and the top 6 of the 17 countries
  (about a third of each). Ties broken by symbol.
- **Weights:** the book is 50% sector sleeve, 50% country sleeve, equal weight
  inside each. Long only, fully invested, no leverage, no cash, no shorts.
- **Fills:** next trading day's open, rebalanced to target weights each month.
  Costs: half the quoted spread per side, spread 5 bps for the sector funds and
  15 bps for the country funds, wide on purpose to cover the early 2000s.
- **Benchmark:** 50% equal weight of the 9 sectors plus 50% equal weight of the
  17 countries, rebalanced monthly with the same fills and costs. The benchmark
  holds the same assets, so market drift cannot pass for selection skill.
- **Window:** first signal 1999-12-31 (its 12-month-back close is 1998-12-31,
  the first month-end with all 26 trading), first fill 2000-01-03, through the
  snapshot's last bar. About 26.8 years, ~322 months.
- **Pass:** PSR vs 0 >= 0.95 on monthly returns of book minus benchmark, N = 1:
  an annualised excess Sharpe of about 0.32. Also reported, information only:
  CAGR, max drawdown, volatility, turnover; each sleeve's excess on its own;
  2x costs; fills one day later; 2000-2012 and 2013-2026 separately; and the
  top-third minus bottom-third spread.
- **What follows:** a pass earns a forward test on data after the snapshot, not
  a promotion. A fail is written up as F20 and ends this hypothesis: a variant
  (another lookback, sleeve size or universe) needs its own registration and
  counts this as trial 1 of its family.

Build, once approved:
- [x] **P14.1 Data.** *(done 2026-11-08: `equities.XSMOM_UNIVERSE`, `RESEARCH_SYMBOLS`, `seed_xsmom`, `--set xsmom`; scratch test on XLE (vendor switch), XLB and EWJ, then live: 26 Tiingo series, countries from 1996-04-01, sectors from 1998-12-22, through 2026-11-06. Snapshot `xsmom-2026-11-06`, 194,025 bars, sha256 b6cf91d5...8b0c. The patterns job's Tiingo refresh now covers all research symbols (36 + 8 macro requests a week, under Tiingo's 50 an hour).)* A second research list in `equities.py` (`XSMOM_UNIVERSE`), Tiingo bars from launch, snapshot `xsmom-<date>`. Eight of the sector funds are in the screen's top 50 with Alpaca bars since 2016; research needs Tiingo's from 1998, so those eight switch vendor (one series per symbol) and `etf_universe.py` stops fetching any symbol in a research list. Spreads as above in `instruments`. Tests.
- [x] **P14.2 Evaluator.** *(done 2026-11-08: `app/xsmom.py`, tests/test_xsmom.py, committed before the run. It reuses Phase 10's simulator, month ends, monthly returns and PSR, so the fills, costs and the last partial month are handled as in F17.)* `app/xsmom.py`, read-only, snapshot only, PSR from `validation.probabilistic_sharpe`. Tests with known answers (a hand-built 3-asset case).
- [x] **P14.3 The test.** *(done 2026-11-08: FAIL. Excess Sharpe -0.062, PSR 0.374. FINDINGS F20.)* Run once. Write F20. Stop and report.

---

## 8i. Phases 12 and 13 — Point-in-time S&P 500 universe, then the material-agreement drift test  (added 2026-11-08; owner chose free data only and route A + B 2026-11-08; revised rule approved by the owner as written 2026-11-09)

Why: F20 and the literature behind it. Price momentum mixes news-driven moves,
which tend to continue, with moves on no news, which tend to reverse (Chan 2003).
The owner's hypothesis: momentum that follows a new contract, partnership or
expansion continues while the news plays out. That effect lives in single
stocks, not ETFs, so it needs a stock universe free of survivorship bias (P12)
and timestamped news (P13). **No paid data.** Two routes, both free:

- **A. History, with a worst-case rule for what free data lacks.** Fast to an
  answer (months), biased in a known direction, and the rule pays for the bias.
- **B. Forward recording from the day it starts.** Clean (no survivorship, no
  look-ahead), slow (years). It also serves as A's forward test.

**Approved 2026-11-09.** SEC's User-Agent contact is the owner's, kept in `/data/sec.env` (not in the repo) and sent to SEC only.

Vendors considered and set aside by the owner (no paid services): EODHD, Norgate
(Windows-only updater), Sharadar. Checked 2026-11-08: Tiingo's free data has many
acquired former members (Celgene, Time Warner, Xilinx) but **none of Lehman, Bear
Stearns, WaMu, Wachovia or Countrywide**, and its WB is now Weibo. Bankruptcies
are exactly what a long-only test would most like to forget, so route A cannot
simply skip them.

### P12. Point-in-time S&P 500 members and their daily bars (free)

- **Members:** `fja05680/sp500` on GitHub (MIT; per-date member lists from 1996,
  last updated 2026-09-07), built from Wikipedia's change log plus a book's
  dataset. Not independently verified, so it is checked against Wikipedia's
  "Selected changes" table, and the per-date member count must stay 490-510
  from 2005 on.
- **Identity:** each member is mapped to its SEC CIK (SEC's ticker files, then
  EDGAR company search by name, by hand where needed). The CIK, not the ticker,
  is the company: a renamed company keeps its history, and a reused ticker
  (Wachovia's WB, now Weibo) is not mistaken for it.
- **Prices:** Tiingo's free tier, adjusted daily bars. A company counts as
  **priced** only if its series covers every day it was a member from 2005 on;
  a series that starts late, stops early or belongs to a ticker's later owner
  makes it **unpriced** for the dates it misses. The free tier's 500 new
  symbols a month (about 450 after the research sets) means ~1,100 tickers take
  about three months: a daily collector job fetches ~15 new symbols a day,
  restartable.
- [ ] **P12.1 Members + CIK map.** *(done as far as free data allows, 2026-11-10: 969/1,036 intervals mapped, adding SEC full-text search for the company's own '(NYSE: TICKER)' with a ticker-fit guard; 67 unmatched, mostly bankruptcies under OTC Q-tickers. Earlier, 2026-11-09: `app/stocks.py`, tests/test_stocks.py. Members: 1,036 intervals from 2004, 998 tickers, fja05680 through 2026-08-18 plus 12 later Wikipedia changes; 495-507 members on every date from 2005; 684/747 Wikipedia changes matched within 7 days, the misses explained by fja05680 using a company's latest ticker (MDLZ for Kraft, BKNG for Priceline). CIKs: 847/1,036 mapped (Wikipedia current table 502, change-log name for that ticker 216, SEC current ticker with name agreement 127, date-paired name the ticker fits 2), every one checked against the company's SEC 10-K/10-Q history. 189 unmatched: next, SEC full-text search for the company's own '(NYSE: TICKER)' in its filings during the interval. A spot-check rejected two looser methods (date pairing without a ticker fit, and inferred renames: Bear Stearns had mapped to Intuitive Surgical); see `link_renames`, kept but unused.)* `pit_members` (cik, ticker, start, end) in a separate `/data/stocks.db`, not forge.db (~5 million bars should not share the collector's lock). The Wikipedia cross-check and the 490-510 count. Unmatched members listed. Tests.
- [ ] **P12.2 Bars.** *(started 2026-11-09: `app/stock_bars.py`, job `stock_bars` daily, ≤ 15 new tickers a run, ≤ 400 a month; 1,281 tickers wanted (interval tickers, SEC current tickers of mapped CIKs, SPY), ~3.5 months; first 15 fetched by hand. Tiingo's ABI, ADCT and ACV belong to later companies: the coverage check, not the fetch, decides what is priced.)* Daily job `stock_bars`, ~15 new symbols a day within Tiingo's free quota, into stocks.db, batch commits, restartable (§10.9), a scratch copy first. Needs a collector rebuild. Then frozen as snapshot `sp500-<date>`.
- [x] **P12.3 Report.** *(done 2026-11-10: `event_drift.coverage`, FINDINGS F21. 7,919 eligible events; 13.2% at companies Tiingo's free data cannot price (limit 5%), ~2.8% lost at 67 unmapped members (limit 2%). **Route A not testable on free data; P13.1-P13.3 for route A are not run.** By period: 2005-2010 22.5% unpriced, 2011-2015 8.0%, 2016-2026 2.6%.)* Members per date, the priced share, and **the share of eligible events at unpriced members** (see the stop rule below). Tests.

### P13. One pre-registered test: drift after a material agreement

The first test from the filing-type list in "P13 in detail" above, and trial 1 of
that family under its rules. One hypothesis, N = 1, written before any filing or
price is fetched. A fix to rule semantics is allowed only with a written reason,
as in F12.

The rule, fixed here:
- **Universe:** S&P 500 members on the event day (P12), point in time, by CIK.
- **Events:** 8-Ks reporting **item 1.01, entry into a material definitive
  agreement**: contracts, partnerships, licences, supply deals. Window 2005-01-01
  (the item codes started 2004-08-23) to the snapshot end. Excluded, so the event
  is the agreement and not something else:
  - filings that also report 2.02 (results), since earnings would drive the move;
  - filings that also report 2.03 (a new debt obligation): routine credit facilities;
  - a 1.01 filing by the same company within 20 trading days of its previous one (only the first counts).
- **Timing:** EDGAR's acceptance time. Accepted before 09:30 ET on a trading day:
  the reaction day d0 is that day. Otherwise d0 is the next trading day.
- **Reaction:** the stock's abnormal return on d0, close before acceptance to
  close of d0, against SPY with beta from the 250 trading days before d0 (at
  least 120 needed). The "strong reaction" filter: abnormal return at or above
  **2 sigma**, where sigma is the stock's daily abnormal-return volatility over
  those days.
- **Trade:** buy at d0+1's open, hold 60 trading days ("while the news plays
  out"), sell at the close. Long only. Costs: 10 bps a side.
- **Worst case for what free data lacks** (new in this revision):
  - An eligible event at an **unpriced** company cannot be filtered on its
    reaction, so every one of them is counted as a trade, with a 60-day abnormal
    return equal to the **5th percentile** of the observed trades' 60-day
    abnormal returns, spread evenly over its 60 days.
  - A trade whose price series **ends during the hold** gets the worse of its
    return to the last bar and that 5th percentile. Free data cannot tell a
    takeover from a collapse.
  - **Stop rule:** if unpriced events exceed **5%** of all eligible events, the
    test is not run. It is reported as not testable on free data.
- **Test, in calendar time** (events overlap): each month, an equal-weight
  portfolio of every open position, worst-case ones included; in a month with
  none, the book holds SPY (excess 0). The series is the portfolio's monthly
  return minus the beta-weighted SPY return.
- **Pass:** PSR vs 0 >= 0.95 on that monthly series, N = 1, **with the worst case
  applied**. The result without the worst case is reported as information only.
- **Information only:** event counts; no reaction filter; holds of 20 and 120
  days; negative reactions, the short side; 2005-2015 and 2016-on; 2008-09 left
  out; large versus small members.
- **What follows:** a pass makes route B its forward test (below). Only after
  that passes too may an insider or filing message quote measured numbers ("N
  events, mean abnormal return X% over 60 days"), and it never says buy or sell.
  A fail is written up and ends this hypothesis. Earnings drift (2.02) and the
  rest of the list are separate registrations that count against the family.
- [ ] **P13.1 Filings.** *(fetcher done 2026-11-09: `app/filings.py`; full submissions history with items and acceptance time for 1,100+ CIKs so far. Acceptance times verified as true UTC: nothing is accepted 03-09 Z, and next-day filing dates start at EDGAR's 17:30 ET cutoff.)* SEC submissions JSON (items and acceptance time for every 8-K) for every mapped CIK, at most 10 requests a second with the declared User-Agent, into stocks.db; a scratch copy first. Tests.
- [ ] **P13.2 Evaluator.** `app/event_drift.py`, read-only on the snapshots, tests on hand-built events with known answers (09:30 and 16:00 timing, the exclusions, beta, overlapping positions, the worst case, the stop rule).
- [ ] **P13.3 The test.** Commit the code, run once, write the finding, stop and report.

### P13F. Route B: the same rule, forward only

The identical rule, applied only to filings accepted after B starts, so nothing
in it was known when the rule was fixed. Started now, whatever A shows; if A
passes, B is its forward test; if A fails, B is a clean second look.

- **Members:** the current S&P 500 list (Wikipedia, read daily), with every
  change stored on the day it is seen. Point in time by construction.
- **Filings:** a daily job reads SEC submissions for the current members' CIKs
  (~500 requests a day, well under SEC's limit) and stores new 8-Ks with items
  and acceptance time.
- **Prices:** Alpaca's free daily bars for members and SPY, and delistings as
  they happen, so nothing is lost.
- **Pass:** the same PSR >= 0.95 on the same calendar-time series. No worst case
  is needed, since no data is missing. At an expected ~100 qualifying events a
  year, a verdict needs several years.
- [ ] **P13F.1 Recorder.** *(started 2026-11-09: `app/filings_forward.py`, job `filings_forward` daily. **Route B's start is fixed at 2026-11-09**: 503 members, bars for all of them from 400 days before. Needs a collector rebuild to run daily.)* Daily job `filings_forward`: members, 8-Ks, bars into stocks.db. Read-only on SEC and Wikipedia. Needs a collector rebuild. Tests.
- [ ] **P13F.2 Reading.** The evaluator from P13.2 on forward data, run quarterly for the record; the verdict only at the registered size, never as a running peek that stops at the first good number.

Needed from the owner before P13.1 and P13F.1: the User-Agent contact SEC
requires (a name plus an email); Edgar Alert's existing one can be reused if the
owner says so.

---

## 8j. Phase 15 — Pre-registered stock factor battery, S&P 500, 2016-2026  (added 2026-11-18; approved by the owner as written, with strategy 7, 2026-11-18, done 2026-11-20: FAIL, FINDINGS F23)

Goal: the breadth every earlier test lacked. One cross-sectional rule ranks about
500 stocks a month, about 60,000 stock-months over the window, against a few
dozen trades per hypothesis in F9-F17. Definition of done: one finding (F23)
covering all seven, whatever they show. **Written before any stock price or
financial statement is fetched for it. Nothing in P15.1-P15.3 starts until the
owner approves this section as written.** Seven hypotheses, run once each: no
search, no parameter changes after the first run. A fix to rule semantics is
allowed only with a written reason, as in F12.

Why 2016: Alpaca's free bars start 2016-01-04 and, unlike Tiingo's free tier,
keep companies that later vanished (checked 2026-11-18: SIVB to 2023-03-09, FRC
to 2023-04-28, TWTR to 2022-10-27, CELG to 2019-11-20). F21 found pre-2016 free
data too incomplete to test.

Prior evidence, stated so fails are not a surprise: momentum (Jegadeesh and
Titman 1993), 52-week high (George and Hwang 2004), low volatility (Ang et al.
2006; Frazzini and Pedersen 2014), short-term reversal (Jegadeesh 1990), gross
profitability (Novy-Marx 2013), value (Fama and French 1992), unchanged annual
reports (Cohen, Malloy and Nguyen 2020, "Lazy Prices", Journal of Finance; data
1995-2014, strongest in small companies, so the S&P 500 is where it should be
weakest). All were published
long before this window, and most are reported weaker in US large caps since; value
did especially badly from 2017 to 2020. **Several FAILs are the likely outcome.**

### The rule, fixed here

- **Universe:** S&P 500 members on each formation date, point in time from P12's
  `pit_members`, identified by CIK. A member counts only on dates its price series
  covers.
- **Prices:** Alpaca's free daily bars (SIP feed), adjusted for splits and
  dividends, for ranking and returns; raw (unadjusted) closes only to compute
  market value for value. Window 2016-01-04 to **2026-10-30**. Frozen in one
  snapshot before the run. A ticker's series is matched to the member's CIK by
  P12's identity rule; a reused or renamed ticker that does not cover the
  member's dates leaves those dates unpriced.
- **Financial statements (5 and 6):** SEC's free XBRL company facts, using each
  value only from its **filing date**, never its period end, so nothing is known
  early. Latest annual figure (10-K, 12-month duration) filed on or before the
  formation date.
- **Formation:** the last trading day of each month, from 2017-01-31 (the first
  month-end with 12 months of history for every signal) to 2026-09-30.
- **The seven signals,** each using data up to the formation close only:
  1. **Momentum:** return from 12 months before to 1 month before. Highest ranked first.
  2. **52-week high:** close divided by the highest close of the last 252 trading days. Highest first.
  3. **Low volatility:** standard deviation of the last 252 daily returns. Lowest first.
  4. **Short-term reversal:** return over the last 21 trading days. Lowest first.
  5. **Profitability:** (revenue − cost of revenue) / total assets. Highest first. Members without both revenue and cost of revenue in their filings (most banks and insurers) are left out of this ranking.
  6. **Value:** the average of two percentile ranks, earnings / market value and book equity / market value, market value = raw close × latest reported shares outstanding. Highest first. Negative earnings or book rank lowest on that half.
  7. **Unchanged annual report:** the cosine similarity of word counts between the member's latest 10-K, filed within the 12 months before formation, and its previous 10-K. Text of the main document only: markup and inline-XBRL data removed, lower-cased, words of letters only. Most similar first. Members without both 10-Ks are left out of this ranking. Only word counts are kept, never the text.
- **Portfolio:** the top fifth of ranked members, equal weight. Bought at the
  next trading day's open, held to the next rebalance's open. 117 monthly returns,
  February 2017 to October 2026.
- **Benchmark:** every priced member on the same formation date, equal weight,
  rebalanced on the same days. So a strategy must pick better than holding all of
  them, not just ride the market.
- **Costs:** 10 bps a side on the weight traded, for strategy and benchmark alike.
- **Missing data, worst case:** a series that ends during a holding month (takeover
  or failure; free data cannot tell which) returns its last bar, then **−30%**
  (Shumway's delisting return for failures). It applies to strategy and benchmark
  alike, so it cannot help one over the other.
- **Stop rules, checked before any return is computed:**
  - if more than **2%** of member-months have no usable price at formation, the whole battery is not run and is reported as not testable;
  - if fewer than **80%** of member-months have the data a signal needs (statements for 5 and 6, two 10-Ks for 7), that strategy is reported not testable. It still counts as one of the seven trials.
- **Pass, per strategy:** PSR vs 0 of the monthly excess return (strategy minus
  benchmark) at or above **0.99286**, which is 0.95 with a Bonferroni correction
  for seven trials. That needs an annualised excess Sharpe of about 0.79 over the
  window: a high bar, set by testing seven at once.
- **Information only, not the verdict:** each strategy's top-minus-bottom
  quintile; deciles; 2017-2021 and 2022-2026 separately; 2020 left out; the
  result without the worst case; turnover and cost drag.
- **What follows:** a pass earns a forward test on data after 2026-10-30, not a
  promotion; any message about it may only quote measured numbers and never says
  buy or sell. A fail is written up and closes that strategy. This is a new family,
  "stock factors", with seven trials; any later variant adds to its count.

### Checklist

- [x] **P15.1 Data.** *(done 2026-11-20: 10-K text finished, 7,304 10-Ks from 696 of 705 companies; facts for 703 of 705 (2 are 404s); stop rules: price 0.33%, value 90.6%, unchanged 10-K 95.7%, profitability 58.6% NOT TESTABLE. Built in the scratch copy `data/scratch/p15/stocks.db` (the run read it via `STOCKS_DB`); the `f15_*` tables were copied into the live stocks.db on 2026-11-20, counts identical, same coverage. Earlier notes, 2026-11-18: `app/factor_data.py`. Bars: 759 member intervals, 720 symbols, 1.74 M bars; **price stop rule passes, 194 of 58,996 member-months unpriced (0.33%, limit 2%)**. A live company is priced by its current SEC ticker (Alpaca files its whole history there), a vanished one by its own; of 24 fallback tickers starting in the window, two had a previous owner (EVHC jumped 210% on 2016-12-02, CTRA 71% on 2021-10-04), so their earlier bars are dropped by a fixed rule (`JUMP`), decided before any return was computed. Renamed companies whose history Alpaca keeps under the old symbol (CBS to VIAC, CDAY to DAY) lack 12 months of price history for a year after the rename and drop out of the price rankings then. SEC facts and 10-K text: fetching.)* Alpaca bars (adjusted and raw) for every member ticker 2016-2026 and SPY; SEC XBRL company facts and 10-K word counts (10-Ks filed 2015 on) for every mapped CIK (owner's SEC contact, `/data/sec.env`, approved 2026-11-18); both into `stocks.db`, frozen in one snapshot. Report coverage against both stop rules before computing any return.
- [x] **P15.2 Evaluator.** *(done 2026-11-18, 17400f9, before the run; tests in `tests/test_stock_factors.py`)* `app/stock_factors.py`, read-only on the snapshot, tested on hand-built data with known answers (formation timing, filing-date lag, the worst case, costs, the benchmark, the stop rules).
- [x] **P15.3 The test.** *(done 2026-11-20, run once: FAIL, 0 of 6 testable, profitability not testable. FINDINGS F23.)* Commit the code, run once, write F23 for all seven, stop and report.

---

## 8k. Phase 16 — Pre-registered trend switching: does matching the market trend help?  (added 2026-11-20, approved by the owner as written 2026-11-20, done 2026-11-20: FAIL, FINDINGS F22)

Why: the owner wants strategies to change with the market trend shown on the
dashboard (P7.7, `market_trend.py`). Earlier evidence, stated so a fail is not
a surprise: F8 (V4.1 only on chop days: SR per trade doubled, trades fell 3-5x,
the evidence did not improve), F12 and F14 (TSP trend rules cut drawdowns, not
return), F17 (an ETF trend book trailed buy-and-hold). Those tested different
rules; this phase tests the dashboard's own rule, as the owner asked. **Approved as written 2026-11-20.** Both tests are
fixed here before any of them is run; a fix to rule semantics needs a written
reason, as in F12.

**The trend rule** is the dashboard's, unchanged: Bull = close above its 200-day
average and the average higher than 20 days earlier; Bear = below it and the
average lower; Flat = anything else. It is read from the last **completed** day
before a decision, never the day being traded.

**The forward tests are not touched.** #3214, #4027 and #5833 were registered
with no re-tuning; switching them would void their tests. Test 16.1 uses new
child candidates; the parents keep running as registered.

### 16.1 Trend-gated strategies (crypto)

- **Children**, one per forward-test parent: #3214 (V4.1, ETH), #4027 (core,
  BTC, long only), #5833 (squeeze, SOL). Each child is its parent's cfg plus one
  gate, on the dashboard's crypto trend (BTC-USD, calendar days):
  - a long entry only when the trend is **Bull**;
  - a short entry only when it is **Bear**;
  - **no new entry when Flat**. Exits, stops and targets are unchanged.
- **Window:** each parent's own pinned out-of-sample window (2025-03 to 2026-10).
  The gate was not part of selecting the parents, so it is not fitted to them.
- **Pass, per child:** the full adversary verdict PASS, thresholds unchanged,
  with the trial count of its family raised by one for the child. Reported
  beside the parent: trades, net, PF, SR per trade, PSR, and the share of the
  window in each trend state.
- A pass registers that child as a new forward test. It does not change the
  parent.

### 16.2 Trend switching per market

- **Markets:** the four strip markets with more than ten years of history in
  snapshot `etf-2026-10-30`: SPY, IEF, GLD, UUP. Bitcoin's history here starts
  2021-05, too short: reported as information only.
- **Rule:** hold the market while its trend is **Bull**; otherwise hold cash.
  Decided on each day's close, traded at the next open, with the instrument's
  costs from `instruments`. Cash earns the 3-month Treasury yield (`macro_series`
  y3m), so being out is not penalised by a zero rate (F17's caveat).
- **Benchmark:** buy-and-hold of the same market, same costs.
- **Window:** from the first day with 220 bars to the snapshot's end.
- **Pass, per market:** PSR vs 0 >= **0.9875** on monthly returns of the switched
  book minus buy-and-hold, which is 0.95 corrected for four markets
  (Bonferroni). Also reported: CAGR, max drawdown, volatility, time in the
  market, number of switches, 2x costs, fills one day later, and each half of
  the window.
- A pass earns a forward test on data after the snapshot.

### What follows

- **Strategies switch only after a pass and a forward test.** Until then the
  strip stays context only, and no live or paper strategy reads it.
- **A fail is written up and ends this rule.** Another rule (a 50-day average, a
  momentum score, a different gate) is a new hypothesis needing its own
  registration, and counts this phase as trial 1 of its family.

- [x] **P16.1 Gated children.** *(code done 2026-11-20, before any run: `engine.gated` / `engine.trend_before` and cfg["trend_gate"] in engine.backtest (off unless set; the paper path, which feeds TradingView's signals, is never gated), `app/trend_gate.py`, tests/test_trend_gate.py.)* Register the three children on a scratch copy; adversary on each; tests for the gate (a long blocked in Flat and Bear, a short blocked in Flat and Bull, the trend read from the completed day).
- [x] **P16.2 Switching evaluator.** *(code done 2026-11-20, before any run: `app/trend_switch.py`, tests/test_trend_switch.py.)* `app/trend_switch.py`, read-only on the snapshot, tests with known answers (a hand-built path through Bull, Flat and Bear; cash yield; costs; next-open fills).
- [x] **P16.3 The tests.** *(done 2026-11-20: 16.2 FAIL in all four markets; 16.1 all three children REJECTED (#7301-#7303 on a scratch copy, discarded). FINDINGS F22.)* Commit the code, run each once, write the finding, stop and report.

---

## 8l. Phase 13A — Material-agreement drift, 2016 on: registration (B3)  (written 2026-12-15; approved by the owner as written 2026-12-15)

Why: the owner's hypothesis from 8i (momentum that follows a new contract,
partnership or expansion continues while the news plays out). Route A on
2005-2026 could not be run: the registered stop rule fired on missing prices
(F21). F21 also showed 2016 on clears the bar, and said a 2016-on test may only
be run as a new registration, approved before it is run. **No return from
these events has been computed by anyone in this repo**: F21 and the check
below used filings, member lists and Tiingo's ticker list only.

**The rule is P13's (8i), approved 2026-11-09, unchanged except:**

1. **Window: events accepted 2016-01-01 to 2026-08-31** (New York date of
   acceptance), instead of 2005 to the snapshot end. Chosen from coverage alone
   (F21's table by period), which is why this is a new registration. The end
   leaves every 60-day hold complete before the snapshot and before route B's
   events (filings from 2026-11-09) begin, so the two never share an event.
   Bars before 2016 are used only for beta (250 trading days before d0).
2. **Clarification (written reason, as in F12): an event's hold must be
   complete in the snapshot.** 8i ran events to the snapshot end without saying
   what happens to a hold the data has not reached. Fixed by the window end
   above, not by dropping events: every event in the window is in the test.
3. **Clarification: "priced" is checked twice.** At registration, against
   Tiingo's ticker list (below). At the run, against the snapshot's actual bars:
   a company is priced for an event only if its bars cover d0 - 250 trading
   days (at least 120) through the hold's last day. Events that fail this are
   unpriced and get the worst case. The 5% stop rule applies to the run's count.
4. **Information-only splits** become 2016-2020 vs 2021 on, and the 2020-02 to
   2020-04 crash left out (8i's 2005-2015 vs 2016 on and 2008-09 lie outside
   the window).

Everything else is 8i's, word for word in effect: S&P 500 members on the event
day by CIK; 8-K item 1.01, excluding filings that also report 2.02 or 2.03 and
any 1.01 within 20 trading days of the same company's previous one; d0 from
EDGAR's acceptance time (before 09:30 ET: that day, else the next trading day);
abnormal return on d0 against SPY with 250-day beta; the strong-reaction filter
at or above 2 sigma; buy d0+1's open, hold 60 trading days, sell at the close,
long only, 10 bps a side; the worst case for unpriced events and for series
that end during a hold (5th percentile of observed 60-day abnormal returns);
calendar-time monthly portfolio (SPY, excess 0, in empty months); the series is
the portfolio's monthly return minus beta-weighted SPY.

**Pass: PSR vs 0 >= 0.95 on the monthly series, with the worst case applied.**
N = 1: this is trial 1 of the item-1.01 family, since route A produced no test
(F21). The result without the worst case is information only.

**Coverage at registration (2026-12-15, Tiingo's list of that day; also
2026-11-03's list, same result):**

| | count | share | limit |
|---|---|---|---|
| eligible events, 2016-01-01 to 2026-08-31 | 2,570 | | |
| at companies Tiingo's free data cannot price | 65 | **2.5%** | 5% |
| estimated lost at members with no CIK (60.8 member-years) | ~29 | **1.1%** | 2% |

Both limits pass. For comparison, the same check run to 2026-11-08 gives 3.7%
unpriced under the newer list: events whose hold the data has not reached yet,
which is what clarification 2 addresses.

**Data still needed:** Tiingo bars for 482 of the 752 tickers these events
need (270 are in stocks.db). After approval, the `stock_bars` job fetches these
first (at most 15 a day, 400 a month: about five weeks), then the bars are
frozen as snapshot `sp500-<date>`.

**What follows:** as 8i. A pass makes route B (P13F, forward from 2026-11-09)
its forward test; only after B passes too may any message quote measured
numbers, and it never says buy or sell. A fail is written up and ends this
hypothesis; route B keeps recording as a clean second look. Other filing types
are separate registrations that count against the family.

- [x] **P13A.0 Approval.** *(approved by the owner as written, 8l and B3, 2026-12-15.)*
- [ ] **P13A.1 Bars.** *(queue reordered 2026-12-15: `stock_bars.wanted` puts exactly the tickers 8l's events need first (`p13a_tickers`, the registered selection); 472 to fetch, 10 already found missing at Tiingo. Takes effect after a collector rebuild. At 15 a day within the 400-a-month budget (175 left in December): about 2027-01-20.)* `stock_bars` fetches the missing tickers first; snapshot `sp500-<date>`; read-only from then on.
- [ ] **P13A.2 Evaluator.** `app/event_drift.py` (P13.2's evaluator): tests on hand-built events with known answers (09:30 and 16:00 timing, the exclusions, beta, overlapping positions, the worst case, the run-time price check, the stop rule).
- [ ] **P13A.3 The test.** Commit the code, run once on the snapshot, write the finding, stop and report.

## 8m. Phase 17 — Playbox (crypto, judged only forward) and list journeys (stocks and ETFs)  (written 2026-12-24; approved by the owner as written 2026-12-24, parts A and B)

**Owner's request (2026-12-24):** a sandbox that takes the strategies we have,
tries them on other intervals and in combination, always tries to beat its
earlier self, and purges versions that keep underperforming forward.

**Why it needs this shape.** Searching history until something beats the last
best always succeeds in-sample, and the best of many tries is mostly luck
(F9, F11, F16: every search here came up empty once trials were counted).
So the playbox may search history freely, but **nothing it finds is evidence,
and "better than its earlier self" is judged only on candles that arrived
after a version was frozen.**

**Scope.**
- Data: hourly crypto candles in forge.db for BTC, ETH, SOL and XRP, run at
  1h, 4h and 1d (the engine aggregates hourly bars). No ETFs or stocks.
- Strategies: every registered family (core, smrt_v41, squeeze), random cfgs
  from each family's own sampler, plus combinations: books of 2-3 live
  playbox versions, equal capital, any pair or interval.
- Costs: the engine's fees and slippage as configured. Nothing else changes in
  the engine.

**Weekly round** (job `playbox`, Sundays 20:00 UTC).
1. 300 trials: 240 single strategies, 60 combinations.
2. Each trial is scored on history only up to the freeze time, by one fixed
   criterion: Sharpe of daily equity returns over the trailing 3 years,
   at least 30 trades.
3. The round's best trial is frozen as version vN: cfg or members, code hash,
   freeze time, the round's trial count and the cumulative count. One new
   version a week. Every trial is written to `playbox_trials`, best or not.

**Forward scoreboard** (daily, inside the job's daily pass).
- Each live version is run by the engine on candles after its freeze time
  only. There is no posting to davesbridge and nothing is written to the
  paper tables.
- Reported per version: forward net %, Sharpe of daily returns, trades, max
  drawdown, and its benchmark over the same window (buy-and-hold of its pair;
  equal-weight hold for a combination). Leaderboard order: forward return
  minus benchmark.
- **"Beats its earlier self"** is reported as two numbers.
  - The share of versions that beat their predecessor on the window both have
    been forward.
  - A sign test on that share: it says whether the search is improving or
    just churning.

**Self-purge** (weekly, before the round; fixed now, never tuned). A version is
retired when either:
- it has at least 8 weeks and 10 trades forward, and at each of the last 4
  weekly checks its forward return was below its benchmark and below zero; or
- its forward drawdown passes 25 %.

At most 26 versions are live. When a new one needs a slot, the live version
with the lowest forward excess among those with 8 weeks or more is retired.
A retired version stops being scored and leaves the leaderboard. Its rows,
reason and date stay in the ledger: failures are never deleted, and the
trial count includes them.

**Walls** (each one enforced by a test).
- Own tables only: `playbox_trials`, `playbox_versions`, `playbox_forward`,
  `playbox_checks`. Writes go through a connection fenced to those tables.
- Never writes `candidates`, `strategies`, lineage, paper tables or
  `signals_log`. Never posts to davesbridge. Only web.py imports it.
- Its trials are not candidates and do not change A2's N for candidates;
  they are counted in its own ledger, shown on its panel.
- Dashboard panel "Playbox — exploration, not evidence". No text names an
  instrument to buy or sell.

**No automatic graduation.** If the owner wants to trade a version that has
done well forward (at least 26 weeks), it must be registered fresh as an N = 1
forward test with its own clock. Its playbox record and the playbox's trial
count are cited in that registration. They are not the evidence.

**Unchanged.** The forward tests #3214, #4027 and #5833, the P10.5 test, every
budget in `optimizer.DECLARED_BUDGETS`, and the adversary.

**Compute.** About 300 backtests a week at under a second each, plus a daily
forward pass of seconds per version.

### 8m part B — List journeys: stocks and ETFs that made a list  (owner's request 2026-12-24; same draft)

**Request:** for every name that made one of our lists, show when it made
the list, how it rode while on it (Bull / Flat / Bear), and whether there
were tell-tale signs it was about to make it. Exploratory and display only:
nothing here selects, trades or alerts.

**Lists covered.** The trade windows (POSITION, SWING), the stock screens
(momentum, value_quality, insider_cluster) and the ETF momentum screen.

**History, in two kinds, always labelled apart.**
- *Recorded*: what the jobs stored at the time. Trade windows since the close
  of 2026-11-27, stock screens from the watchlist's added/lapsed dates, and
  the ETF screen from now on (it keeps only its latest ranking today, so the
  job will start keeping each week's).
- *Reconstructed*: each list re-scored as of every past close from 2017 on,
  with bars and SEC filings dated on or before that close, which is how the
  trade windows already score a missed day. It is labelled "reconstructed:
  today's S&P 100 and today's ETF list, so names that later shrank or
  vanished are missing and winners are over-represented".

**Per stint** (one stay on one list: entry close to exit close).
- **When:** entry and exit dates, sessions on the list, and the rule or rank
  that took it off.
- **How it rode:**
  - return against SPY over the stay, and the largest drop from a peak;
  - the name's own 200-day state each day (the same fixed Bull / Flat / Bear
    rule as the market trend strip), shown as a coloured strip;
  - the share of days in each state, and the state at entry and at exit.
- **Run-up:** the 60 sessions before entry.
  - the order in which its rules turned green, and which one was last;
  - the days spent as a near-miss;
  - its trend state, and how each rule's margin moved, using the windows'
    existing arrows.

**Tell-tale signs, counted honestly.** A "sign" is reported only against a
base rate. Each run-up feature (for example "last rule to turn green was P5",
"Bull for 20 sessions", "near-miss 5+ days") is shown as "seen before X % of
entries" next to "seen in Y % of near-miss stretches that never entered".
Without that comparison every common pattern looks predictive. A sign that
looks strong is a hypothesis for its own registration, never an alert or a
list rule.

**Walls.**
- Own tables: `lj_stints`, `lj_runup` and `lj_features`, plus the ETF
  screen's kept weekly rankings.
- The lists' rules, the windows, the screens and the baskets are unchanged.
- Dashboard panel "List journeys — descriptive, not advice". No text names
  an instrument to buy or sell.

- [x] **P17.0 Approval.** *(approved by the owner as written, 8m parts A and B, 2026-12-24.)*
- [x] **P17.1** `playbox.py` (round, freeze, forward scoring, purge) with tests for every wall and rule. *(2026-12-24.)*
  - Build notes:
    - A fifth table, `playbox_rounds`, holds one row per round: seed, counts and the frozen version. It makes a round restartable and skipped once done.
    - Combinations are drawn from live **single** versions only.
    - Forward return = (realised + unrealised P&L) / initial capital, on trades whose signal is at or after the freeze.
    - Purge drawdown is measured on that forward equity path, at daily resolution.
    - Rehearsed on a scratch copy: 300 trials in about 50 s; on today's data about a third met the 30-trade floor.
- [x] **P17.2** jobs `playbox` (Sundays 20:00 UTC, `--round`) and `playbox_forward` (daily) in JOB_SPECS, the Playbox panel (`/api/playbox`), explain and glossary entries. *(2026-12-24; needs a collector rebuild.)*
- [x] **P17.3** list journeys: recorded stints, reconstructed history from 2017 (restartable, batched, scratch copy first), run-ups and base rates, panel. *(2026-12-24; `list_journeys.py`, daily job `list_journeys`, `/api/journeys`.)*
  - Build notes, where the build is narrower or more specific than the text above:
    - **value_quality is recorded only.** Its ratios (`fundamentals.derive`) read the latest facts and have no as-of path.
    - **insider_cluster is reconstructed from 2023-05-29 only**, by transaction date. `insider_txns` starts on 2023-04-28.
    - **"Listed" and "one step away" per list:**
      - trade windows: ranked top 10; one step away = eligible and 4 or 5 of 5, not listed (swing too);
      - momentum: the screen's picks; one step away = the top 2k not picked;
      - ETF: rank 1-15, the pushed top; one step away = rank 16-30.
    - **Two more tables,** `lj_scores` (each reconstructed day's scores) and `lj_days` (done days, for restarts).
    - **The screens took an optional as-of cut:** `screen.closes`/`compute(as_of_ts=)` and `screens.momentum_ranked`. With no cut, the output is unchanged (tested).
    - **Base-rate features are fixed in the module's docstring.**
    - **The reconstruction reproduces the recorded trade-window lists** for the recorded closes checked on the scratch copy.

### 8m part C — Wider playbox  (owner's request 2026-12-31; approved by the owner as written 2026-12-31)

**Why.** F9-F40 searched history and found nothing that beats drift once trials are counted; every period here has now been looked at. The one clean test is data that does not exist yet. Part A already searches, freezes and judges forward, but on crypto only, with three families, and with no declared rule for when a version has earned a registration. Part C widens the search and fixes that rule now, before any version is scored against it.

**Unchanged from part A:**
- the walls (own `playbox_*` tables, fenced writes, no candidates, lineage, paper, signals or davesbridge);
- the fixed scoring criterion and the purge rule;
- the forward tests #3214, #4027, #5833 and P10.5, every budget in `optimizer.DECLARED_BUDGETS`, and the adversary.

Playbox trials still do not enter A2's N; they are counted in the playbox ledger.

- [x] *(2026-12-31: crypto and etf built (C1); nasdaq5m built (C2) with the `eq_bars_5m` top-up job and the engine's 5-minute source; its 300 trials a week and 3-year history were fixed by the timing rehearsal, DECISION_LOG.)* **P17.4 Markets, as separate groups.** Each group has its own weekly round, freeze, ledger, live cap of 26 and section on the panel. Versions in different groups never retire each other.
  - **crypto:** as part A: BTC, ETH, SOL, XRP at 1h, 4h and 1d; 300 trials a week (240 single, 60 combinations).
  - **etf:** the ten research ETFs (`equities.UNIVERSE`) at 1d.
    - Bars come from forge.db `candles`, refreshed by the Sunday jobs. That is not the frozen snapshot, because forward judging needs new bars.
    - The engine's ETF sessions and costs come from `instruments`.
    - 300 trials a week (240 single, 60 combinations of live etf versions).
    - History window: the trailing 10 years, because 3 years of daily bars give too few trades. Still at least 30 trades and the same Sharpe criterion.
  - **nasdaq5m** (second, part C2): QQQ, AAPL, GOOGL, MSFT, NVDA, AMZN on 5-minute SIP bars, regular hours. It needs two builds first:
    - a daily Alpaca top-up job for stocks.db `eq_bars_5m`, which nothing refreshes now;
    - an engine source for those bars, with regular-hours sessions and the instruments' costs.

    Its trial count and history window are fixed by a timing rehearsal before its first round, written in DECISION_LOG and never changed.
- [x] *(2026-12-31: `strategies/donchian.py`, `strategies/revert.py`; the engine gains optional family exit signals and `max_hold_bars`, off for every other family (regression unchanged); `optimizer.check_budget` refuses both.)* **P17.5 Two new families**, ranges fixed now, drawn uniformly (whole numbers for N, M, H). They are registered for the engine, but no optimizer budget is declared for them, so the optimizer cannot search them.
  - **donchian (breakout):**
    - entry: a close beyond the prior N-bar high (long) or low (short), N 10-100;
    - exit: a close beyond the opposite M-bar extreme, M 5-50 with M < N;
    - ATR(14) stop at k = 1.5-4;
    - direction: long only, or both.
  - **revert (mean reversion):**
    - z = (close - SMA N) / stdev N, with N 5-50;
    - entry against the move when |z| >= e, with e 1.5-3;
    - exit when z crosses 0 or after H bars, H 3-30;
    - ATR(14) stop at k = 2-5;
    - direction: long only, or both.
  - No calendar family: F24's one calendar effect was already tested (F25), and a calendar family would re-mine it.
- [x] *(2026-12-31: `playbox_screen`, checked in the daily forward pass and the weekly round, before any purge.)* **P17.6 Promotion screen** (fixed now, never tuned):
  - **One look per version,** at exactly 26 weeks (182 days) after its freeze. No earlier look counts, and there is no later second look.
  - **Eligible** if at that look it has:
    - at least 20 forward trades;
    - a forward return above its benchmark;
    - a PSR of daily excess returns (version minus benchmark) against 0 of at least 0.95.
  - **If eligible:** an ntfy push "playbox eligible: vN <group> — human decision needed" and a flag on the panel.
  - **If not eligible:** the version stays live under the purge rule, but it can never become eligible.
  - **What eligible means:**
    - It is a screen, not evidence.
    - Each group freezes about 52 versions a year. With no real edge, about 5 % of those reaching the look pass by chance, so expect 2-3 false eligibles a year per group.
  - **The only path to trading.** The owner may register an eligible version as an N = 1 forward test:
    - cfg unchanged (F13);
    - a fresh clock from the registration, 52 weeks and at least 30 trades;
    - pass: PSR >= 0.95 of daily excess over buy-and-hold of the same instruments;
    - its playbox record is cited, not counted.

    A version that is not eligible cannot be registered from the playbox. Picking from the leaderboard is the selection this rule exists to stop.
- [x] *(2026-12-31: one table per group with a 26-week look column. Needs a web restart.)* **P17.7 Panel.** One section per group, plus an eligibility column: "look on <date>", then "eligible" or "not eligible".

**Order.** C1 is P17.4's crypto and etf groups, P17.5, P17.6 and P17.7. C2 is nasdaq5m, with its top-up job and engine source. Each needs a collector rebuild.

**Compute.** Crypto is unchanged. The etf round is 300 daily backtests, seconds each. nasdaq5m is set at its rehearsal.

## 8n. Phase 18 — VWAP bounce on 15m crypto: event study first  (owner's spec 2026-12-30, given as "Phase 10"; renumbered because Phase 10 and P10.1-P10.5 exist)

**Scope.**
- An event study first, on BTC-USD and ETH-USD 15m.
- No strategy family until the P18.3 gate passes.
- The forward tests (#3214, #4027, #5833, P10.5) and the playbox are unchanged.

**Definitions, hypotheses and tests:** RESEARCH_BACKLOG B12, declared before any data was fetched.

- [x] **P18.1 Data.** *(2026-12-30. Backfilled into the live forge.db: BTC-USD 70,038 and ETH-USD 70,036 bars, 2024-12-30 16:15 to 2026-12-30 16:15 UTC. 43 and 45 bars are missing inside the span; the largest gap is 23 bars on both pairs, an outage. The job runs after a collector rebuild.)*
  - Coinbase Exchange 15m candles for BTC-USD and ETH-USD, 2 years backfilled, into their own table `candles_15m` (`candles_15m.py`).
  - Batch commits, restartable (§10.9); rehearsed on a scratch database first.
  - The collector tops it up hourly (job `candles_15m`; main.py changes, rebuild needed).
- [x] *(2026-12-30: 0 of 42 pass; H1 fails on both pairs, so the P18.3 gate is not met. FINDINGS F28. Stopped for the owner's review.)* **P18.2 VWAP event ledger** (`vwap_events.py`, table `vwap_events`): the B12 ledger and its 42 tests, then FINDINGS F28 with the full table, whatever it shows. Stop here for the owner's review.
- [x] *(2026-12-30: 0 of 42 pass, H1 fails on both pairs; FINDINGS F29.)* **P18.2b Up-so-far days** (owner's request after F28, declared in RESEARCH_BACKLOG B13 before computing): B12 restricted to long events with the close above the session's opening price. Bonferroni over 84. FINDINGS F29.
- [x] *(2026-12-30: 0 of 216 pass; QQQ's H1 fails in both sets; the VWAP family closes at 300 tests. FINDINGS F30.)* **P18.4 Nasdaq** (owner's request after F29, declared in RESEARCH_BACKLOG B14 before fetching):
  - 5m SIP bars for QQQ, AAPL, GOOGL, MSFT, NVDA and AMZN, 2016-2026, into stocks.db `eq_bars_5m` (§10.9).
  - Both event sets, 216 tests, Bonferroni over 300. FINDINGS F30.
- [x] *(2026-12-31: 0 of 18 pass; H8 fails on both pairs; the family closes at 318 tests. FINDINGS F31.)* **P18.5 POC anchor** (owner's amendment to P18.2, declared in RESEARCH_BACKLOG B16 before computing):
  - A fixed-range volume profile over the latest mechanical consolidation; the first return to its POC after a held breakout.
  - H8-H10, 18 tests, Bonferroni over 318. FINDINGS F31.
  - If H8 passes on both pairs, P18.3 uses the POC anchor only.
- [x] *(2026-12-31: 0 of 54 pass; QQQ's H8 fails; the family closes at 372 tests. FINDINGS F32.)* **P18.6 POC on Nasdaq** (owner's request after F31, declared in RESEARCH_BACKLOG B17 before computing): the B16 rules on B14's 5m SIP bars, with ranges and setups inside one session. 54 tests, Bonferroni over 372. FINDINGS F32.
- [x] *(2026-12-31: 0 of 18 pass; the family closes at 390 tests. FINDINGS F36.)* **P18.7 Historical POC stack** (owner's amendment after F32, declared in RESEARCH_BACKLOG B19 before computing):
  - The POCs of the last 12 completed consolidations form a level set on 15m BTC and ETH. An event is the first touch after price was at least 1 ATR away.
  - H11a, H11b and H12: 18 tests, Bonferroni over 390. FINDINGS F36.
- [x] *(2026-12-31: 0 of 90 pass; the family closes at 480 tests. FINDINGS F37.)* **P18.8 POC stack on daily ETFs** (owner's request after F36, declared in RESEARCH_BACKLOG B20 before computing): B19's rules on the ten research ETFs, counted in trading days. 90 tests, Bonferroni over 480. FINDINGS F37.
- [x] *(2026-12-31: 0 of 54 pass; the family closes at 534 tests. FINDINGS F38.)* **P18.9 POC stack on Nasdaq 5m** (owner's request after F37, declared in RESEARCH_BACKLOG B21 before computing): B19's rules on B14's six symbols. Ranges stay within a session; the level set carries across sessions. 54 tests, Bonferroni over 534. FINDINGS F38.
- [x] *(2026-12-31: 0 of 18 pass; the family closes at 552 tests. FINDINGS F39.)* **P18.10 POC stack on SOL and XRP 1h** (owner's request after F38, declared in RESEARCH_BACKLOG B22 before computing): B19's rules on 1h bars, after the flat-bar windows. 18 tests, Bonferroni over 552. FINDINGS F39.
- [x] *(2026-12-31: 0 of 18 pass; the family closes at 570 tests. FINDINGS F40.)* **P18.11 POC stack on BTC and ETH 1h** (owner's request after F39, declared in RESEARCH_BACKLOG B23 before computing): B22's rules on BTC and ETH. 18 tests, Bonferroni over 570. FINDINGS F40.
- [x] *(2026-12-31: gate not met. H1 failed in F28-F30 and the POC anchor's H8 failed in F31-F32, so `vwap_bounce.py` is not built and no budget is spent.)* **P18.3 Gate.** Only if H1 passes Bonferroni on both pairs at one or more horizons:
  - Build `app/strategies/vwap_bounce.py`, at most 6 parameters: trend_bars, band_touch_atr, confirm (rejection-candle close or reclaim), stop (ATR buffer beyond VWAP), rr_ratio, use_shorts. Add a US-session filter only if H6 held.
  - Declared budget: 100 trials per pair at 15m, seed 10101.
  - Run the adversary on every survivor with at least 30 OOS trades.
  - FINDINGS entry: per-trade SR, ceiling, verdicts.

  If H1 fails the gate, that is the finding and the phase stops.

## 8o. Phase 19 — Liquidity-sweep reversal  (owner's spec 2026-12-31, given as "Phase 11"; renumbered because Phase 11 exists)

Queued after Phase 18. P19.0 runs now. P19.1 and later run only after P18.3 is written (it is: gate not met), and only on the owner's go.

- [x] *(2026-12-31: 11 of 207 stop-outs were sweeps; the variant makes IS worse for both; trials #7301 and #7302. FINDINGS F33.)* **P19.0 Sweep diagnostic on existing trades** (RESEARCH_BACKLOG B18, declared before computing):
  - **Scope:** every closed stop-out of #3214 and #4027, in the IS and OOS windows (engine, pinned windows) and the paper forward trades.
  - **Measures:**
    - whether price returned to the entry price within 1x, 2x and 4x the trade's holding time after the stop bar;
    - whether the stop bar was a wick-through sweep (beyond the prior 20-bar extreme by < 0.3 ATR, closing back inside) or a full-body close beyond.
  - **Report:** the share of stop-outs that were sweeps.
  - **One declared variant:** a stop at the prior 20-bar swing extreme minus 0.5 ATR instead of the fixed ATR stop, applied to all trades. One trial per strategy, recorded as a candidates row in its family's count (A2's N).
  - **Output:** a FINDINGS entry, shown on the dashboard's forward-trade autopsy panel.
  - **Unchanged:** the forward tests' parameters and clocks.
- [x] *(2026-12-31: 0 of 590 pass; H1 fails on every series. FINDINGS F34.)* **P19.1 Event ledger** (hypotheses H1-H7 declared in B18; the full test list was declared 2026-12-31: 590 tests, p < 0.05/590):
  - **Data:** crypto 1h; 15m BTC and ETH (`candles_15m` exists); daily ETFs.
  - **Event:** a sweep event is a bar whose low is below the prior N-bar low by at least 0.1 ATR and that closes above that low (mirrored for highs), with N in {20, 50}. Equal-lows sub-type: two prior lows within 0.2 ATR.
  - **Recorded per event:** depth, speed, HTF trend, level age.
  - **Outcomes:** MFE/MAE and returns at +4, +8 and +16 bars, and a structure shift within 4 bars.
  - **Output:** a FINDINGS entry with the full table.
- [x] *(2026-12-31: gate not met (F34). Neither `sweep.py` nor the CRT family is built.)* **P19.2 Gate:** build `app/strategies/sweep.py` only if H1 survives on at least 2 instruments at one or more horizons.
  - **Parameters**, at most 6: lookback_n, min_depth_atr, require_structure_shift, htf_align, stop = sweep extreme - buffer_atr, target = opposing level or rr_ratio.
  - **Budget:** 100 trials per instrument, seed 11101.
  - **Adversary:** on survivors with at least 30 OOS trades.
  - **If H6 alone survives:** build the CRT weekly rule instead, as a 3-parameter family on daily bars.
  - **Output:** a FINDINGS entry whatever the result.

## 8p. Phase 20 — Research runner and scout  (owner's spec 2026-12-31, given as "Phase 12"; renumbered because P12 exists)

**Governance first.** Nothing in this phase may:
- create a strategy family;
- run an optimizer search;
- change a parameter of any strategy;
- touch the forward tests.

Those stay human-queued actions under declared budgets.

**Where things run.** The collector's image holds `app/` only, so it cannot see `docs/` or write to the repo, and it has no Claude Code. So:
- the runner reads the queue from forge.db;
- `research_queue.py --sync`, run in claude-dev, carries the queue and the results between `docs/backlog.yaml`, FINDINGS and the DB;
- the scout runs in claude-dev, started by a weekly Unraid User Script.

- [x] *(2026-12-31: `docs/backlog.yaml` and `app/research_queue.py`; 23 items migrated, the Markdown regenerated with the same rows and sections.)* **P20.1 Queue format.** `docs/backlog.yaml` is the source of truth, and `RESEARCH_BACKLOG.md` is generated from it.
  - **Fields:** id, title, source, edge_class, kind, data_required, status, declared_hypotheses (frozen at queue time), horizons, instruments, tests, family, bonferroni_family_size (computed), gate, evaluator, result_findings_ref, and the declaration prose.
  - **edge_class:** trend, pullback-continuation, sweep-reversal, cross-sectional, calendar, event or other.
  - **status:** proposed, queued, running, done, gate_passed, declined, plus two of mine:
    - parked: an idea that is not queued; it holds the old "deferred" and "not registered" rows;
    - failed: an evaluator crashed, and the item is never retried.
  - **Freezing:** once an item has run, its declaration fields are hashed into the record. `--sync` refuses any later edit to them; a changed hypothesis is a new item.
- [x] *(2026-12-31: `research_runner.py`, `research_evaluators.py` (empty registry: no queued item has an evaluator yet), collector job `research` daily@02:00. The fence is tested against strategies, candidates and the optimizer, paper, signal and playbox tables. Needs a collector rebuild.)* **P20.2 Nightly runner** (`research_runner.py`, collector job `research` at daily 02:00 UTC). Each night it:
  - takes the oldest queued event study whose evaluator is registered in `research_evaluators.py` and whose data_required exists;
  - freezes its hash and runs the evaluator on a read-only connection;
  - writes the run, a FINDINGS draft (numbered at `--sync`) and a `research_trials` row through a fenced connection that can write only `research_*` tables.

  Limits:
  - one item a night;
  - no retry of the same hash;
  - an item that passes its gate becomes gate_passed, with an ntfy push "gate passed: <title> — human decision needed", and nothing is built.

  An evaluator is reviewed code, committed and rebuilt into the image before its item is queued. The runner never writes analysis code.
- [x] *(2026-12-31: `scout.py`, `docs/scout_sources.yaml` (practitioner whitelist empty until the owner supplies it), scheduling in V2_INSTALL. Not run live yet.)* **P20.3 Weekly scout** (`scout.py`, claude-dev, Monday 03:00 UTC from an Unraid User Script). It is a `claude -p` run with a fixed prompt and restricted tools:
  - **Tools:** WebSearch, plus WebFetch limited to the declared domains. No Bash, no file tools, no MCP servers.
  - **Sources** (`docs/scout_sources.yaml`): SSRN finance new papers, arXiv q-fin.TR, and the owner's practitioner whitelist. No social media, no YouTube, no signal sellers.
  - **Output:** the model returns JSON. `scout.py` checks it and writes at most 5 proposals a week to backlog.yaml with status proposed, filling the intake template:
    - what the source states and what it leaves unstated;
    - edge_class and duplicate_of;
    - data_required and whether we have it;
    - a one-line grade.
  - **Spend:** `--max-budget-usd`, default $2, with the spend logged in `research_scout`. It never sets a status beyond proposed.
- [x] *(2026-12-31: `/api/research` and the Research queue panel. Titles from outside sources are masked for buy/sell-a-ticker wording. Needs a web restart.)* **P20.4 Research panel:**
  - the queue with statuses;
  - hypotheses tested to date by edge class, each with its E[max SR] multiple;
  - the last 10 FINDINGS one-liners;
  - gate_passed items highlighted as awaiting a human decision;
  - the footer "The runner tests declared hypotheses; it never searches parameters or edits strategies."
- [x] *(2026-12-31: four rows added to §9's declined directions; the hypothesis-generation row notes the scout's exception.)* **P20.5 Declined directions** added to §9.

## 8q. Phase 21 — QQQ opening-range breakout: registration (B25)  (written 2026-12-31; approved by the owner as written 2026-12-31, done 2026-12-31: FAIL, FINDINGS F41)

Why: B25, kept as parked by the owner from the 2026-12-31 scout run (QuantConnect
forum, Ludwig J Marx: an opening-range breakout on Nasdaq-100 futures,
pre-registered, which **failed its own out-of-sample test**: 2015-2019 on NQ,
Sharpe -0.33). This is one test of one rule on QQQ shares. It asks whether the
author's development-period result (2020-2026, Sharpe 0.63) shows up on the
cash ETF over our whole 5-minute window, including the years where theirs
failed. **No return from this rule has been computed by anyone in this repo.**
The coverage check below counted bars only.

**What this is not:** a family search. The source counted 51 variants; this
tests one, written below before any run, and none of its numbers is tuned.
Nothing here feeds strategies, candidates, the optimizer, lineage, paper, the
bridge or the playbox. The playbox's nasdaq5m group is separate and quarantined.

### The rule, fixed here

**Data.** QQQ, stocks.db `eq_bars_5m` (Alpaca SIP, split-adjusted, regular
hours), sessions 2016-01-04 to 2026-12-29, B14's fixed window. Bars appended
later by the daily top-up are not used. The run records a hash of the rows it
read. Times are New York; "the hh:mm bar" is the bar that opens at hh:mm.

**Per session:**

1. **Direction:** the 09:30 bar's close above its open means long only that
   day; below means short only; equal means no trade.
2. **Volume filter:** trade only if the 09:30 bar's volume is at least the mean
   09:30-bar volume of the previous 14 sessions. *Deviation from the source,
   which used the 09:31-09:34 one-minute bars: we hold 5-minute bars, so the
   whole first five minutes is used.* The first 14 sessions of the window do not
   trade.
3. **Levels:** H and L are the 09:30 bar's high and low. Long: a buy stop at H.
   Short: a sell stop at L. The order is live from the 09:35 bar through the
   11:25 bar (valid to 11:30) and is cancelled if unfilled. At most one trade a
   day, with no re-entry.
4. **Entry fill:** on the first live bar whose high reaches H (long) or whose
   low reaches L (short), at H or L. If the bar opens beyond the level, the fill
   is at the open.
5. **Stop:** at the opposite side of the range (L for a long, H for a short).
   It fills at the level, or at the open if a bar opens beyond it. **Same-bar
   rule (worst case):** if the entry bar also reaches the stop, the trade is
   stopped on that bar.
6. **Exit:** if still open, at the open of the 15:55 bar. There is no target,
   and nothing is held overnight.
7. **Sizing:** risk 1 % of equity, i.e. quantity x |entry - stop| = 1 % of the
   session's opening equity. Notional is capped at 4x equity (the source's cap,
   which is also Reg-T day-trading buying power). Equity compounds day to day.
8. **Costs:** stop-order fills (the entry, and the stop if hit) cost 2 bp each.
   The 15:55 exit costs 1 bp, QQQ's `instruments` row (2 bp spread x 0.5).
   Stop fills are charged double because a stop buys into a move.
9. **No trade:** on NYSE early-close days (13:00 closes, listed in the
   evaluator and its tests). The table keeps bars by clock time, so bars after
   an early close are post-close trading and are never used. Also no trade on
   any session missing its 09:30 or 15:55 bar (the count is reported).

**Series:** the net daily return on equity for every session in the window,
with 0 on sessions without a trade.

### Pass

**Both conditions are required:**

1. **PSR vs 0 >= 0.95** on the full-window daily series, net of the costs above.
2. **Mean daily return > 0 in 2016-2019.** Reason, written here before any run:
   2020-2026 is the author's development sample, where the rule was chosen, so
   a full-window pass carried by those years alone would be the author's
   in-sample fit. 2016-2019 overlaps the author's failed holdout and is the only
   part of our window that is not their tuning period.

Fewer than 300 trades over the window means **not testable**, which is a
written result, not a fail or a pass.

**N = 1:** trial 1 of a new family, opening-range breakout. No earlier test in
this repo used opening-range rules. The squeeze family (F11) is volatility
contraction on 1h crypto, a different family, and the playbox's trials are not
in any family's count (8m). The bar is therefore 0.95, with nothing to correct
for.

**Information only, never part of the verdict:**
- each half's PSR (2016-2019, 2020-2026);
- doubled costs;
- longs only and shorts only;
- PSR of excess returns vs holding QQQ;
- the share of profit from the 10 best trades (the source: 66 %);
- the median trade in R.

### Coverage at registration (2026-12-31, bars counted, no returns)

| | count |
|---|---|
| sessions in the window | 2,763 |
| with a 09:30 bar | 2,763 |
| with the 11:25 bar | 2,763 |
| with a 15:55 bar | 2,760 (the 3 without are early-close days) |
| 09:30 bars with zero volume | 0 |

No data is needed: everything is in stocks.db now.

### What follows

- **A pass:** not a trading rule. It earns at most a separate forward-only
  registration (N = 1) on bars after 2026-12-29, approved before it starts. No
  message may quote the result as a reason to trade.
- **A fail or not testable:** written up as a FINDINGS entry. The
  opening-range family closes at 1 test, and any variant (another range length,
  volume rule, exit time, instrument or the futures) is a new registration that
  counts against it.
- **Either way:** no re-tuning, and the run is never repeated.

- [x] **P21.0 Approval.** *(approved by the owner as written, 2026-12-31.)*
- [x] *(2026-12-31: built; 17 tests in `tests/test_orb_qqq.py`. The 23 early-close days were cross-checked against the data: every one has 0.02-0.22 of its morning volume after 13:00, against 0.33 for the lowest other session. No returns were computed.)* **P21.1 Evaluator.** `app/orb_qqq.py`, with tests on hand-built sessions with known answers: direction and the equal case, the 14-session volume mean and the first 14 sessions, the 11:25 cut-off, gap fills at entry and stop, the same-bar worst case, the 15:55 exit, early-close and missing-bar skips, sizing with the 4x cap, costs, the 300-trade rule, and the two-condition verdict.
- [x] *(2026-12-31, run once at `baf3f36`: FAIL, F41.)* **P21.2 The test.** Commit the code, run once, write FINDINGS F41, then stop and report.

## 9. Not in scope (and why)

| APEX section | status | reason |
|---|---|---|
| §7 Sentiment (Reddit, X, StockTwits, Google Trends) | **deferred indefinitely** | X API is paid and restricted; Reddit API is hostile; literature shows weak standalone edge; Fear & Greed is already collected and is the one sentiment input worth having. Revisit only if Phase 3 fingerprinting shows the existing context feeds predict moves — then, and only then, does a richer attention signal deserve the engineering. |
| §8 Insider Form 4 | **not here** | Equities-only; this pipeline trades crypto. Dave's `edgar-alert` project already ingests Form 4. If a crypto-relevant use emerges (e.g. COIN, MSTR as sentiment proxies) consume its table rather than re-scrape. |
| §9 13F / 13D / COT | **not here** | 45-day-stale disclosures are irrelevant at 1h–4h horizons. COT has no crypto coverage that matters. |
| §6 Forex markets | **deferred** | Different data vendor, different session logic, different cost model. ETFs are Phase 9. |
| Cross-sectional mode for equities | **deferred** (P11, §8g) | F16 and F17 are in; needs a fresh rationale and its own registration. The time-series book was Phase 10 and failed. |
| Individual stocks | **deferred** (P12, §8g) | Needs a point-in-time universe to avoid survivorship bias. |
| SEC filing event study (insider trades and all other filing types) | **deferred** (P13, §8g) | Needs P12's stocks. |
| Order routing from davesbridge to Alpaca | **deferred** | Nothing has passed validation. |
| Derivatives (options, futures) | **out of scope** | No engine for greeks, expiries, margin or rolls, and no edge in the underlyings to express. |
| §13 Local LLM research agent | **replaced** | See §3. Phase 8, if it happens, is Claude API + read-only DB tools. |
| §14 React dashboard with 10 sections | **replaced** by §8b | One page, read-only. |
| §2 Postgres / Redis / auth stack | **replaced** | SQLite + bearer token + Tailscale. |
| Market context series as entry signals (P7.6) | **not in scope** | They feed sizing research only (the roadmap's portfolio and regime phase, P11; Phase 10 is the finished F17 test). None of VIX, the yield curve, credit spreads, the Sahm rule, fed funds, put/call, CAPE, the 200-day state, crosses, weekly RSI or the regime tag may trigger an entry. F18 tested the classic readings of most of them as patterns: none was established. |
| Live order execution | **never in this repo** | davesbridge `DRY_RUN` is the boundary. |

### Declined directions  (added 2026-11-27)

Proposed and declined; reopening one needs a written case in DECISION_LOG first.

| direction | reason |
|---|---|
| Descendants derived from autopsies of winning candidates | Uncountable selection bias: every look at a winner is an untracked trial. Forward tests are pre-registered instead (F13). |
| An autonomous hypothesis-generation service | Forking paths: hypotheses generated after looking at data cannot be counted honestly; and it adds API cost for no new observations. *(2026-12-31: one narrow exception, P20.3's scout. It reads only declared outside sources, never this repo's data or results, can only set status proposed, and is capped at $2 a run; see DECISION_LOG.)* |
| Sentiment or narrative engines, social-media sources | Not licensed or not scrapeable within terms, and they add no independent observations to any test here. |
| A DCF / valuation-signal module as a strategy input | No evidence in scope; valuation is display only (P9.4 tracker). F23's value factor failed. |
| Multi-agent personas (bull, bear, analyst roles) | The adversary is the red team; personas add opinions, not tests. |
| VWAP study on futures (Phase 18) | No futures data here. |
| Intraday equity VWAP on the IEX feed (Phase 18) | Alpaca's free IEX feed carries about 2-3 % of consolidated volume, so a volume-weighted VWAP from it is not the market's VWAP. *(2026-12-30: still declined for IEX. The free plan's SIP history, which carries the consolidated volume, is used by P18.4; see DECISION_LOG.)* |
| Trendline liquidity (Phase 19) | Trendlines are hand-drawn: there is no mechanical definition to test without choosing the lines after the fact. |
| Sweep entries below 15m (Phase 19) | No data: the free feeds give 15m crypto (P18.1) and 5m equity SIP history, and nothing finer is archived. |
| Discretionary level selection (Phase 19) | Levels picked by eye cannot be pre-registered. Every level in P19.1 is a fixed prior-N extreme. |
| A 15-variant VWAP lab, or optimised "quality scores" for bounces (Phase 18) | Every variant and every weight tried is a trial that cannot be counted honestly. |
| Autonomous parameter search (Phase 20) | Every setting tried is a trial in its family's count and raises the A2 ceiling. Searches run only as human-queued optimizer runs under a declared budget (`optimizer.DECLARED_BUDGETS`). |
| Automatic "tweak-to-improve" loops on passing candidates (Phase 20) | F13: any change to a candidate is a new candidate, with its own trial count and, for a forward test, a new registration. A loop that edits what passed turns one honest test into an uncounted search. |
| Multi-test-per-day research schedules (Phase 20) | Trials that are run faster than they are counted raise the A2 ceiling and the family's Bonferroni bar without being seen. The runner takes at most one item a night, and every test it runs is in `research_trials`. |
| Scouting from social video or signal vendors (Phase 20) | No stated rule to pre-register, no sample, and a sales motive. The scout's sources are declared in `docs/scout_sources.yaml`, with social, video, chat and signal sites on a blocked list. |
| An ML bounce classifier (Phase 18) | No observations to train on until the B12 ledger exists; if one is ever proposed, it is a registration of its own with a held-out period. |

---

## 10. Working rules for the agent

1. Read `app/engine.py` and `app/validation.py` in full before anything else.
2. Run `python -m unittest discover -s tests` before and after every change. Add a test for every new statistic.
3. Every new table gets created in an `ensure_tables(conn)` in its module, `CREATE TABLE IF NOT EXISTS`. No migrations framework.
4. Every CLI prints what it did and what the number means, in the style of `analyze.py`'s "Read:" paragraphs.
5. When a result is bad (zero survivors, DSR 0.0), the output says so plainly and says what would change it. That is a successful run.
6. Never touch `davesbridge`'s `DRY_RUN` / `KILL_SWITCH` handling.
7. Commit after each checklist item with the item id in the message (`P2.1 window pinning`).
8. If a step needs a credential or a service that isn't there, stop and say exactly what is missing. Do not stub it and move on.
9. **Bulk writes: commit in batches and hold the write lock briefly.** *(Revised 2026-10-29.)* The agent now runs in the `claude-dev` container on Matrix itself (`docker exec -it claude-dev claude`, see `docs/V2_INSTALL.md`). The repo is at `/work`, the live DB is `/work/data/forge.db` on local disk (`FORGE_DB` is set), and davesbridge's `signals.db` is read-only at `/bridge/signals.db`. So bulk jobs (optimizer runs, backfills, re-annotation) can be run directly from the agent's shell; they no longer have to be handed over as `sf.sh` commands. What has not changed: the collector container shares this file and writes to it every hour (candles, context, and the P4.5 jobs), and SQLite allows one writer at a time. Any job that writes thousands of rows must:
   - **compute first, then write**: never hold an open write transaction across a backtest or a network call;
   - **commit in batches** (on the order of 100 rows or a few seconds of work per transaction, whichever is smaller), so the lock is held for well under the collector's 60 s busy timeout (`main.DB_TIMEOUT_S`);
   - be **restartable**: skip rows already written, so a run killed halfway can be resumed rather than redone.

   Test a new bulk job against a scratch copy first (`sqlite3` backup API into `SF_SCRATCH_DIR` or the temp dir), as before. The history behind the old rule: the P2.3 backfill died mid-run with `disk I/O error` on 2026-10-25, because SQLite locking over the SMB share is unreliable. That applies only to the laptop + SMB setup; if you ever work from the share again, the old rule applies there (no bulk writes over the network, hand over `sf.sh` commands, never enable WAL from the share). The DB is in rollback-journal (`delete`) mode; do not switch it to WAL without also checking the collector and `sf.sh` containers.

## 11. Your first response

1. Confirm you have read §1 and list the three findings from §1 that most change how you'd approach Phase 2.
2. Run the test suite and `python adversary.py --candidate 1033`; paste the verdict.
3. Start on **P2.1**.
