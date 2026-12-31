<!-- Generated from docs/backlog.yaml by app/research_queue.py --render. Edit the YAML, not this file. -->

# Research backlog

What could be tested next, and the screens' declared thresholds. Seeded
2026-11-27 from V2_PROMPT's roadmap (sections 8g-8k) and FINDINGS. **An item here
is not approved.** Before anything runs it gets a registration in V2_PROMPT,
approved by the owner as written, with its hypothesis list, trial budget and
pass rule fixed. Every result, pass or fail, becomes a FINDINGS entry, and a
closed family's trials keep counting.

## Open candidates

| id | idea | status | prior evidence / constraint |
|---|---|---|---|
| B1 | P11 portfolio / regime mode across asset classes | deferred | F16, F17, F22: no timing skill per ETF; trend switching cuts drawdowns, not return. Needs a fresh rationale and a benchmark drift cannot beat. |
| B2 | P13 filing-type event study (the list in V2_PROMPT "P13 in detail") | deferred | Each type x direction x horizon is a trial; deflated across ~150. Needs P12's point-in-time universe (built, stocks.db) and prices. |
| B3 | P13 route A on 2016-on only (1.01 drift) | registered (V2_PROMPT 8l), approved as written 2026-12-15; bars being fetched | Window 2016-01-01 to 2026-08-31 (holds complete before route B begins); coverage at registration 2.5% unpriced (limit 5%), ~1.1% unmapped (limit 2%). No return has been seen. |
| B4 | P13 route B (forward recording) | running since 2026-11-09 | Verdict only at the registered size, years away. |
| B5 | Sector-only cross-sectional momentum | not registered | F20: the sector sleeve was slightly ahead (PSR 0.60), which is not evidence; would count F20 as trial 1. |
| B6 | Another trend rule (50-day, momentum score, per-pair trend) | not registered | F22 is trial 1 of that family. |
| B7 | 15m timeframe for squeeze (more trades per hypothesis) | not registered | F11; budget to be declared before the run. |
| B8 | Calendar effects on the ETF universe (below) | done 2026-11-27 (F24): Treasury month end passes, all else fails | F18 already tested turn-of-month on SPY (SUGGESTIVE, did not survive the correction): it counts. |
| B10 | Treasury month-end rule, cost-inclusive (hold IEF or TLT in the last five trading days of the month, cash otherwise) vs buy-and-hold | done 2026-11-27 (F25): FAIL vs buy-and-hold; beats cash (information only) | Counts F24 as trial 1 of the family; the effect is published (index extension) and may fade. |
| B11 | Month-end Treasury exposure vs cash, forward only from 2026-12 | registered (V2_PROMPT P10.5), approved 2026-11-27; forward from 2026-12, verdict at 72 months (2032-11) | F25: beats cash at PSR 0.999+ in history (information only); a forward test would be trial 2 of the family. |
| B9 | Profitability factor with complete data | not testable now | F23: 58.6% data coverage on free XBRL. |
| B12 | VWAP bounce on 15m BTC-USD and ETH-USD: event study first (below), a strategy family only if H1 passes the gate | event study done 2026-12-30 (F28): 0 of 42 pass, H1 fails on both pairs, gate not met | New timeframe and family; counts nothing from F9-F11. B7 (15m squeeze) stays separate. |
| B13 | B12 restricted to long events on a day that is up so far (owner's request after F28) | done 2026-12-30 (F29): 0 of 42 pass, gate not met | Second look after F28: Bonferroni over 84 tests (both sets). |
| B14 | VWAP study on Nasdaq: QQQ, AAPL, GOOGL, MSFT, NVDA, AMZN on 5m SIP bars, both event sets (below) | done 2026-12-30 (F30): 0 of 216 pass; family closed at 300 VWAP tests | Third look at the VWAP idea: Bonferroni over all 300 VWAP tests. The five stocks are today's largest, so they are survivor-biased. |
| B15 | Crypto cross-sectional momentum (from a Simple Trader reel, Jan 2023 screener example). Hypothesis: among liquid Coinbase USD pairs, the top decile by 1-month return outperforms the universe over the next 1-4 weeks (Liu & Tsyvinski). Optional filter, tested second: entry only on a retest of the broken 20-day high within 1.5%. | queued | Needs: daily bars for all Coinbase USD pairs, delisted ones included (survivorship risk; whether the products API exposes delisted status is still to be checked and noted here), a $ volume floor, a weekly-rebalance paper basket and a declared budget. Not to be built as a discretionary "horizontal line" strategy. The reel's 10%-risk sizing and affiliate funnel are recorded as the reason the source is not treated as evidence. |
| B16 | Volume-profile POC retest after a consolidation breakout on 15m BTC-USD and ETH-USD (owner's P10.2 amendment, below) | done 2026-12-31 (F31): 0 of 18 pass, gate not met; family closed at 318 tests | Reopens the VWAP family (closed at 300 tests, F30) with a second anchor. Bonferroni over 318. If H8 passes, the P18.3 family uses the POC anchor only. |
| B17 | B16's POC-retest study on Nasdaq 5m SIP bars (QQQ, AAPL, GOOGL, MSFT, NVDA, AMZN; below) | done 2026-12-31 (F32): 0 of 54 pass; family closed at 372 tests | Owner's request after F31. Bonferroni over 372 (318 prior + 54). The stocks are survivor-biased, as in B14. |
| B19 | Historical POC stack: the last 12 completed consolidations' POCs as a level set on 15m BTC-USD and ETH-USD (owner's amendment; below) | done 2026-12-31 (F36): 0 of 18 pass; family closed at 390 tests | Reopens the VWAP/POC family (closed at 372, F32). Bonferroni over 390. |
| B20 | B19's POC stack on the ten research ETFs, daily bars (owner's request after F36; below) | done 2026-12-31 (F37): 0 of 90 pass; family closed at 480 tests | Reopens the VWAP/POC family (closed at 390, F36). Bonferroni over 480. |
| B21 | B19's POC stack on Nasdaq 5m SIP bars (QQQ, AAPL, GOOGL, MSFT, NVDA, AMZN; below) | done 2026-12-31 (F38): 0 of 54 pass; family closed at 534 tests | Owner's request after F37. Reopens the family (closed at 480). Bonferroni over 534. Stocks survivor-biased, as in B14. |
| B22 | B19's POC stack on SOL-USD and XRP-USD, 1h (below) | done 2026-12-31 (F39): 0 of 18 pass; family closed at 552 tests | Owner's request after F38. Reopens the family (closed at 534). Bonferroni over 552. |
| B23 | B19's POC stack on BTC-USD and ETH-USD, 1h (below) | done 2026-12-31 (F40): 0 of 18 pass; family closed at 570 tests | Owner's request after F39. Reopens the family (closed at 552). Bonferroni over 570. Same pairs as F36 at 15m: a longer history at a coarser bar, not independent evidence. |
| B18 | Liquidity-sweep reversal (Phase 19, owner's spec; below): P19.0 diagnostic on #3214 / #4027 stop-outs, then P19.1 ledger and P19.2 gate | done 2026-12-31: P19.0 (F33); P19.1 0 of 590 pass, gate not met (F34); Phase 19 closed | The P19.0 variant is 1 trial per strategy family. P19.1's test count and Bonferroni are fixed here before it computes. |
| B25 | Nasdaq-100 opening range breakout with first-candle direction and volume filter | parked 2026-12-31 by the owner (scout proposal kept; the source's own out-of-sample test failed, and our 2016-on QQQ 5m bars overlap both its test and tuning periods). Not approved, not queued. | Scout grade: Testability high: the rule is nearly complete and a QQQ share version can be approximated on 5m SIP bars from 2016. Credibility of the edge is low: the source itself reports a failed out-of-sample test and concentrated profits. Duplicate of: none. Data on hand: partly. |

## B8. Calendar-effects study: hypothesis list (declared 2026-11-27, before any run)

Universe: the research ten (`equities.UNIVERSE`), snapshot `etf-2026-10-30`.
Each hypothesis is tested once per ETF; the significance bar is Bonferroni
across all 4 x 10 = 40 tests (one-sided p < 0.05 / 40). F18's turn-of-month
reading on SPY is already on the record and is not re-scored as new.

| # | hypothesis | on days | against |
|---|---|---|---|
| C1 | turn of month | last trading day and first three of each month | all other days |
| C2 | day of week | each weekday separately (counted as one hypothesis, the most extreme weekday, with its own 5-way correction inside) | the other weekdays |
| C3 | options-expiration week | the week containing the third Friday | all other weeks |
| C4 | month end | the last five trading days of the month | all other days |

Written up as a FINDINGS entry whatever the result. Registration, data checks and
the test statistic go into V2_PROMPT before the run.

## B12. VWAP event study: hypothesis list (declared 2026-12-30, before any data was fetched or computed)

Owner's spec 2026-12-30, registered as Phase 18 (V2_PROMPT 8n).

**Data.**
- Coinbase Exchange 15-minute candles for BTC-USD and ETH-USD, from `candles_15m`. Closed bars only.
- Study window: 2025-01-01 00:00 UTC to 2026-12-29 23:45 UTC (bar open times). It is fixed now and not extended.

**Anchors.** Two session VWAPs, each reset at its anchor:
- **UTC:** 00:00 UTC every day.
- **US:** 09:30 America/New_York every calendar day, which is 13:30 UTC in US daylight time and 14:30 UTC otherwise (owner's choice, 2026-12-30). Weekends count: crypto trades every day.

A session runs to the next anchor.

**Definitions.**
- **VWAP:** typical price (H+L+C)/3, weighted by volume over the session through the current bar.
- **Bands:** σ is the volume-weighted standard deviation of typical price around VWAP; bands at ±1σ and ±2σ. They are recorded for description only.
- **ATR(14):** Wilder's ATR on the 15m bars, continuous across sessions.
- **Side and crossings:** a bar is above VWAP if its close is above, below if its close is below. Crossings = changes of side across the last 16 bars of the session (zeros skipped).
- **Trend state:** the bar is the 16th or later of its session, at least 12 of the last 16 bars are on one side (75 %), and there are at most 2 crossings. Up if the side is above, down if below.

**Event** (direction d = +1 up, -1 down; one state machine per pair and anchor, reset at each session start):
- **Armed:** a bar in trend state d.
- **Extended:** while armed, the bar's far extreme (high for up, low for down) reaches at least 1.0 ATR beyond VWAP. The extension's start is the first bar that left the zone (more than 0.15 ATR beyond VWAP) on the way out.
- **Event:** the first later bar whose near extreme (low for up, high for down) comes within 0.15 ATR of VWAP, or crosses it. Classified as:
  - **near-miss:** it did not reach VWAP;
  - **touch:** it reached VWAP but the close stayed on the trend side;
  - **penetration:** the close is beyond VWAP.
- **Abort:** a trend state in the other direction before the return.
- **Re-arming:** after an event the machine re-arms only from a later bar in trend state and needs a new extension.

**Recorded per event.**
- **Description:** side, anchor, type, distance travelled (largest excursion, in ATR), bars to return (largest-excursion bar to event bar), pullback/impulse volume ratio (mean volume from the bar after the largest excursion to the event bar, over the mean from the extension start to the largest excursion), retest ordinal (1st, 2nd, 3rd+ event of this session, anchor and direction), penetration depth (in ATR, 0 if none), approach speed ((largest excursion − event-bar distance) / bars to return, ATR per bar), UTC hour, crossings at arming.
- **Outcomes** in the trend direction, entry at the event bar's close, no costs:
  - return at +4, +8 and +16 bars: d × (close[i+h] / close[i] − 1);
  - MFE and MAE over bars i+1 to i+16, in ATR;
  - VWAP held: no close on the wrong side of the session's VWAP within those 16 bars, counting only bars still in the session.

**Tests.** Two pairs × three horizons (4, 8, 16) × seven hypotheses = 42. Bonferroni: one-sided p < 0.05 / 42 = 0.00119, two-sided for H7.

**De-clustering.** At horizon h, an event is used only if no event already used, on the same pair, opened within the previous h bars. Taken in time order, from the anchors' events pooled; an event bar with the same direction under both anchors counts once. Every test uses this sample, except H6 (below).

| # | hypothesis | test (per pair, per horizon) |
|---|---|---|
| H1 | Continuation return after an event > the unconditional return in the trend direction | Mean event return minus the mean d × return over every bar in trend state (either anchor, deduplicated by bar and direction). One-sided z with SE = √(se_events² + se_bars²); se_bars from every h-th trend-state bar. |
| H2 | First retest > later retests | Ordinal 1 vs 2+. One-sided Welch. |
| H3 | Declining pullback volume > rising | Ratio < 1 vs ratio ≥ 1. One-sided Welch. |
| H4 | Slow pullbacks > fast | Approach speed below vs at or above the pair's median. One-sided Welch. |
| H5 | Near-misses ≥ touches | Near-miss vs touch (penetrations excluded). Tested as near-miss > touch, one-sided Welch. Failing to reject is not evidence of "≥". |
| H6 | US-anchor events > UTC-anchor events | De-clustered within each anchor separately. Events on the same bar and direction under both anchors are dropped from both groups. One-sided Welch. |
| H7 | Trend-state strength (crossings at arming) predicts the outcome | Spearman ρ between crossings at arming and return. Two-sided, normal approximation. |

**Reporting.** The full 42-row table becomes FINDINGS F28 whatever it shows: n, means, statistic, p, pass or fail.

**Gate (P18.3).** H1 passes on both pairs at one or more horizons, or no strategy family is built, and that is the finding.

## B13. VWAP event study on up-so-far days: hypothesis list (declared 2026-12-30, after F28, before computing)

The owner asked, after F28, for the B12 study restricted to trending (upward) days. Everything in B12 is unchanged except the following.

- **Events:** long events only (trend state up), and only when the event bar's close is above the session's opening price.
  - The opening price is the open of the anchor's first bar: 00:00 UTC for the UTC anchor, 09:30 New York for the US anchor.
  - This is known at the event, with no look-ahead (the owner's choice over a daily-trend rule or the day's own close).
- **H1 benchmark:** every up trend-state bar whose close is above its session's opening price (either anchor, deduplicated by bar).
- **H6:** each anchor uses its own session open.
- **Tests:** the same 7 hypotheses x 3 horizons x 2 pairs = 42.
- **Pass bar:** Bonferroni over both sets, the 42 tests in F28 plus these 42: one-sided p < 0.05 / 84 = 0.000595 (two-sided for H7) (owner's choice).
- **Gate:** P18.3 opens only if H1 passes this bar on both pairs at one or more horizons. The strategy would then trade long only, on up-so-far days.
- **Reporting:** the result is FINDINGS F29, whatever it shows. The F28 tables (`vwap_tests`) are kept; this set goes to `vwap_tests_upday`.

## B14. VWAP event study on Nasdaq: hypothesis list (declared 2026-12-30, before any bar was fetched)

The owner's request after F29. All choices below are the owner's from 2026-12-30.

**Universe** (fixed now):
- QQQ;
- the five largest Nasdaq-listed companies by the tracker's market cap on 2026-12-29: AAPL, GOOGL, MSFT, NVDA, AMZN (one share class each).

These are today's winners: the stock results are survivor-biased by construction, and QQQ is not.

**Data.**
- Alpaca 5-minute bars from the SIP feed (consolidated volume from every US venue), split-adjusted, regular hours only: bars opening 09:30 to 15:55 New York.
- The free plan serves SIP history except the latest 15 minutes. On 2026-12-01 IEX carried 1.4 % of QQQ's first 15 minutes of volume, which is why the IEX-only direction was declined.
- Stored in `/data/stocks.db`, table `eq_bars_5m`.
- Window: event bars from 2016-01-04 to 2026-12-29.

**Rules.** Everything in B12 and B13, in bars, with these changes:
- One anchor: the regular session, from 09:30 to 16:00 New York.
- Trend state needs the 16th bar of the session, so it applies from 10:45 New York.
- Outcomes at +4, +8 and +16 bars (20, 40 and 80 minutes) and MFE/MAE over 16 bars are dropped when they would run past the close, under the existing missing-bar rule.
- ATR(14) runs continuously across sessions, as declared in B12.
- H6 (US vs UTC anchor) does not apply.

**Two event sets.**
- (a) **B12:** all events, long and short.
- (b) **B13:** long events whose close is above the session's 09:30 open.

**Tests.** H1-H5 and H7 x 3 horizons x 6 symbols x 2 sets = 216.

**Pass bar:** Bonferroni over every VWAP test so far, 84 + 216 = 300: one-sided p < 0.05 / 300 = 0.000167 (two-sided for H7).

**Gate.** There is no strategy gate in this study.
- A pass on QQQ's H1 in either set, with the same sign on at least 3 of the 5 stocks, earns a written registration proposal for an equity strategy. It does not earn a build.
- Anything less is the finding.

**Reporting.** FINDINGS F30, the full 216-row table, whatever it shows.

## B16. POC-retest event study: hypothesis list (declared 2026-12-31, before computing)

The owner's amendment to P18.2 (called P10.2 in the owner's spec), received after F28-F30. The P18.2 run is closed, so this is a new step, P18.5. The owner chose the four open rules on 2026-12-31: the hold rule, the minimum range length, how ADX applies, and the pass bar.

**Data and outcomes** are as in B12:
- `candles_15m` BTC-USD and ETH-USD, closed bars;
- event bars from 2025-01-01 00:00 to 2026-12-29 23:45 UTC;
- ATR = Wilder ATR(14);
- outcomes d x (close[t+h] / close[t] - 1) at h = 4, 8 and 16 bars, and MFE/MAE over 16 bars in ATR. A horizon is dropped when a bar is missing.

**ADX(14):** Wilder's. +DM and -DM, Wilder-smoothed over 14 bars with TR; DX = 100 x |+DI - -DI| / (+DI + -DI); ADX = Wilder's 14-bar average of DX.

**Consolidation range** for a bar e: the longest window [s, e] that meets all of these:
- at least 16 bars long;
- ADX(14) < 20 on every bar of the window;
- max(high) - min(low) over the window < 3 x ATR(14) at bar e.

**The range at bar t:** among the windows whose end e lies in [t-95, t], the longest one (ties go to the latest end). Its duration is its length in bars.

**Volume profile:**
- Bins are 20 bps wide (0.002 x the range's lowest low), starting from that low.
- Each bar's volume is spread uniformly over [low, high], in proportion to its overlap with each bin. A bar with high = low puts all its volume in its own bin.
- **POC:** the centre of the highest-volume bin. Ties go to the bin nearest the range's midpoint, then to the lower one.
- **Value area:** grown from the POC, one bin at a time on the side with more volume, until it holds 70 % of the volume. Recorded only, not tested.

**Breakout:**
- No setup may be active.
- Take the range at bar t-2. The closes of bars t-1 and t must both be at least 1.0 x their own bar's ATR beyond the same edge.
- Above the high gives d = +1; below the low gives d = -1.
- The range and its POC are then frozen.

**Setup life:** the setup ends at the first of:
- a close beyond the opposite edge of the range;
- 96 bars after bar t.

New breakouts are looked for only when no setup is active.

**Event (POC retest):** after bar t, the first bar whose near extreme (the low for d = +1, the high for d = -1) comes within 0.15 ATR of the POC: d x (near - POC) <= 0.15 x ATR.
- **Type:** as in B12, near_miss / touch / penetration, relative to the POC.
- **Ordinal:** 1 for the first retest. A later retest counts only after a close at least 1.0 ATR beyond the POC in direction d, since the previous retest.

**Recorded per event:**
- the B12 fields: type, ordinal, penetration in ATR, bars since the breakout, pullback/impulse volume ratio, speed, hour, ATR, close;
- range duration (bars);
- breakout impulse: the furthest extreme beyond the edge, in direction d, from bar t-1 to the event bar, in ATR at the event;
- POC, VAH, VAL;
- "POC held": no close on the wrong side of the POC within the 16 bars after the event.

**Tests** for each pair and horizon (3 x 3 x 2 = 18), events de-clustered by h bars as in B12:

| | Hypothesis | Test |
|---|---|---|
| H8 | Continuation after a POC retest > unconditional | Welch-style z, one-sided. The baseline is every bar of an active setup (from bar t+1 to its end), signed by its direction, with its se taken from every h-th bar. This is H1's construction, so "unconditional" means the breakout's own continuation, without waiting for a retest. |
| H9 | POC retest vs VWAP touch | Welch, two-sided: POC events against B12's pooled VWAP events (both anchors, all events, de-clustered by h). |
| H10 | First POC retest > later ones | Welch, one-sided: ordinal 1 against ordinal 2 or more. |

**Pass bar:** Bonferroni over every VWAP-family test, 300 + 18 = 318: p < 0.05 / 318 = 0.000157. H8 and H10 must also have the stated sign.

**Gate:**
- P18.3 opens only if H8 passes on both pairs at one or more horizons. The family would then use the POC anchor only, since VWAP has failed (F28-F30).
- H9 and H10 inform the design only. They cannot open the gate.

**Reporting.** FINDINGS F31, whatever it shows. Tables `poc_events` and `poc_tests` in forge.db.

## B17. POC-retest event study on Nasdaq: declared 2026-12-31, before computing

The owner asked for B16 on the Nasdaq bars after F31.

**Data:** B14's bars as stored:
- stocks.db `eq_bars_5m` for QQQ, AAPL, GOOGL, MSFT, NVDA and AMZN;
- 5-minute SIP bars, regular hours, split-adjusted;
- event bars from 2016-01-04 to 2026-12-29.

**Rules:** B16 unchanged, in bars, with these session rules (my reading, declared now):
- **Ranges** never span the overnight gap, because windows already break at a missing bar. The range for a breakout must end in the breakout's own session.
- **Setups** end at the session close. Nothing carries overnight.
- **ATR(14) and ADX(14)** run continuously across sessions, as ATR did in B14.
- **Outcomes** that would run past the close are dropped (the missing-bar rule).

**Tests:** H8-H10 x 3 horizons x 6 symbols = 54.
- H9 compares against the symbol's B14 "all" VWAP events, de-clustered by h.

**Pass bar:** Bonferroni over the whole family, 318 + 54 = 372: p < 0.05 / 372 = 0.000134. H8 and H10 must also have the stated sign; H9 is two-sided.

**Gate:** as in B14. If QQQ's H8 passes, and at least 3 of the 5 stocks show H8 with the same sign, that earns a written registration proposal. It does not earn a build.

**Reporting:** FINDINGS F32, whatever it shows. Table `poc_tests_nasdaq` in forge.db.

## B19. Historical POC stack: declared 2026-12-31, before computing

The owner's amendment to P18.2 (their P10.2), after F31 and F32. It is registered as P18.7 and runs on the B16 ledger's data and rules. Everything not listed here is as in B16.

**Data:**
- `candles_15m`, BTC-USD and ETH-USD;
- event bars from 2025-01-01 00:00 to 2026-12-29 23:45 UTC;
- consolidations from the first stored bar on.

**Completed consolidations:**
- A consolidation completes at bar e when B16's range rule gives a window of at least 16 bars ending at e (L[e] >= 16), and bar e+1 does not extend the same window (L[e+1] != L[e] + 1).
- It is [e - L[e] + 1, e], kept only if it starts after the previous kept consolidation ended, so kept ranges never overlap.
- For each kept range:
  - its POC: B16's fixed-range profile, 20 bps bins;
  - its range volume: the sum of the bars' volume;
  - its end bar e.

**Level set at bar t:** the POCs of the last 12 consolidations whose completion was known before t, that is e + 1 <= t - 1.

**Event (a POC touch):**
- **Arming:** for each stored POC P, separately. It arms once a close lies at least 1.0 ATR(14) from P, after the completion bar.
- **Touch:** an armed P is touched at bar t when the bar comes within 0.15 ATR of P: low <= P + 0.15 ATR and high >= P - 0.15 ATR.
- **Direction:** d = +1 if the previous close was above P (a support retest), -1 if below.
- **After a touch:** that P disarms, and re-arms after a close at least 1 ATR away again.
- **Several POCs touched on one bar:** one event, for the POC nearest the bar's close (ties to the latest).

**Tags on each event:**
- age = t - e, in bars since the POC's range ended;
- recency rank in the set (1 = the latest consolidation);
- volume rank in the set by range volume (1 = highest);
- touch ordinal for that POC.

**Outcomes:**
- d x (close[t+h] / close[t] - 1) at h = 4, 8 and 16 bars. A horizon is dropped when a bar is missing.
- Excess = outcome - d x mu_h, where mu_h is the pair's mean h-bar return over every bar in the window.

**Tests** for each pair and horizon (3 x 3 x 2 = 18), events de-clustered by h bars, as in B12:

| | Hypothesis | Test |
|---|---|---|
| H11a | Retests of older POCs (age > 96 bars) continue | One-sample t, one-sided, excess > 0 |
| H11b | Older POC retests vs retests of the latest POC (recency rank 1) | Welch, two-sided |
| H12 | Higher-volume POCs outperform lower-volume ones | Welch, one-sided: volume rank 1-6 against 7-12 |

**Reading H11:** the owner's H11 ("older POCs continue as well as the latest") holds only if H11a passes and H11b does not. A non-pass of H11b is not evidence that the two are equal.

**Pass bar:** Bonferroni over the whole family, 372 + 18 = 390: p < 0.05 / 390 = 0.000128. H11a and H12 must also have the stated sign.

**Gate:** none of these opens P18.3 by itself. A pass would earn a written registration proposal, not a build.

**Reporting:** FINDINGS F36, the full table, whatever it shows. The rows go into `poc_tests` (H11a, H11b and H12 beside B16's H8-H10; nothing in B16's rows changes) and the events into `poc_stack_events`.

## B20. Historical POC stack on daily ETFs: declared 2026-12-31, before computing

The owner asked for B19 "on nasdaq and others", and chose the ten ETFs on daily bars when asked. QQQ is the Nasdaq-100 ETF among them.

**Data:** snapshot `etf-2026-10-30`, daily bars for SPY, QQQ, IWM, EFA, EEM, TLT, IEF, GLD, DBC and UUP, each from its first bar to 2026-10-30.

**Rules:** B19's (and B16's range rule), unchanged and counted in trading days:
- a range is at least 16 days;
- ADX(14) < 20 on every day;
- width under 3 ATR(14);
- 20 bps profile bins;
- the last 12 completed, non-overlapping ranges;
- arming at 1 ATR, touching at 0.15 ATR;
- outcomes at +4, +8 and +16 days, as excess over the ETF's signed drift (its mean h-day return over the whole window);
- "older" means more than 96 trading days since the range ended.

Consecutive trading days count as contiguous: weekends and holidays are not gaps.

**Tests:** H11a, H11b and H12 x 3 horizons x 10 ETFs = 90.

**Pass bar:** Bonferroni over the family, 390 + 90 = 480: p < 0.05 / 480 = 0.000104. H11a and H12 must also have the stated sign; H11b is two-sided.

**Reporting:** FINDINGS F37, the full table, whatever it shows. Table `poc_tests_etf`; events in `poc_stack_events_etf`.

## B21. Historical POC stack on Nasdaq 5m: declared 2026-12-31, before computing

**Data:** B14's bars as stored:
- stocks.db `eq_bars_5m` for QQQ, AAPL, GOOGL, MSFT, NVDA and AMZN;
- 5-minute SIP bars, regular hours, split-adjusted;
- event bars from 2016-01-04 to 2026-12-29.

**Rules:** B19's, unchanged and counted in 5-minute bars. With these session readings (mine, declared now):
- **Ranges** never span the overnight gap, because a range window breaks at a missing bar, as in B17.
- **The 12-POC level set** carries across sessions: earlier days' levels are the point of a historical stack.
- **Arming, touching and the previous close** use the bars in order, across the overnight gap.
- **Age** is counted in bars, so "older" (more than 96 bars) is about 1.2 sessions or more.
- **ATR(14) and ADX(14)** run continuously, as in B14.
- **Outcomes** that would run past the close are dropped (the missing-bar rule).
- **Drift** is each symbol's mean h-bar return over the window's bars, with the same rule.

**Tests:** H11a, H11b and H12 x 3 horizons x 6 symbols = 54.

**Pass bar:** Bonferroni over the family, 480 + 54 = 534: p < 0.05 / 534 = 0.0000936. H11a and H12 must also have the stated sign; H11b is two-sided.

**Reporting:** FINDINGS F38, the full table, whatever it shows. Table `poc_tests_nasdaq_stack`; events in `poc_stack_events_nasdaq`.

## B22. Historical POC stack on SOL and XRP 1h: declared 2026-12-31, before computing

**Data:** forge.db `candles`, 1h, SOL-USD and XRP-USD (the newest bar is dropped).
- **Window start:** 30 days after each pair's last zero-ATR bar (B18's amendment for flat placeholder bars): SOL from 2021-07-13, XRP from 2023-07-30.
- **Window end:** event bars to 2026-12-29 23:59 UTC.

**Rules:** B19's, unchanged and counted in 1h bars. "Older" means more than 96 bars, 4 days. A horizon is dropped when a bar is missing.

**Tests:** H11a, H11b and H12 x 3 horizons x 2 pairs = 18.

**Pass bar:** Bonferroni over the family, 534 + 18 = 552: p < 0.05 / 552 = 0.0000906. H11a and H12 must also have the stated sign; H11b is two-sided.

**Reporting:** FINDINGS F39, the full table, whatever it shows. Table `poc_tests_1h_stack`; events in `poc_stack_events_1h`.

## B23. Historical POC stack on BTC and ETH 1h: declared 2026-12-31, before computing

B22's rules exactly, applied to BTC-USD and ETH-USD:
- forge.db `candles`, 1h; the newest bar is dropped;
- the window starts 30 days after the last zero-ATR bar, or at the first bar if there is none;
- event bars end 2026-12-29 23:59 UTC;
- "older" means more than 96 bars.

The 2025-2026 part overlaps F36's 15m data, so this is not independent of F36.

**Tests:** H11a, H11b and H12 x 3 horizons x 2 pairs = 18.

**Pass bar:** Bonferroni over the family, 552 + 18 = 570: p < 0.05 / 570 = 0.0000877. H11a and H12 must also have the stated sign; H11b is two-sided.

**Reporting:** FINDINGS F40, the full table, whatever it shows. Table `poc_tests_1h_stack_btceth`; events in `poc_stack_events_1h_btceth`.

## B18. Liquidity-sweep reversal (Phase 19): declared 2026-12-31, before computing

### P19.0 Sweep diagnostic (runs now)

**Trades:**
- #3214 (smrt_v41, ETH-USD 1h) and #4027 (core, BTC-USD 1h): the engine on their pinned windows, IS then OOS (the same runs that reproduce their candidates rows), plus their paper forward trades (health.forward_trades).
- A **stop-out** is a closed trade with exit reason "stop".

**Measures for each stop-out**, on the strategy's own 1h bars and engine ATR(atr_len):
- **Holding time:** H = exit bar open - entry bar open, with a floor of 1 bar.
- **Return to entry:** within k x H (k = 1, 2, 4) after the stop bar (the stop bar itself is excluded), did any bar's high reach the entry price (low, for a short)?
- **Stop-bar type**, against X = the extreme of the 20 bars before the stop bar (the lowest low for a long, the highest high for a short), with depth measured in ATR at the bar before:
  - **no_break:** the stop bar did not go beyond X; the stop sat inside the swing.
  - **sweep:** beyond X by more than 0 and less than 0.3 ATR, and the close is back inside X.
  - **deep_wick:** beyond X by at least 0.3 ATR, and the close is back inside X.
  - **body_close:** the close is beyond X (a full-body close beyond).
- **Reported:** the share of stop-outs in each type, per strategy and window.

**The declared variant (one trial per strategy):**
- **Stop:** for a long, the lowest low of the 20 bars up to and including the signal bar, minus 0.5 x ATR at the signal bar; mirrored for a short.
- **Floor:** if that level is less than 0.5 ATR from the entry fill, or on the wrong side of it, the stop distance is 0.5 ATR.
- **Target:** rr_ratio x the new stop distance, as the engine's rule.
- **Sizing:** risk sizing uses the new distance (the same 1 % risk).
- **Unchanged:** everything else, including the entry signals.
- **Run on:** IS, OOS and the paper forward trades (paper.simulate on the same alerts).

**Recording:**
- Each variant is inserted as a candidates row: filter_of = its parent, the same pinned windows, and cfg key `swing_stop`. A2 then counts it in its family's N.
- It is not registered in lineage, and it is not a forward test.
- No verdict is drawn. Using the variant would need its own registration and the adversary, thresholds unchanged.

**Outputs:**
- FINDINGS F33, whatever it shows.
- Table `sweep_diag`, shown on the forward-trade autopsy panel.

**Unchanged:** the forward tests (#3214, #4027, #5833), their parameters and their clocks.

### P19.1 Event ledger: hypotheses (the owner's list, written before computing; not yet run)

**Instruments:**
- crypto 1h: the four pairs;
- 15m BTC-USD and ETH-USD (`candles_15m`);
- daily: the research ten ETFs from snapshot `etf-2026-10-30`.

**Sweep event (long):**
- low < min(low of the prior N bars) - 0.1 ATR(14), and close > that prior low, with N in {20, 50};
- mirrored for highs (short).

**Sub-type equal-lows:** two of the prior N lows lie within 0.2 ATR of each other, at the swept level.

**Recorded per event:**
- depth (ATR);
- bar range / ATR (speed);
- HTF trend state: for 1h and 15m, the daily close vs its 50-day SMA (last completed day); for daily bars, the 200-day SMA;
- bars since the level formed;
- outcomes: MFE/MAE and return at +4, +8 and +16 bars;
- structure shift: a close above the most recent lower high (mirrored) within 4 bars.

**Hypotheses** (one-sided in the stated direction unless noted):

| | Hypothesis |
|---|---|
| H1 | Post-sweep return in the reversal direction > unconditional |
| H2 | Sweeps aligned with the HTF trend > counter-trend |
| H3 | Events with a structure shift within 4 bars > those without |
| H4 | Equal-lows sweeps > single-swing sweeps |
| H5 | Shallow fast sweeps (depth < 0.5 ATR, range > 1.5 ATR) > deep slow ones |
| H6 | CRT weekly, daily bars: a Tuesday sweep of Monday's low that closes back inside -> Wed-Thu return toward Monday's high > unconditional, per pair / ETF |
| H7 | The close-back-inside rule separates sweeps from breakouts: the forward return of close-inside events vs full-body-beyond events |

**Still to be declared** before P19.1 computes:
- the exact test list (instrument x N x horizon x hypothesis) and its Bonferroni count;
- "unconditional" for H1;
- the "lower high" definition for H3;
- the H6 measure;
- whether the 372 Phase 18 tests count (they are a different family, so I would say not).

**P19.1 declarations** (2026-12-31, before computing; the owner said "use your recommendations"):

**Series** (16 of them):
- crypto 1h: BTC-USD, ETH-USD, SOL-USD, XRP-USD, each from its first stored bar;
- 15m: BTC-USD and ETH-USD, event bars from 2025-01-01;
- daily: the research ten (SPY, QQQ, IWM, EFA, EEM, TLT, IEF, GLD, DBC, UUP) from snapshot `etf-2026-10-30`.

Crypto event bars end 2026-12-29 23:59 UTC; the ETFs end at the snapshot's end (2026-10-30).

**ATR:** Wilder ATR(14) at the bar before the event, i-1.

**Sweep event**, for a long at bar i (mirrored for a short, with highs):
- L = the lowest low of bars i-N .. i-1;
- low[i] <= L - 0.1 x ATR, and close[i] > L;
- a bar that sweeps both sides is dropped.

**Recorded per event:**
- d = +1 for a low sweep (the reversal direction);
- depth = (L - low) / ATR; speed = (high - low) / ATR;
- level age = i minus the bar of L (the latest bar, on ties);
- equal-lows: another bar at least 3 bars from L's bar, inside the window, with a low within 0.2 ATR above L.

**HTF trend:**
- 1h and 15m: the last completed UTC day's close against its 50-day SMA, from the series' own bars;
- daily: the previous close against the 200-day SMA.
- Aligned means d = +1 in an uptrend, or d = -1 in a downtrend. Events with no SMA yet are left out of H2.

**Outcomes:**
- d x (close[i+h] / close[i] - 1) at h = 4, 8 and 16 bars, and MFE/MAE over 16 bars in ATR.
- For crypto, a horizon is dropped if a bar is missing. For ETFs, bars are trading days.

**Structure shift (H3):**
- The reference is the most recent pivot high before i: a bar j <= i-2 whose high exceeds the highs of j-1 and j+1.
- A shift is a close above that high within bars i+1 .. i+4. Mirrored with a pivot low for a short.
- Both groups in H3 measure returns from close[i+4], the moment the shift is known, so the 4-bar window cannot leak into the outcome.

**De-clustering:** in time order per test sample, an event is kept only if no kept event lies within the previous h bars.

**Tests,** for each series x N in {20, 50} x h in {4, 8, 16}, 16 x 2 x 3 = 96 per hypothesis:

| | Test |
|---|---|
| H1 | One-sample t, one-sided, on the excess d x (ret_h - mu_h). mu_h is the series' mean h-bar return over every bar in its window, so "unconditional" means the plain drift, signed like the event. |
| H2 | Welch, one-sided: HTF-aligned > counter-trend. |
| H3 | Welch, one-sided: shift > no shift, returns from i+4. |
| H4 | Welch, one-sided: equal-lows > single-swing. |
| H5 | Welch, one-sided: shallow-fast (depth < 0.5 and range > 1.5 ATR) > deep-slow (depth >= 0.5 and range <= 1.5 ATR). Other events are left out. |
| H7 | Welch, **two-sided**: sweeps (close back inside) vs breakouts (low <= L - 0.1 ATR and close <= L), both signed d = +1 for low sides. Breakouts are measured in the reversal direction, the mirror for highs. |

**H6 (CRT weekly),** for each of 14 series: the 10 ETFs, plus the four crypto pairs as UTC daily bars built from complete 24-bar 1h days.
- **Event:** in a week with Monday, Tuesday and Thursday bars, Tuesday's low is below Monday's low and Tuesday closes inside Monday's range.
- **Outcome:** Tuesday close to Thursday close.
- **Test:** Welch, one-sided, against every such week's Tuesday-to-Thursday return.

**Data amendment** (2026-12-31, found while rehearsing and before any result was seen):
- Bars with ATR = 0 are skipped.
- Each crypto 1h series' window starts 30 days after its last zero-ATR bar.
- **Why:** XRP-USD's 2021-06 to 2023-06 history is 17,984 flat placeholder bars, from Coinbase's suspension of XRP. SOL-USD had 56 flat bars at listing.
- **New window starts:** XRP 2023-07-30 and SOL 2021-07-13. The same rule applies to H6's daily bars.

**Family size:** 6 x 96 + 14 = 590 tests.
- **Pass bar:** p < 0.05 / 590 = 0.0000847. H1-H6 must also have the stated sign.
- Phase 18's 372 tests are not counted: they are a different family (VWAP and POC anchors).

**Gate (P19.2):** H1 passes on at least 2 distinct symbols (BTC at 1h and BTC at 15m count as one) at one or more horizon, for either N.

**Reporting:** FINDINGS F34 with the full table. Tables `sweep_events` and `sweep_tests`.

**P19.2 gate:** as in V2_PROMPT 8o.

## B25. Scout proposal: Nasdaq-100 opening range breakout with first-candle direction and volume filter (proposed 2026-12-31, parked; not approved, not queued)

**Status:** proposed by the weekly scout (P20.3) on 2026-12-31. Not approved and not queued. Its text is the scout's reading of the source, not a checked claim.

**Source:** QuantConnect forum: Ludwig J Marx, 'Opening range breakout on Nasdaq-100 futures: pre-registered, replicated with real orders, failed out of sample', Not shown on the page as fetched; data run through November 2026: <https://www.quantconnect.com/forum/discussion/21814/opening-range-breakout-on-nasdaq-100-futures-pre-registered-replicated-with-real-orders-failed-out-of-sample>

**What the source states:** Rule: direction comes from QQQ's first 5-minute candle (no trade if flat). Trade only if opening volume (9:31-9:34 bars) is at least its prior 14-session average. Enter by stop order at the opening range high (long) or low (short), valid to 11:30. Stop at the opposite side of the range; exit 15:55 ET. Risk 1% of equity, notional capped at 4x. Development period 2020 to November 2026 on MNQ with real orders (platform order simulation or live is not clear from the fetched text): 16.8% a year, Sharpe 0.63, 649 trades. Test period 2015-2019 on NQ, opened once: -4.0% a year, Sharpe -0.33, 426 trades, failing all three pre-registered conditions. 51 variants were counted; the deflated Sharpe of 0.83 missed the 0.95 hurdle. Ten best trades gave 66% of profit, and the median trade is a full 1R loss.

**What it leaves unstated:** Commission and slippage are not itemized, though results are described as after costs (slippage 0.16R with minute data, 0.04R with second data). Transfer from futures to QQQ shares is not established. The holdout predates the development sample, so it is not a forward test. The handling of a bar that touches both entry and stop would need defining for 5m data. Results changed sign or size with the volume source and fill resolution.

**Edge class:** other. **Duplicate of:** none.

**Data required:** QQQ 5-minute regular-hours bars with volume; Finer bars (1-minute or 1-second) for realistic stop fills; NQ/MNQ futures bars for an exact replication; Cost and slippage assumptions. **On hand:** partly.

**Grade:** Testability high: the rule is nearly complete and a QQQ share version can be approximated on 5m SIP bars from 2016. Credibility of the edge is low: the source itself reports a failed out-of-sample test and concentrated profits.

## Tracker screens (P9.4): declared thresholds

Display only: these choose names for the Tracker panel, never trades. Thresholds
are fixed here and shown on screen; a change is a dated line in DECISION_LOG.

| screen | rule | cap |
|---|---|---|
| momentum | top decile of the S&P 100 by 12-month return / 12-month realised volatility, excluding names in the top 10% by 1-month return | 10 names |
| value_quality | Piotroski F-score >= 7, trailing P/E below its SEC sector median, FCF yield > 0 | 10 names |
| insider_cluster | >= 3 open-market purchases by >= 2 distinct insiders within 30 days, by transaction date | 10 names |

## Declined for this data: day trading (P9.5, 2026-11-29)

Not built. The data here cannot support it honestly:

- **Daily bars only.** Every price in this project is a daily bar; intraday entries, stops and the opening gap cannot be simulated.
- **No usable relative volume.** Alpaca's free feed for live intraday data is IEX only, about 2% of US volume, so "relative volume" from it would measure IEX, not the market.
- **The pattern day trader rule.** Four or more day trades in five business days in a margin account under $25,000 restricts the account (FINRA Rule 4210), so a day-trading window would mostly describe trades the owner could not take.

For reference only, the criteria commonly cited for day-trading candidates: an opening gap of at least 4% on a catalyst; relative volume at least 2x; float under 100 million shares, or a mega-cap; price between $5 and $100; daily ATR at least 1.5% of price; average daily volume at least 1 million shares. None of these is tested here.

## Trade windows (P9.5): declared rules

The POSITION and SWING rules, floors, ranking, near-miss and arrow definitions are fixed in `app/trade_windows.py`'s docstring and V2_PROMPT P9.5, and shown on screen. A change is a dated line in DECISION_LOG.
