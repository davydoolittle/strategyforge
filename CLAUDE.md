# StrategyForge

A research factory for systematic strategies. The collector (`app/main.py`)
archives hourly crypto candles and market context into `forge.db` and runs the
research jobs on a schedule. Everything else in `app/` is a one-shot CLI:
optimizer, adversary, validation, lineage, paper reconciliation, health, Pine
export, and the TSP allocation module. Nothing in this repo places live orders.

**Read `docs/V2_PROMPT.md` and `docs/FINDINGS.md` before any research task.**

## Where you run

- `claude-dev` container on Matrix (Unraid). The repo is at `/work`.
- Live DB: `/work/data/forge.db` (`FORGE_DB` is set). The collector writes to it
  every hour, so see the bulk-write rule below.
- davesbridge data, read-only: `/bridge` (`/bridge/signals.db`).
- Edgar Alert: separate repo on Matrix, port 8433. `insider_feed.py` reads its `/api/export`; nothing here writes to it.
- CLIs run from `/work/app`. Tests: `python -m unittest discover -s tests`.
- The collector's jobs run the copy of `app/` baked into its image, not this
  share. A change to `main.py` or to a module a job runs takes effect only after
  a rebuild and recreate on Matrix (`docs/V2_INSTALL.md`). This container can't
  do that.

## Rules (`docs/V2_PROMPT.md` §10)

- Never loosen adversary thresholds.
- `approved` is human-only.
- Never touch davesbridge's `DRY_RUN` / `KILL_SWITCH` handling.
- Bulk writes follow §10.9: compute first, then write; commit in batches; be
  restartable; test on a scratch copy first.
- Never commit secrets or `WEB_TOKEN`.

## Findings so far

