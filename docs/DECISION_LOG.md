# Decision log

One dated line per decision, oldest first. The evidence behind each is the
FINDINGS entry named; this file only records what was decided. Seeded
2026-11-27 from FINDINGS F1-F16 (there is no F15); later decisions are added as
they are made.

| date | decision | evidence |
|---|---|---|
| 2026-10-26 | V4.1 random search on four 1h pairs has no validatable edge: no candidate promoted; more trials raise the bar, so the lever is observations per hypothesis, not optimisation. | F1 |
| 2026-10-26 | Ablation keeps only components that earn their place; children of #2716 and #3214 are tracked as lineage, not promoted. | F2 |
| 2026-10-26 | Effective-trial counting (N_eff) is reported beside A2 but does not replace N; it changed no verdict. | F3 |
| 2026-10-26 | A4 and A7 tightened so the soft attacks discriminate; thresholds are never loosened afterwards. | F4 |
| 2026-10-26 | vol_of_vol is not adopted as a filter: it fails the P3.2 gate once duplicate trades are removed. | F5 |
| 2026-10-26 | Event fingerprints are context only; the young context feeds are not used as signals. | F6 |
| 2026-10-26 | The regime tag is a descriptive feature, not a selector: at 1h the entry rule decides it, and no candidate is single-regime on daily bars. | F7 |
| 2026-10-28 | No chop-only V4.1 filter: SR per trade doubles but trades fall 3-5x and the evidence does not improve. | F8 |
| 2026-10-29 | Core family at 1h: #4027 is the best candidate yet still fails A2; per-trade SR around 0.1 cannot be validated at 1h. | F9 |
| 2026-10-29 | No four-pair book of #4027 or #3214: pooling dilutes SR and verdicts do not change. | F10 |
| 2026-10-29 | No further 1h random searches on the four crypto pairs; squeeze on SOL is the one hypothesis worth a forward test. | F11 |
| 2026-10-29 | TSP tactical rules are drawdown control, not an edge; they are presented as a risk preference. | F12 |
| 2026-10-30 | #4027 registered as the N = 1 forward test (PSR vs 0 >= 0.95 on forward trades, no re-tuning). | F13 |
| 2026-11-01 | On official TSP prices F12 stands: nothing beats 100% C; DSRs above 0.95 there come from one config moving the noise ceiling. | F14 |
| 2026-11-01 | Core 1d on ten ETFs rejected; the declared 1d ETF budget is spent and the bars stay frozen in snapshot etf-2026-10-30. | F16 |
| 2026-11-27 | P10.3 calendar-effects study registered and approved as written (4 hypotheses x 10 ETFs, p < 0.05/40, same sign in both halves). | V2_PROMPT P10.3 |
| 2026-11-27 | Calendar effects: only month end in Treasuries passes (IEF, TLT); no stock calendar rule is earned; a cost-inclusive Treasury month-end rule may be registered next (backlog B10). | F24 |
| 2026-11-27 | P10.4 Treasury month-end rule registered and approved as written (IEF and TLT, vs buy-and-hold, PSR >= 0.975 each). | V2_PROMPT P10.4 |
| 2026-11-27 | Treasury month-end rule fails against buy-and-hold as registered; no rule switches on it; a forward test against cash would be a new registration (backlog B11). | F25 |
| 2026-11-27 | P10.5 registered and approved as written: month-end Treasury exposure vs cash, IEF and TLT, forward from 2026-12, one verdict at 72 months (2032-11), PSR >= 0.975 each. | V2_PROMPT P10.5 |
| 2026-12-02 | Crash-risk meter (P7.11) stays as built, with no momentum component: momentum turns only after a fall begins (15 SPY 200-day down-turns 1994-2026, already 4-23% down, 4 followed by a further 20%+ fall), and re-weighting after F26 would fit four crashes. A variant needs its own registration. | F26 |
| 2026-12-13 | Crash-risk funding gauge switched to two sources at the owner's request (SOFR - EFFR primary from 2018-04, DCPF3M - DTB3 fallback and earlier history); composite and calibration recomputed and F26 revised, old figures kept in the entry. Zone colours set to plain traffic lights. | F26 |
| 2026-12-15 | Crash-risk funding gauge: commercial paper (DCPF3M - DTB3) primary again, SOFR - EFFR only as fallback, because SOFR - EFFR stayed calm in March 2020. Recomputed; F26 revised with every version kept. Retired `tsp` job row set to enabled = 0 (kept as the record, hidden from the panel). | F26 |
| 2026-12-15 | Phase 13A (B3) registered and approved as written: drift after item 1.01, events 2016-01-01 to 2026-08-31, P13's rule otherwise, PSR >= 0.95 with the worst case, trial 1 of the 1.01 family. Bar queue reordered to its tickers first. | V2_PROMPT 8l |
| 2026-12-20 | paper.py judges an alert only on finished candles (a later candle must exist; a disagreement waits one bar more). Signals 6 and 7 (#3214, 2026-12-17 and 12-19) had been marked as disagreements on a half-formed bar; rechecked in place at the owner's request, first results kept in the note: 4 of 4 agreed. Engine, Pine and the 90% bar unchanged. | paper.py |
| 2026-12-20 | Tracker's trailing twelve months corrected (`fundamentals.ttm`): 10-Q cash flows are year-to-date totals, so cash flow had stayed at the last fiscal year; now last fiscal year + year to date - same period a year earlier. Proxy statements (DEF 14A) no longer replace 10-K/10-Q figures (FedEx, Arista, Medtronic, Schwab net income was read in the wrong units). Rules P1-P5 and thresholds unchanged. The 2026-12-18 position close was re-scored at the owner's request: 24 names have a rule result that changed, MU passes all five again (journal trade 2 yellow -> green). Originals in data/reports/tw_position_2026-12-18_before_ttm_fix.json; earlier closes and basket history stand as recorded, with the old error in them. | trade_windows.py |
| 2026-12-22 | P4.6 built as specified: forward-test signals come from the engine (live_signals.py), chained to the hourly candle commit; parameters, pass rules and the F13/F19 clocks unchanged. Engine-sourced rows are recorded as the forward signal and kept out of the P4.3 agreement; health.py keeps #5833 on engine trades. Hourly top-up moved to a minute after the top of the hour. | F27 |
| 2026-12-22 | The 2026-12-18 position close was re-scored a second time at the owner's request: the collector, not yet rebuilt, had re-scored it with the old 12-month code on 2026-12-21 19:09 and undone the 2026-12-20 correction. Same result as on the 20th (MU passes all five; trade 2 green). The overwritten rows are kept in data/reports/tw_position_2026-12-18_rescored_by_old_code_2026-12-21.json. Collector rebuilt 2026-12-22 01:33, so it cannot recur. | trade_windows.py |
| 2026-12-24 | PROPOSED, awaiting approval: Phase 17 playbox (V2_PROMPT 8m). Partly reopens two declined directions, an automated search loop and new 1h searches. The case: the playbox is quarantined (own tables, fenced writes, never a candidate, lineage entry or posted signal), every trial is counted in its own ledger, and "better" is judged only on candles after each version's freeze. Graduation only by a fresh N = 1 registration. Purged versions are retired, never deleted. | V2_PROMPT 8m |
| 2026-12-24 | Part B added to the P17 draft (V2_PROMPT 8m): list journeys for stocks and ETFs that made a list (entry and exit, Bull / Flat / Bear while on it, run-up, signs counted against a base rate). Descriptive only, nothing selects or alerts; reconstructed history is labelled as biased toward survivors. Awaiting approval with part A. | V2_PROMPT 8m |
| 2026-12-24 | APPROVED by the owner as written: Phase 17 (V2_PROMPT 8m), part A the quarantined crypto playbox judged only forward with the fixed purge rule, part B list journeys for stocks and ETFs. Built the same day; the forward tests, budgets and adversary are unchanged. | V2_PROMPT 8m |
| 2026-12-25 | P17 playbox: the first round ran at the collector's start (2026-12-25 00:18 UTC, freeze 2026-12-24 23:00), not on Sunday 2026-12-27 20:00 as 8m says. A weekly job that has never run starts at once by design (main.JobRunner catch-up), which the build missed. The round and its v1 stand (300 trials counted, nothing deleted); rounds follow the Sunday schedule from 2026-12-27. | V2_PROMPT 8m |
| 2026-12-30 | Phase 18 registered from the owner's spec (given as "Phase 10", renumbered): VWAP bounce on 15m BTC-USD and ETH-USD, event study first, a strategy family only if H1 passes the gate. US anchor = 09:30 New York (owner's choice over a fixed 13:30 UTC). The hypotheses and definitions (B12) were fixed before any data was fetched. Four directions declined (V2_PROMPT 9). | V2_PROMPT 8n, RESEARCH_BACKLOG B12 |
| 2026-12-30 | Phase 18 event study run once as declared (B12): 0 of 42 pass, H1 fails on both pairs (F28). The P18.3 gate is not met; stopped for the owner's review as asked. | FINDINGS F28 |