- **F9:** Core family at 1h: #4027 is the best candidate, and it still fails A2. Per-trade SR ~0.1 can't be validated at 1h.
- **F10:** Null. As a four-pair book, #4027 and #3214 get worse, and no verdict changes.
- **F11:** Null. Squeeze family at 1h: all 14 testable candidates rejected on A2.
- **F12:** TSP, proxy data: no tactical strategy beats 100% C after 2009. They buy smaller drawdowns, not return.
- **F13:** #4027 registered as the N = 1 forward test: PSR vs 0 ≥ 0.95 on forward trades only, ~76 trades at SR 0.184, no re-tuning.
- **F14:** TSP on official prices: F12 stands, nothing beats 100% C. DSRs above 0.95 come from one config moving the noise ceiling, not from an edge.
- **F16:** Core at 1d on ten ETFs: all 8 testable candidates rejected on A2. The best SR so far (#6377, 0.274) is market drift, not timing. No F15 exists.
- **F17:** Pre-registered ETF trend book, N = 1: FAIL against buy-and-hold (PSR 0.032). It cut risk more than return, but no forward test is earned.
- **F18:** Ledger of 52 traditional market patterns: 0 supported, 5 suggestive (about chance), 1 opposite. Context for the TSP report, never a trading rule.
- **F19:** #5833 registered as the SOL squeeze forward test (from F11): PSR vs 0 ≥ 0.95 on SOL trades with signal ≥ 2026-10-29, ~110 trades, 5-6 years, no re-tuning.
- **F21:** P13 route A (1.01 drift, 2005-2026): not testable on free data. 13.2% of 7,919 events at unpriced companies (limit 5%); not run. 2016-on is 2.6%, but using it is a new registration.
- **F22:** Trend switching on the dashboard's 200-day rule: FAIL. Bull-only holding of SPY/IEF/GLD/UUP halves drawdowns but loses return (0 of 4 pass); BTC-gated children of the three forward tests all REJECTED (fewer trades, no stronger evidence).
- **F24:** Calendar effects on the research ten (P10.3, 39 scored tests, p < 0.05/40): only month end in Treasuries passes (IEF +5.1 bp/day, p 0.000016; TLT +8.6 bp, p 0.00041; both halves). One effect, a calendar fact, not a strategy; earns a cost-inclusive registration (backlog B10). No stock calendar effect passes.
- **F25:** Treasury month-end rule (P10.4): FAIL vs buy-and-hold for IEF and TLT (PSR 0.68), though it earned more (TLT 5.3% vs 3.3% a year) with a third of the drawdown; vs cash it wins at PSR 0.999+ (information only). No forward test earned; a cash-alternative forward test would be a new registration (backlog B11).
- **F26:** Crash-risk composite (P7.11, context only), 1997-2026 without the HY spread; funding = CP - T-bill, SOFR - EFFR only as fallback (revised 2026-12-15): crash peaks 42-72; above 65 twice (one hit a year late, one after the bottom); above 50, 4 hits of 5. Not a timing signal.
- **F27:** Forward-test signals now come from the engine (P4.6, `live_signals.py`), chained to the candle commit. Parameters, pass rules and the F13/F19 clocks unchanged. Evidence: 4 of 4 TradingView alerts bar-exact on finished candles (consistent, not proof). Engine signals never count toward P4.3.
- **F28:** VWAP bounce on 15m BTC and ETH (Phase 18 event study, 8,753 events): 0 of 42 tests pass. H1 fails on both pairs, so no strategy family is built.
- **F29:** VWAP bounce on up-so-far days, long only (P18.2b, Bonferroni over 84): 0 of 42 pass, H1 fails on both pairs. Phase 18: 84 tests, no pass; the gate stays shut.
- **F30:** VWAP bounce on Nasdaq (QQQ + AAPL, GOOGL, MSFT, NVDA, AMZN; 5m SIP bars 2016-2026; both event sets, p < 0.05/300): 0 of 216 pass. The VWAP family is closed at 300 tests.
- **F31:** POC retest after a consolidation breakout (P18.5, the owner's second anchor, 15m BTC/ETH, p < 0.05/318): 0 of 18 pass. Retests do worse than the breakout itself. The VWAP family, POC included, is closed at 318 tests.
- **F32:** POC retest on Nasdaq (P18.6, QQQ + 5 largest, 5m SIP, p < 0.05/372): 0 of 54 pass. The family (VWAP + POC) is closed at 372 tests.
- **F33:** Sweep diagnostic (P19.0): 11 of 207 stop-outs of #3214 / #4027 were wick-through sweeps; about half were full-body closes. The swing-stop variant (one trial each, #7301 / #7302) makes IS worse for both. No change to the forward tests.
- **F34:** Liquidity-sweep ledger (P19.1; 16 series: crypto 1h and 15m, ten daily ETFs; p < 0.05/590): 0 of 590 pass, and H1 fails everywhere. The P19.2 gate is shut and Phase 19 is closed.
- **F35:** S&P 100 breadth gauge (P7.12, context only, 2016-10 on, survivor-biased): of 5 entries into red (< 40 %), 2 were hits, 1 partial and 2 false alarms, all with SPY already 10-17 % down. Median SPY 6-month return was +18.8 % after red and +20.6 % after a washout. In the composite, the 2020 peak becomes 66.4, the 2022 peak 46.8, and there is one new false alarm above 50 (2023-10).
- **F36:** Historical POC stack (P18.7, the last 12 consolidations' POCs, 15m BTC/ETH, p < 0.05/390): 0 of 18 pass. Older POCs don't continue (H11 does not hold), and range volume doesn't rank them. The VWAP/POC family is closed at 390 tests.
- **F37:** POC stack on the ten ETFs, daily (P18.8, p < 0.05/480): 0 of 90 pass. Older POCs lean slightly positive (22 of 30), but nothing is near the bar. The VWAP/POC family is closed at 480 tests.
- **F38:** POC stack on Nasdaq 5m (P18.9, QQQ + 5 largest, p < 0.05/534): 0 of 54 pass. Touches of past POCs are followed by the drift. The VWAP/POC family is closed at 534 tests.
- **F39:** POC stack on SOL and XRP 1h (P18.10, p < 0.05/552): 0 of 18 pass. The VWAP/POC family is closed at 552 tests.
- **F40:** POC stack on BTC and ETH 1h (P18.11, 2021-2026, p < 0.05/570): 0 of 18 pass, and older POCs come out slightly negative. The VWAP/POC family is closed at 570 tests.
- **F41:** QQQ opening-range breakout on 5m bars (Phase 21, B25, N = 1, 979 trades, 2016-2026): FAIL on both conditions (PSR 0.67; 2016-2019 mean -1.4 bp a day). +9.4 % in 11 years against +516 % holding; without the 10 best trades it loses. The opening-range family is closed at 1 test.
- **F20:** Pre-registered cross-sectional 12-1 momentum, 9 sector + 17 country ETFs, N = 1: FAIL (excess Sharpe -0.06, PSR 0.37). Same risk as equal weight, no selection skill. Closed; variants need their own registration.
- **F23:** Seven stock factors on point-in-time S&P 500, 2017-2026: FAIL, 0 of 6 testable (best: unchanged 10-K, PSR 0.79 vs 0.99286); profitability not testable (58.6% data). Family closed.

## State of play

- F10, F11 null.
- No further 1h family searches.
- The core 1d ETF budget is spent (`optimizer.DECLARED_BUDGETS`). ETF bars are frozen in snapshot `etf-2026-10-30`.
- Insider data is UNTESTED context. No message may predict a move until a pre-registered study passes.
- The momentum screen covers the top 50 US ETFs by dollar volume, re-ranked weekly (`etf_universe.py`). Research stays on fixed lists (`equities.RESEARCH_SETS`), never the screen's list.
- TSP module retired 2026-11-08: no tactical rule beat 100% C (F12, F14). The `tsp` job and dashboard panel are gone; `app/tsp_*.py`, its tables and F12/F14 stay as the record. Do not re-open it as research.
- Market context (P7.6, `market_context.py`, `regime_equity.py`) is dashboard context and sizing research only, never an entry signal (V2_PROMPT §9). No dashboard text may name an instrument to buy or sell; a test enforces it.
- No strategy in this repo has beaten buy-and-hold. Changing Phase 10's rule after F17 is a new hypothesis and needs its own registration.
- Forward tests #3214, #4027 and #5833 running, all marked `forward_test`. #3214's first paper trade (ETH short) opened 2026-11-06.
- P4.6 (2026-12-22): `live_signals.py` posts engine signals to davesbridge (still DRY_RUN) after each hourly candle commit; nothing is posted until `data/bridge.env` exists. `signals_log` holds every evaluated bar. P4.3 evidence counts TradingView alerts only.
- Phase 14 done: FAIL (F20). Research symbols are the ten (`equities.UNIVERSE`) plus Phase 14's 26 (`XSMOM_UNIVERSE`), frozen in snapshot `xsmom-2026-11-06`.
- P12/P13 (point-in-time S&P 500 universe, then drift after 8-K item 1.01 material agreements, N = 1) are planned in V2_PROMPT §8i on free data only (owner: no paid services), route A (history with a worst-case rule for missing prices) + B (forward recording). Rule approved 2026-11-09; SEC User-Agent in `/data/sec.env`, sent to SEC only. Data in `/data/stocks.db` (never forge.db). Route B started 2026-11-09 (fixed). Route A closed: not testable on free data (F21). CIK map 969/1,036.
- B3 / Phase 13A (V2_PROMPT §8l): drift after item 1.01 on 2016-01-01 to 2026-08-31, P13's rule otherwise unchanged, PSR >= 0.95 with the worst case. Approved as written 2026-12-15. Next: its 472 tickers' bars (queue reordered; about 2027-01-20 after a collector rebuild), snapshot, evaluator with tests, then one run. Do not re-tune.
- Phase 15 (V2_PROMPT §8j): seven stock factors on point-in-time S&P 500, 2016-2026 (momentum, 52-week high, low vol, reversal, profitability, value, unchanged 10-K), Alpaca bars + SEC XBRL + 10-K word counts. Approved as written 2026-11-18; pass PSR >= 0.99286 (Bonferroni over 7). Done 2026-11-20: FAIL (F23). Its `f15_*` tables were copied into the live stocks.db on 2026-11-20; the P15.1 scratch copy was then deleted (its result JSON and logs stay in `data/scratch/p15/`).
- Crash-risk panel (P7.11, `crash_risk.py`, F26, F35): ten stress gauges (the tenth is P7.12's S&P 100 breadth, % above the 200-day, from 2016-10, survivor-biased) and a 0-100 composite at the top of the dashboard, refreshed by the daily `market_context` job. Context only, never an entry signal; weights and thresholds are conventions, not fitted.
- Status strip (P7.9, `system_status.py`): six read-only pills at the top of the dashboard (collector heartbeat, candles, live signals, davesbridge health, equities, dashboard). The collector writes a `heartbeat` row every loop pass. DRY RUN ON is amber by design, never green.
- Market trend strip (P7.7, `market_trend.py`): Bull/Flat/Bear for SPY, BTC, IEF, GLD, UUP from the fixed 200-day rule. Context only. Phase 16 done: FAIL (F22). No strategy switches on the trend; the forward tests run unchanged.
- P9.4 stock tracker (display only): today's S&P 100 (`tracker.py`, Alpaca bars), SEC company facts and trailing ratios (`fundamentals.py`), declared screens (`screens.py`, thresholds in RESEARCH_BACKLOG), the `watchlist` table, the Tracker panel. Never a backtest universe: single-stock backtests need P12's point-in-time list. web.py's only write is POST/DELETE /api/watchlist through an authorizer-fenced connection.
- P9.5 trade windows (display and journal only): `trade_windows.py` (POSITION P1-P5, SWING S1-S5, near-misses, trend arrows, paper baskets), `journal.py` (marked trades, daily status), `screens_report.py` (monthly reports; at six months a FINDINGS entry in data/reports, appended from claude-dev with `--append-findings`). All inside the daily `tracker` job. Baskets' forward record starts at the close of 2026-11-27. Day trading declined for this data. The fenced web connection writes only `watchlist` and `trades_journal`.
- Governance: `docs/RESEARCH_BACKLOG.md` (ideas, not approvals; declared lists and thresholds), `docs/DECISION_LOG.md` (one dated line per decision); declined directions in V2_PROMPT §9.
- P10.5 forward test (approved 2026-11-27): month-end Treasury exposure vs cash, IEF and TLT, from 2026-12, one verdict at 72 months (2032-11), PSR >= 0.975 each; `treasury_month_end.py --forward` prints readings for the record and refuses a verdict before month 72. Do not re-tune or stop it early.
- Phase 17 (V2_PROMPT §8m, approved 2026-12-24):
  - **Playbox** (`playbox.py`): a quarantined weekly search on the four crypto pairs at 1h, 4h and 1d, with 300 trials a round.
    - It writes only to its `playbox_*` tables, through a fenced connection, and never feeds candidates, lineage, paper or the bridge.
    - Each frozen version is judged only on candles after its freeze.
    - The fixed purge rule retires versions and never deletes them.
    - Its trials are not in A2's N; they are counted in its own ledger.
    - A version worth trading needs a fresh N = 1 registration.
    - Part C (approved 2026-12-31): separate crypto, etf and nasdaq5m groups (nasdaq5m: QQQ + 5 largest on 5m SIP bars, topped up daily by `eq_bars_5m.py --topup`), playbox-only families donchian and revert (the optimizer refuses them), and the promotion screen: one look per version at 26 weeks (>= 20 trades, beats holding, PSR of excess >= 0.95). Only an eligible version may be registered, as an N = 1 forward test over 52 weeks.
  - **List journeys** (`list_journeys.py`): when names made the trade windows, the stock screens or the ETF screen, how they rode, and run-up signs against near-misses that never entered.
    - Descriptive only; `lj_*` tables.
    - Reconstructed history uses today's S&P 100 and ETF list, so it favours survivors.
- Phase 18 (V2_PROMPT §8n, owner's spec 2026-12-30): `candles_15m` (BTC and ETH, Coinbase 15m, hourly top-up job), `vwap_events.py`. F28-F32, F36-F40: 570 tests (VWAP on crypto, crypto up days and Nasdaq 5m SIP in stocks.db `eq_bars_5m`; the POC anchor on crypto and Nasdaq, `poc_events.py`, `poc_nasdaq.py`, `poc_stack.py`, `poc_stack_etf.py`, `poc_stack_nasdaq.py`, `poc_stack_1h.py`; daily ETFs, Nasdaq 5m, crypto 1h). None passes; P18.3 is not built and the family is closed.
- Phase 19 (V2_PROMPT §8o, owner's spec 2026-12-31): liquidity-sweep reversal. P19.0 is done (F33; `sweep_diag.py`, shown on the autopsy panel; engine cfg `swing_stop`). P19.1 is done (F34; `sweep_events.py`): 0 of 590 pass, the gate is shut and the phase is closed.
- Phase 20 (V2_PROMPT §8p, owner's spec 2026-12-31): research runner and scout. `docs/backlog.yaml` is the backlog's source of truth; `RESEARCH_BACKLOG.md` is generated from it (`research_queue.py --render`), so edit the YAML, never the .md. `research_queue.py --sync` (claude-dev) carries the queue and results between the YAML, FINDINGS and forge.db `research_*`. Nothing in Phase 20 builds a family, searches parameters, edits a strategy or touches a forward test.
- Phase 21 (V2_PROMPT §8q, B25, approved 2026-12-31): one pre-registered test of a QQQ opening-range breakout on 5m SIP bars, 2016-01-04 to 2026-12-29, `orb_qqq.py`. Done 2026-12-31: FAIL (F41); the family is closed at 1 test.
- Failures are never deleted: every trial counts in A2's N.
