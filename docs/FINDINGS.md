# StrategyForge findings

Written results, newest first. Each one says what was run, what the numbers
are, and what they do and do not license. Numbers are reproducible from the
pinned windows on each candidate (P2.1).

---

## F41. QQQ opening-range breakout on 5-minute bars (Phase 21, B25): FAIL, both pass conditions missed

*(2026-12-31. Registered as V2_PROMPT 8q and approved as written before any return was computed. Run once at commit `baf3f36`: `orb_qqq.py --run`, result `data/reports/p21_orb_qqq.json`, bars sha256 `f9f05462…dab23` (215,398 rows). Source: the 2026-12-31 scout run, QuantConnect forum, an NQ-futures rule whose own pre-registered out-of-sample test failed.)*

**What was tested.**
- **One rule:**
  - **Direction:** the 09:30 bar's direction.
  - **Volume filter:** that bar's volume at least its 14-session mean.
  - **Entry:** a stop order at its high or low, live until 11:30.
  - **Stop:** the other side of that bar.
  - **Exit:** at 15:55.
  - **Size:** 1 % risk, notional capped at 4x.
- **Costs:** 2 bp per stop fill, 1 bp at the time exit.
- **Window:** QQQ, 2016-01-04 to 2026-12-29: 2,763 sessions. The 23 early-close days were skipped, and no session was missing a bar.
- **Trades:** 979 (502 long, 477 short), above the 300 minimum.
- **Pass (both required):** PSR vs 0 >= 0.95 on daily returns, and a positive mean in 2016-2019. N = 1 in a new family.

**Result: FAIL on both conditions.**
- **Condition 1:** PSR 0.671 (daily Sharpe 0.008, about 0.13 a year). The bar is 0.95.
- **Condition 2:** the mean in 2016-2019 is -1.4 bp a day.

**Information only:**
- **Return:** total +9.4 % over 11 years (about 0.8 % a year). Holding QQQ made +516 % (about 18 % a year). PSR of the excess over holding: 0.028.
- **By half:** 2016-2019 PSR 0.33; 2020-2026 PSR 0.79, a mean of +2.2 bp a day. The rule is best in the author's own development years, and even there it is short of the bar.
- **Doubled costs:** PSR 0.096.
- **Longs only:** PSR 0.73; **shorts only:** PSR 0.50.
- **Trade shape:** 66 % of trades were stopped out, and the median trade is -1.08 R. The 10 best trades sum to 3.2 times the total profit, so without them the rule loses money.

**What it means.**
- On QQQ shares, the opening-range breakout the source described earns about nothing after modest costs, and it loses in 2016-2019, as the author's own 2015-2019 futures holdout did.
- The positive 2020-2026 half is the author's tuning period, and it does not reach the bar either.
- The profit depends on a handful of large days, which is the source's own warning (there, the 10 best trades made 66 % of profit).

**Consequence.**
- No forward registration is earned.
- The opening-range family closes at 1 test. Any variant is a new registration counted against it: another range length, volume rule, exit time or instrument, or the futures themselves.
- B25 is done.

---

## F40. Historical POC stack on BTC and ETH 1h (P18.11): 0 of 18 pass; older POCs come out slightly negative

*(2026-12-31, the owner's request after F39. Declared in RESEARCH_BACKLOG B23 before computing. `poc_stack_1h.py --run --reg P18.11`; tables `poc_tests_1h_stack_btceth` and `poc_stack_events_1h_btceth`.)*

**What was tested.**
- **Rules:** B19's POC-stack rules on 1h bars.
- **Window:** BTC-USD and ETH-USD from their first stored bar (2021-05-05) to 2026-12-29. Neither has flat bars.
- **Touches:** BTC 3,453, ETH 2,831.
- **Not independent of F36:** 2025-2026 is the same price history as F36's 15m study, at a coarser bar.
- **Pass bar:** p < 0.05 / 570, counting the whole family.

**Result.** 0 of 18 pass.
- **H11a (older POCs continue):** 6 of 6 rows are negative.
  - BTC: -3.1 / -7.0 / -4.9 bp at +4 / +8 / +16 bars.
  - ETH: -6.5 / -11.2 / -3.0 bp.
- **Smallest p:** ETH-USD H12 at +4 bars, p 0.059. That is about 669 times the bar, and the same row at +16 has the wrong sign.
- **H11b:** nothing near the bar.

**What it means.** At 1h over 5.6 years, a touch of a past POC on BTC or ETH is followed by slightly less than the drift, not more. This matches F31's crypto pattern: returns to a POC tend to precede failure, not continuation.

**Consequence.**
- No proposal is earned.
- The VWAP/POC family closes at 570 tests with no pass. Reopening it needs a written case and a new registration, with all 570 counted.

| hyp | pair | h | n1 | n2 | mean1 (bp) | mean2 (bp) | statistic | p | pass |
|---|---|---|---|---|---|---|---|---|---|
| H11a | BTC | 4 | 1881 | – | -3.10 | – | -1.148 | 0.875 | fail |
| H11a | BTC | 8 | 1389 | – | -7.02 | – | -1.588 | 0.944 | fail |
| H11a | BTC | 16 | 944 | – | -4.91 | – | -0.654 | 0.743 | fail |
| H11a | ETH | 4 | 1633 | – | -6.53 | – | -1.712 | 0.956 | fail |
| H11a | ETH | 8 | 1224 | – | -11.15 | – | -1.815 | 0.965 | fail |
| H11a | ETH | 16 | 869 | – | -2.95 | – | -0.289 | 0.614 | fail |
| H11b | BTC | 4 | 1881 | 685 | -3.10 | -4.05 | +0.190 | 0.849 | fail |
| H11b | BTC | 8 | 1389 | 535 | -7.02 | +2.05 | -1.150 | 0.251 | fail |
| H11b | BTC | 16 | 944 | 388 | -4.91 | -3.27 | -0.131 | 0.895 | fail |
| H11b | ETH | 4 | 1633 | 672 | -6.53 | -2.72 | -0.522 | 0.602 | fail |
| H11b | ETH | 8 | 1224 | 540 | -11.15 | -9.01 | -0.191 | 0.848 | fail |
| H11b | ETH | 16 | 869 | 396 | -2.95 | -5.43 | +0.133 | 0.894 | fail |
| H12 | BTC | 4 | 1341 | 1103 | -3.57 | -3.44 | -0.029 | 0.512 | fail |
| H12 | BTC | 8 | 998 | 822 | -5.27 | -3.92 | -0.176 | 0.57 | fail |
| H12 | BTC | 16 | 685 | 574 | -1.80 | -8.88 | +0.568 | 0.285 | fail |
| H12 | ETH | 4 | 1271 | 879 | -2.28 | -12.31 | +1.566 | 0.0587 | fail |
| H12 | ETH | 8 | 987 | 649 | -7.53 | -16.65 | +0.867 | 0.193 | fail |
| H12 | ETH | 16 | 716 | 455 | -13.01 | -0.52 | -0.711 | 0.761 | fail |

## F39. Historical POC stack on SOL and XRP 1h (P18.10): 0 of 18 pass

*(2026-12-31, the owner's request after F38. Declared in RESEARCH_BACKLOG B22 before computing. `poc_stack_1h.py --run`; tables `poc_tests_1h_stack` and `poc_stack_events_1h`.)*

**What was tested.**
- **Rules:** B19's POC-stack rules on 1h bars.
- **Windows:** SOL from 2021-07-13 and XRP from 2023-07-30, after their flat placeholder bars, to 2026-12-29.
- **Touches:** SOL 2,901, XRP 2,226.
- **Pass bar:** p < 0.05 / 552, counting the whole family.

**Result.** 0 of 18 pass.
- **Smallest p:** XRP-USD H12 at +8 bars, p 0.013 (high-volume POCs +15.32 bp against -14.51 bp). That is about 141 times the bar, and the same row on SOL is not significant.
- **H11a (older POCs continue):** 4 of 6 rows are positive. SOL is +4.7 to +7.0 bp (p 0.17-0.30), and XRP is mixed.
- **H11b:** nothing near the bar.

**Consequence.**
- No proposal is earned.
- The VWAP/POC family closes at 552 tests with no pass. Reopening it needs a written case and a new registration, with all 552 counted.

| hyp | pair | h | n1 | n2 | mean1 (bp) | mean2 (bp) | statistic | p | pass |
|---|---|---|---|---|---|---|---|---|---|
| H11a | SOL | 4 | 1666 | – | +4.65 | – | +0.950 | 0.171 | fail |
| H11a | SOL | 8 | 1251 | – | +5.87 | – | +0.794 | 0.214 | fail |
| H11a | SOL | 16 | 862 | – | +7.00 | – | +0.537 | 0.296 | fail |
| H11a | XRP | 4 | 1277 | – | -0.83 | – | -0.183 | 0.572 | fail |
| H11a | XRP | 8 | 926 | – | +3.20 | – | +0.426 | 0.335 | fail |
| H11a | XRP | 16 | 628 | – | -7.65 | – | -0.645 | 0.74 | fail |
| H11b | SOL | 4 | 1666 | 528 | +4.65 | +1.88 | +0.294 | 0.769 | fail |
| H11b | SOL | 8 | 1251 | 422 | +5.87 | +10.10 | -0.281 | 0.779 | fail |
| H11b | SOL | 16 | 862 | 307 | +7.00 | +17.96 | -0.429 | 0.668 | fail |
| H11b | XRP | 4 | 1277 | 346 | -0.83 | -0.44 | -0.042 | 0.966 | fail |
| H11b | XRP | 8 | 926 | 275 | +3.20 | -13.53 | +1.134 | 0.257 | fail |
| H11b | XRP | 16 | 628 | 207 | -7.65 | -25.72 | +0.815 | 0.416 | fail |
| H12 | SOL | 4 | 1163 | 955 | +9.49 | -0.08 | +1.082 | 0.14 | fail |
| H12 | SOL | 8 | 871 | 729 | +13.00 | +8.01 | +0.373 | 0.354 | fail |
| H12 | SOL | 16 | 613 | 499 | +17.97 | -0.27 | +0.783 | 0.217 | fail |
| H12 | XRP | 4 | 868 | 715 | +2.27 | -3.10 | +0.662 | 0.254 | fail |
| H12 | XRP | 8 | 627 | 546 | +15.32 | -14.51 | +2.237 | 0.0127 | fail |
| H12 | XRP | 16 | 451 | 361 | +5.10 | -23.73 | +1.371 | 0.0854 | fail |

## F38. Historical POC stack on Nasdaq 5m (P18.9): 0 of 54 pass; touches of past POCs are followed by the drift

*(2026-12-31, the owner's request after F37. Declared in RESEARCH_BACKLOG B21 before computing. `poc_stack_nasdaq.py --run`; tables `poc_tests_nasdaq_stack` and `poc_stack_events_nasdaq`.)*

**What was tested.**
- **Data:** QQQ, AAPL, GOOGL, MSFT, NVDA and AMZN, 5-minute SIP bars, regular hours, 2016-2026.
- **Rules:** B19's POC-stack rules, unchanged in bars.
  - Ranges stay inside a session.
  - The 12-POC level set carries across sessions.
  - Outcomes past the close are dropped.
- **Touches:** 85,725 in all, 13,549-15,441 per symbol, about three quarters of them on POCs older than 96 bars.
- **Measure:** outcomes are the excess over each symbol's signed drift.
- **Pass bar:** p < 0.05 / 534, counting the whole family.

**Result.** 0 of 54 pass.
- **Smallest p:** QQQ H11a at +8 bars, p 0.029 (+0.95 bp). That is about 305 times the bar.
- **Chance check:** 3 of 54 tests are under p = 0.05, about the 2.7 that chance gives.
- **H11a (older POCs continue):** 11 of 18 rows are positive.
- **H12 (high-volume > low-volume):** 9 of 18 rows are positive.
- **H11b (older vs latest):** nothing near the bar.
- **Effect sizes:** a few basis points either way, below the cost of a round trip in these names.

**What it means.** Across crypto (F36), daily ETFs (F37) and now Nasdaq's ETF and five largest stocks, a touch of a past consolidation's POC is followed by about the normal drift. Neither the level's age nor its range volume helps.

**Consequence.**
- No proposal is earned.
- The VWAP/POC family closes at 534 tests with no pass. Reopening it needs a written case and a new registration, with all 534 counted.

| hyp | symbol | h | n1 | n2 | mean1 (bp) | mean2 (bp) | statistic | p | pass |
|---|---|---|---|---|---|---|---|---|---|
| H11a | AAPL | 4 | 6770 | – | -0.06 | – | -0.146 | 0.558 | fail |
| H11a | AAPL | 8 | 4879 | – | +0.57 | – | +0.871 | 0.192 | fail |
| H11a | AAPL | 16 | 3152 | – | -0.80 | – | -0.739 | 0.77 | fail |
| H11a | AMZN | 4 | 7157 | – | +0.01 | – | +0.023 | 0.491 | fail |
| H11a | AMZN | 8 | 5153 | – | -0.86 | – | -1.150 | 0.875 | fail |
| H11a | AMZN | 16 | 3400 | – | -1.82 | – | -1.470 | 0.929 | fail |
| H11a | GOOGL | 4 | 7878 | – | +0.40 | – | +1.008 | 0.157 | fail |
| H11a | GOOGL | 8 | 5592 | – | +0.77 | – | +1.204 | 0.114 | fail |
| H11a | GOOGL | 16 | 3587 | – | +0.14 | – | +0.127 | 0.45 | fail |
| H11a | MSFT | 4 | 7627 | – | -0.03 | – | -0.067 | 0.527 | fail |
| H11a | MSFT | 8 | 5490 | – | +0.42 | – | +0.693 | 0.244 | fail |
| H11a | MSFT | 16 | 3533 | – | +0.97 | – | +0.939 | 0.174 | fail |
| H11a | NVDA | 4 | 7226 | – | -0.62 | – | -0.887 | 0.812 | fail |
| H11a | NVDA | 8 | 5191 | – | +0.73 | – | +0.664 | 0.253 | fail |
| H11a | NVDA | 16 | 3377 | – | -0.51 | – | -0.270 | 0.607 | fail |
| H11a | QQQ | 4 | 7241 | – | +0.34 | – | +1.129 | 0.13 | fail |
| H11a | QQQ | 8 | 5183 | – | +0.95 | – | +1.903 | 0.0285 | fail |
| H11a | QQQ | 16 | 3340 | – | +0.81 | – | +0.951 | 0.171 | fail |
| H11b | AAPL | 4 | 6770 | 2611 | -0.06 | +0.93 | -1.363 | 0.173 | fail |
| H11b | AAPL | 8 | 4879 | 1941 | +0.57 | +2.05 | -1.249 | 0.212 | fail |
| H11b | AAPL | 16 | 3152 | 1322 | -0.80 | +1.98 | -1.418 | 0.156 | fail |
| H11b | AMZN | 4 | 7157 | 2353 | +0.01 | -0.12 | +0.136 | 0.892 | fail |
| H11b | AMZN | 8 | 5153 | 1814 | -0.86 | -0.45 | -0.289 | 0.772 | fail |
| H11b | AMZN | 16 | 3400 | 1228 | -1.82 | +0.76 | -1.085 | 0.278 | fail |
| H11b | GOOGL | 4 | 7878 | 2467 | +0.40 | -0.00 | +0.502 | 0.615 | fail |
| H11b | GOOGL | 8 | 5592 | 1838 | +0.77 | -0.72 | +1.144 | 0.253 | fail |
| H11b | GOOGL | 16 | 3587 | 1237 | +0.14 | -0.02 | +0.077 | 0.938 | fail |
| H11b | MSFT | 4 | 7627 | 2586 | -0.03 | +0.58 | -0.741 | 0.459 | fail |
| H11b | MSFT | 8 | 5490 | 1931 | +0.42 | +0.95 | -0.461 | 0.645 | fail |
| H11b | MSFT | 16 | 3533 | 1291 | +0.97 | +2.21 | -0.651 | 0.515 | fail |
| H11b | NVDA | 4 | 7226 | 2473 | -0.62 | -0.66 | +0.036 | 0.971 | fail |
| H11b | NVDA | 8 | 5191 | 1844 | +0.73 | -3.21 | +1.926 | 0.0541 | fail |
| H11b | NVDA | 16 | 3377 | 1217 | -0.51 | -0.93 | +0.122 | 0.903 | fail |
| H11b | QQQ | 4 | 7241 | 2453 | +0.34 | -0.78 | +1.915 | 0.0556 | fail |
| H11b | QQQ | 8 | 5183 | 1834 | +0.95 | -0.41 | +1.429 | 0.153 | fail |
| H11b | QQQ | 16 | 3340 | 1209 | +0.81 | -1.28 | +1.294 | 0.196 | fail |
| H12 | AAPL | 4 | 4787 | 4464 | +0.07 | +0.46 | -0.569 | 0.715 | fail |
| H12 | AAPL | 8 | 3494 | 3206 | +1.31 | +0.74 | +0.510 | 0.305 | fail |
| H12 | AAPL | 16 | 2311 | 2056 | -0.57 | +0.19 | -0.412 | 0.66 | fail |
| H12 | AMZN | 4 | 4728 | 4629 | +0.31 | -0.46 | +0.947 | 0.172 | fail |
| H12 | AMZN | 8 | 3468 | 3335 | -0.59 | -1.39 | +0.622 | 0.267 | fail |
| H12 | AMZN | 16 | 2311 | 2169 | -0.20 | -2.57 | +1.094 | 0.137 | fail |
| H12 | GOOGL | 4 | 5180 | 5056 | -0.37 | +1.27 | -2.319 | 0.99 | fail |
| H12 | GOOGL | 8 | 3737 | 3584 | -0.14 | +0.96 | -0.985 | 0.838 | fail |
| H12 | GOOGL | 16 | 2459 | 2267 | -0.03 | +0.24 | -0.143 | 0.557 | fail |
| H12 | MSFT | 4 | 4962 | 5079 | -0.04 | +0.23 | -0.388 | 0.651 | fail |
| H12 | MSFT | 8 | 3607 | 3657 | +0.39 | +0.23 | +0.152 | 0.44 | fail |
| H12 | MSFT | 16 | 2375 | 2312 | +2.43 | -0.77 | +1.809 | 0.0352 | fail |
| H12 | NVDA | 4 | 4974 | 4574 | +0.20 | -1.31 | +1.274 | 0.101 | fail |
| H12 | NVDA | 8 | 3605 | 3304 | +0.03 | -0.26 | +0.159 | 0.437 | fail |
| H12 | NVDA | 16 | 2391 | 2097 | +2.55 | -3.07 | +1.769 | 0.0385 | fail |
| H12 | QQQ | 4 | 4742 | 4598 | -0.04 | +0.24 | -0.523 | 0.7 | fail |
| H12 | QQQ | 8 | 3469 | 3274 | +0.57 | +0.75 | -0.209 | 0.583 | fail |
| H12 | QQQ | 16 | 2245 | 2104 | -0.01 | +0.93 | -0.629 | 0.735 | fail |

## F37. Historical POC stack on daily ETFs (P18.8): 0 of 90 pass; older POCs lean slightly positive, but nothing comes near the bar

*(2026-12-31, the owner's request after F36: "run it on nasdaq and others". The owner chose the ten ETFs, daily; QQQ is among them. Declared in RESEARCH_BACKLOG B20 before computing. `poc_stack_etf.py --run`; tables `poc_tests_etf` and `poc_stack_events_etf`.)*

**What was tested.**
- **Data:** the ten research ETFs, daily bars from snapshot etf-2026-10-30, each from its first day (SPY from 1993).
- **Rules:** B19's POC-stack rules, unchanged and counted in trading days.
- **Touches:** 3,691 in all, 218-545 per ETF.
- **Measure:** outcomes are the excess over each ETF's signed drift.
- **Pass bar:** p < 0.05 / 480, counting the whole family.

**Result.** 0 of 90 pass.
- **Smallest p:** SPY H11a at +8 days, p 0.025. That is about 243 times the bar.
- **Chance check:** 4 of 90 tests are under p = 0.05, about the 4.5 that chance gives.
- **H11a (older POC retests continue):** 22 of 30 rows are positive, a lean toward continuation, with SPY the strongest (+61 bp over 8 days, p 0.025).
  - The rows are not independent: the three horizons overlap, and the ETFs move together.
  - None comes within 200 times the bar.
- **H11b (older vs latest)** and **H12 (high-volume vs low-volume):** nothing near the bar. 11 of 30 H12 rows are positive.

**What it means.** On daily ETF bars, as on 15m crypto (F36), touching a past consolidation's POC is followed by about the ETF's normal drift. At most there is a faint, untestable lean for older levels.

**Consequence.**
- No proposal is earned.
- The VWAP/POC family closes at 480 tests with no pass. Reopening it needs a written case and a new registration, with all 480 counted.

| hyp | ETF | h (days) | n1 | n2 | mean1 (bp) | mean2 (bp) | statistic | p | pass |
|---|---|---|---|---|---|---|---|---|---|
| H11a | DBC | 4 | 244 | – | +7.6 | – | +0.468 | 0.32 | fail |
| H11a | DBC | 8 | 167 | – | +14.7 | – | +0.529 | 0.299 | fail |
| H11a | DBC | 16 | 107 | – | +30.1 | – | +0.692 | 0.245 | fail |
| H11a | EEM | 4 | 291 | – | +16.6 | – | +1.001 | 0.159 | fail |
| H11a | EEM | 8 | 200 | – | +7.8 | – | +0.319 | 0.375 | fail |
| H11a | EEM | 16 | 125 | – | +37.6 | – | +0.762 | 0.224 | fail |
| H11a | EFA | 4 | 149 | – | -20.7 | – | -0.803 | 0.788 | fail |
| H11a | EFA | 8 | 114 | – | -21.2 | – | -0.550 | 0.708 | fail |
| H11a | EFA | 16 | 76 | – | -87.6 | – | -1.358 | 0.911 | fail |
| H11a | GLD | 4 | 178 | – | -5.6 | – | -0.408 | 0.658 | fail |
| H11a | GLD | 8 | 130 | – | -21.6 | – | -0.926 | 0.822 | fail |
| H11a | GLD | 16 | 82 | – | +42.1 | – | +1.046 | 0.149 | fail |
| H11a | IEF | 4 | 122 | – | +7.4 | – | +1.022 | 0.154 | fail |
| H11a | IEF | 8 | 90 | – | -4.6 | – | -0.411 | 0.659 | fail |
| H11a | IEF | 16 | 62 | – | +4.5 | – | +0.211 | 0.417 | fail |
| H11a | IWM | 4 | 270 | – | +15.3 | – | +0.665 | 0.253 | fail |
| H11a | IWM | 8 | 177 | – | -13.5 | – | -0.373 | 0.645 | fail |
| H11a | IWM | 16 | 107 | – | -14.1 | – | -0.203 | 0.58 | fail |
| H11a | QQQ | 4 | 135 | – | +17.4 | – | +0.521 | 0.302 | fail |
| H11a | QQQ | 8 | 103 | – | +50.8 | – | +1.086 | 0.14 | fail |
| H11a | QQQ | 16 | 66 | – | +14.9 | – | +0.173 | 0.431 | fail |
| H11a | SPY | 4 | 247 | – | +34.0 | – | +1.695 | 0.0456 | fail |
| H11a | SPY | 8 | 173 | – | +61.4 | – | +1.968 | 0.0253 | fail |
| H11a | SPY | 16 | 106 | – | +20.8 | – | +0.367 | 0.357 | fail |
| H11a | TLT | 4 | 201 | – | +19.3 | – | +1.721 | 0.0434 | fail |
| H11a | TLT | 8 | 149 | – | +15.0 | – | +0.901 | 0.185 | fail |
| H11a | TLT | 16 | 103 | – | +26.6 | – | +0.933 | 0.177 | fail |
| H11a | UUP | 4 | 195 | – | +2.1 | – | +0.277 | 0.391 | fail |
| H11a | UUP | 8 | 148 | – | +14.8 | – | +1.159 | 0.124 | fail |
| H11a | UUP | 16 | 100 | – | +7.3 | – | +0.370 | 0.356 | fail |
| H11b | DBC | 4 | 244 | 69 | +7.6 | +6.1 | +0.056 | 0.956 | fail |
| H11b | DBC | 8 | 167 | 49 | +14.7 | -40.7 | +0.963 | 0.339 | fail |
| H11b | DBC | 16 | 107 | 34 | +30.1 | -30.2 | +0.674 | 0.503 | fail |
| H11b | EEM | 4 | 291 | 79 | +16.6 | +17.4 | -0.023 | 0.982 | fail |
| H11b | EEM | 8 | 200 | 58 | +7.8 | -16.6 | +0.355 | 0.724 | fail |
| H11b | EEM | 16 | 125 | 41 | +37.6 | +118.4 | -0.672 | 0.504 | fail |
| H11b | EFA | 4 | 149 | 73 | -20.7 | +0.8 | -0.638 | 0.524 | fail |
| H11b | EFA | 8 | 114 | 53 | -21.2 | +11.4 | -0.602 | 0.548 | fail |
| H11b | EFA | 16 | 76 | 41 | -87.6 | -89.3 | +0.020 | 0.984 | fail |
| H11b | GLD | 4 | 178 | 60 | -5.6 | -14.6 | +0.284 | 0.777 | fail |
| H11b | GLD | 8 | 130 | 47 | -21.6 | -24.9 | +0.065 | 0.948 | fail |
| H11b | GLD | 16 | 82 | 38 | +42.1 | -31.2 | +0.896 | 0.374 | fail |
| H11b | IEF | 4 | 122 | 66 | +7.4 | +9.9 | -0.231 | 0.818 | fail |
| H11b | IEF | 8 | 90 | 47 | -4.6 | +4.5 | -0.535 | 0.594 | fail |
| H11b | IEF | 16 | 62 | 36 | +4.5 | -18.3 | +0.810 | 0.42 | fail |
| H11b | IWM | 4 | 270 | 85 | +15.3 | -31.1 | +1.328 | 0.186 | fail |
| H11b | IWM | 8 | 177 | 65 | -13.5 | -55.3 | +0.840 | 0.402 | fail |
| H11b | IWM | 16 | 107 | 49 | -14.1 | -38.6 | +0.270 | 0.788 | fail |
| H11b | QQQ | 4 | 135 | 114 | +17.4 | -72.9 | +1.962 | 0.0509 | fail |
| H11b | QQQ | 8 | 103 | 86 | +50.8 | -78.2 | +1.965 | 0.0509 | fail |
| H11b | QQQ | 16 | 66 | 65 | +14.9 | -82.3 | +0.916 | 0.362 | fail |
| H11b | SPY | 4 | 247 | 128 | +34.0 | +7.5 | +0.890 | 0.374 | fail |
| H11b | SPY | 8 | 173 | 94 | +61.4 | +27.7 | +0.812 | 0.418 | fail |
| H11b | SPY | 16 | 106 | 72 | +20.8 | +3.4 | +0.211 | 0.833 | fail |
| H11b | TLT | 4 | 201 | 89 | +19.3 | +0.4 | +0.815 | 0.416 | fail |
| H11b | TLT | 8 | 149 | 62 | +15.0 | +0.9 | +0.374 | 0.709 | fail |
| H11b | TLT | 16 | 103 | 43 | +26.6 | +43.8 | -0.271 | 0.787 | fail |
| H11b | UUP | 4 | 195 | 65 | +2.1 | -2.4 | +0.267 | 0.79 | fail |
| H11b | UUP | 8 | 148 | 50 | +14.8 | +29.3 | -0.455 | 0.651 | fail |
| H11b | UUP | 16 | 100 | 32 | +7.3 | +12.1 | -0.109 | 0.914 | fail |
| H12 | DBC | 4 | 171 | 143 | +0.5 | +15.8 | -0.578 | 0.718 | fail |
| H12 | DBC | 8 | 127 | 90 | -11.3 | +30.3 | -0.914 | 0.819 | fail |
| H12 | DBC | 16 | 82 | 59 | +17.1 | +3.9 | +0.173 | 0.432 | fail |
| H12 | EEM | 4 | 173 | 187 | +26.5 | +18.0 | +0.271 | 0.393 | fail |
| H12 | EEM | 8 | 122 | 128 | +4.2 | +20.1 | -0.327 | 0.628 | fail |
| H12 | EEM | 16 | 83 | 77 | +92.4 | +7.1 | +0.898 | 0.185 | fail |
| H12 | EFA | 4 | 121 | 109 | -21.6 | -18.9 | -0.076 | 0.53 | fail |
| H12 | EFA | 8 | 90 | 83 | -0.2 | -27.1 | +0.483 | 0.315 | fail |
| H12 | EFA | 16 | 64 | 55 | -99.0 | -92.5 | -0.070 | 0.528 | fail |
| H12 | GLD | 4 | 158 | 65 | -18.1 | -4.9 | -0.504 | 0.693 | fail |
| H12 | GLD | 8 | 125 | 43 | -30.4 | -40.1 | +0.223 | 0.412 | fail |
| H12 | GLD | 16 | 82 | 29 | +10.9 | -23.0 | +0.468 | 0.321 | fail |
| H12 | IEF | 4 | 120 | 53 | +10.8 | +3.7 | +0.521 | 0.302 | fail |
| H12 | IEF | 8 | 90 | 38 | +8.9 | -28.4 | +1.757 | 0.0422 | fail |
| H12 | IEF | 16 | 61 | 28 | -5.4 | +0.2 | -0.137 | 0.554 | fail |
| H12 | IWM | 4 | 167 | 199 | +0.2 | +2.1 | -0.053 | 0.521 | fail |
| H12 | IWM | 8 | 110 | 142 | -18.3 | -31.9 | +0.242 | 0.404 | fail |
| H12 | IWM | 16 | 74 | 89 | -65.5 | +6.0 | -0.715 | 0.762 | fail |
| H12 | QQQ | 4 | 164 | 59 | +1.1 | -57.3 | +1.119 | 0.133 | fail |
| H12 | QQQ | 8 | 125 | 42 | +13.2 | -30.7 | +0.642 | 0.261 | fail |
| H12 | QQQ | 16 | 88 | 30 | -42.2 | +83.5 | -0.955 | 0.828 | fail |
| H12 | SPY | 4 | 212 | 144 | +21.5 | +34.8 | -0.426 | 0.665 | fail |
| H12 | SPY | 8 | 155 | 100 | +30.5 | +101.1 | -1.420 | 0.921 | fail |
| H12 | SPY | 16 | 101 | 67 | +23.1 | +34.4 | -0.127 | 0.551 | fail |
| H12 | TLT | 4 | 222 | 52 | +4.4 | +88.6 | -2.507 | 0.993 | fail |
| H12 | TLT | 8 | 161 | 40 | +14.4 | +32.5 | -0.339 | 0.632 | fail |
| H12 | TLT | 16 | 106 | 33 | +28.2 | +29.2 | -0.013 | 0.505 | fail |
| H12 | UUP | 4 | 185 | 60 | -5.9 | +24.7 | -1.829 | 0.965 | fail |
| H12 | UUP | 8 | 141 | 47 | -0.4 | +50.5 | -1.809 | 0.963 | fail |
| H12 | UUP | 16 | 98 | 30 | -17.9 | +53.7 | -1.892 | 0.968 | fail |

## F36. Historical POC stack (P18.7): 0 of 18 pass; older POCs show no continuation, and range volume does not rank them

*(2026-12-31, the owner's amendment to P18.2. Declared in RESEARCH_BACKLOG B19 before computing. `poc_stack.py --run`; rows H11a, H11b and H12 in `poc_tests`, beside F31's H8-H10, which are unchanged; events in `poc_stack_events`.)*

**What was tested.**
- **Data:** 15m BTC-USD and ETH-USD, 2025-01-01 to 2026-12-29.
- **Level set:** the POCs of the last 12 completed, non-overlapping consolidations under B16's range rule. A level enters the set only after its completion bar.
- **Event:** the first touch within 0.15 ATR of a stored POC after price was at least 1 ATR away. One event per bar, for the nearest POC.
- **Tags:** the POC's age and its rank in the set by range volume.
- **Touches:** BTC 5,861 (4,660 on POCs older than 96 bars); ETH 5,482 (4,437 older).
  - The median age was about 450-480 bars, close to five days.
- **Measure:** outcomes are the excess over the signed drift.
- **Pass bar:** p < 0.05 / 390, counting the whole family.

**Result.** 0 of 18 pass.
- **H11a (older POC retests continue):**
  - BTC is +0.3 / +3.0 / +1.4 bp at +4 / +8 / +16 bars. The best p is 0.015 (+8), about 120 times the bar.
  - ETH has the wrong sign at every horizon (-1.9 / -3.9 / -9.3 bp).
- **H11b (older vs latest, two-sided):** no difference (p 0.16-0.996). Since H11a fails, the owner's H11 does not hold. Older and latest POCs alike are followed by about the drift.
- **H12 (high-volume > low-volume POCs):** the best p is 0.046 (ETH +16), about 360 times the bar, and it is not consistent across horizons.

**What it means.** A stack of past POCs gives a touch almost every few hours, and a touch is followed by about what any bar earns. Neither the age of the level nor its range volume sorts the touches into better and worse. This repeats F31 and F32 for single POCs.

**Consequence.**
- No proposal is earned.
- The VWAP/POC family closes at 390 tests with no pass. Reopening it needs a written case and a new registration, with all 390 counted.

| hyp | pair | h | n1 | n2 | mean1 (bp) | mean2 (bp) | statistic | p | pass |
|---|---|---|---|---|---|---|---|---|---|
| H11a | BTC | 4 | 3087 | – | +0.28 | – | +0.323 | 0.373 | fail |
| H11a | BTC | 8 | 2180 | – | +3.03 | – | +2.161 | 0.0154 | fail |
| H11a | BTC | 16 | 1429 | – | +1.41 | – | +0.592 | 0.277 | fail |
| H11a | ETH | 4 | 3051 | – | -1.87 | – | -1.412 | 0.921 | fail |
| H11a | ETH | 8 | 2207 | – | -3.91 | – | -1.862 | 0.969 | fail |
| H11a | ETH | 16 | 1479 | – | -9.25 | – | -2.655 | 0.996 | fail |
| H11b | BTC | 4 | 3087 | 987 | +0.28 | +2.79 | -1.405 | 0.16 | fail |
| H11b | BTC | 8 | 2180 | 730 | +3.03 | +3.02 | +0.005 | 0.996 | fail |
| H11b | BTC | 16 | 1429 | 513 | +1.41 | +4.98 | -0.729 | 0.467 | fail |
| H11b | ETH | 4 | 3051 | 896 | -1.87 | -0.08 | -0.633 | 0.527 | fail |
| H11b | ETH | 8 | 2207 | 708 | -3.91 | +1.29 | -1.121 | 0.263 | fail |
| H11b | ETH | 16 | 1479 | 491 | -9.25 | -8.77 | -0.063 | 0.95 | fail |
| H12 | BTC | 4 | 2245 | 1780 | +0.52 | -0.09 | +0.404 | 0.343 | fail |
| H12 | BTC | 8 | 1640 | 1246 | +2.68 | +1.24 | +0.571 | 0.284 | fail |
| H12 | BTC | 16 | 1082 | 835 | +3.12 | -2.42 | +1.288 | 0.0989 | fail |
| H12 | ETH | 4 | 2203 | 1650 | -1.38 | -1.11 | -0.117 | 0.546 | fail |
| H12 | ETH | 8 | 1638 | 1197 | -2.71 | -3.46 | +0.194 | 0.423 | fail |
| H12 | ETH | 16 | 1102 | 803 | -3.15 | -14.00 | +1.688 | 0.0458 | fail |

## F35. S&P 100 breadth gauge (P7.12): its standalone record, and what it changes in the crash composite

*(2026-12-31, the owner's P7.12 spec; dashboard context, not a test and not a trading rule. `crash_risk.py`, table `breadth_sp100`, refreshed by the daily market-context job. It replaces the proposed death-cross gauge, which was never built.)*

**The series.**
- **Measure:** the share of today's S&P 100 members (101 symbols with both Alphabet classes) closing above their own 200-day SMA, with the share above the 50-day beside it.
- **Eligibility:** a member counts once it has that many closes. A day counts once at least 80 members do.
- **Coverage:** the tracker's Alpaca bars start 2016-01-04, so the series starts **2016-10-17**. It does not cover 2000 or 2008.
- **Survivor bias:** today's members are used for the whole history. Companies that fell out of the index, often after falling, are missing, so past readings are biased upward.
- **Range:** 4.1 % on 2020-03-16 to 99 %.

**Gauge 10:** "Breadth: % above 200-day".
- **Zones:** green above 60 %, yellow 40-60 %, red below 40 %. Points are anchored at 85 % (0 points) and 10 % (100 points). Weight 1x.
- **Also shown:** the % above the 50-day and the 20-session change.
- **Badges:**
  - "narrow rally": SPY within 3 % of its 52-week high while breadth is below 50 %;
  - "washout (< 20%)".
- **Today (2026-12-29):** 63 % above the 200-day (green), 50 % above the 50-day.

**Standalone record.**
- **Entry rules:** a first entry into red (below 40 %), or into a washout (below 20 %), counts after 63 sessions without one.
- **Measures:** SPY's worst fall over the next 12 months (hit at 20 % or more, partial at 10-20 %, false alarm under 10 %), how far SPY already stood below its 12-month high, and SPY's 6-month return.

| entered | breadth | worst fall, next 12 months | class | already down | SPY next 6 months |
|---|---|---|---|---|---|
| red 2018-10-29 | 38.9 % | 16.1 % | partial | 9.7 % | +11.5 % |
| red 2020-02-28 | 31.6 % | 28.3 % | hit | 12.4 % | +18.8 % |
| red 2022-02-23 | 36.4 % | 22.1 % | hit | 11.7 % | -1.2 % |
| red 2023-10-26 | 39.4 % | 8.4 % | false alarm | 9.6 % | +24.5 % |
| red 2025-04-04 | 23.0 % | 8.9 % | false alarm | 17.3 % | +33.7 % |
| washout 2018-12-20 | 18.9 % | 6.6 % | false alarm | 15.4 % | +20.6 % |
| washout 2020-03-11 | 19.4 % | 18.2 % | partial | 18.9 % | +25.2 % |
| washout 2022-06-14 | 19.2 % | 16.7 % | partial | 21.5 % | +8.4 % |

- **Median SPY 6-month return:** +18.8 % after entering red, and +20.6 % after a washout.
- **Red entries:** 2 hits, 1 partial and 2 false alarms in five.
- **Lateness:** every entry came with SPY already 10-17 % below its high. Breadth turns weak during a decline, not well before it.
- **Washouts:** all three came near lows. 2020's came 8 sessions before the bottom, and 2022's four months before the October low.
- **Sample size:** eight episodes in ten survivor-biased years is a description, not evidence of anything.

**The composite with ten gauges.**
- **Rule:** the same as before (7 of the gauges must be published), now 7 of 10. Before 2016-10 nothing changes.
- **Peaks:**
  - 2000-02 bust: 60.3, unchanged;
  - 2008 crisis: 72.5, unchanged;
  - 2020 Covid crash: 63.7 on 2020-03-30 becomes **66.4 on 2020-03-27**;
  - 2022 bear market: 42.3 on 2022-07-13 becomes **46.8 on 2022-10-07**.
- **Alarms above 65:** 2008-10-06 (hit), then 2020-03-23 (false alarm, at the low). Before, the second alarm was 2020-05-11, also a false alarm.
- **Alarms above 50:** as before, plus one new **false alarm on 2023-10-27** (50.1; the next 12 months' worst fall was 8.4 %). 2020-03-06 is still a hit.
- **What it means:** breadth makes the composite louder in real declines (2020, 2022), and once it cried wolf (2023-10).
- **Today:** 26.6, normal.

## F34. Liquidity-sweep event ledger (P19.1): 0 of 590 pass; H1 fails on every series, so the P19.2 gate is shut

*(2026-12-31, Phase 19's P19.1, the owner's spec; the owner's go was "use your recommendations". Every rule was declared in RESEARCH_BACKLOG B18 before computing, including one data amendment made before any result was seen. `sweep_events.py --run`; tables `sweep_events` and `sweep_tests`.)*

**What was tested.**
- **Series:** 16 in all:
  - crypto 1h: BTC, ETH, SOL and XRP (XRP from 2023-07-30, after its flat suspension bars);
  - 15m: BTC and ETH, 2025-2026;
  - daily: the research ten ETFs, from snapshot etf-2026-10-30.
- **Sweep:** a bar that pierces the prior N-bar low (or high) by at least 0.1 ATR and closes back inside, with N = 20 or 50. A **breakout** pierces the same way and closes beyond.
- **Hypotheses:** H1-H7 at +4, +8 and +16 bars, plus H6 (CRT weekly) on 14 daily series.
- **Pass bar:** 590 tests, p < 0.05 / 590.

**Result.** 0 of 590 pass.
- **H1 (post-sweep return in the reversal direction > the signed drift):** 41 of 96 rows are even positive.
  - The smallest H1 p is EFA 1d N=20 at +16: p 0.017.
  - Sweeps are not followed by reversals beyond what drift gives, on any series, timeframe or lookback.
- **Smallest p in the family:** H2 SPY 1d N=50 at +16, p 0.00049. That is HTF-aligned against counter-trend sweeps, on 33 aligned events, and about 6 times the bar.
- **Chance check:** 9 of 590 tests are under p = 0.01, against the 5.9 that chance gives.
- **H6 (CRT weekly):** nothing near the bar. The three smallest are TLT p 0.11; XRP-USD p 0.31; EEM p 0.47.
- **H7 (sweep vs breakout, two-sided):** no separation. The closing rule does not change what follows.

**What it means.**
- On these markets and timeframes, a liquidity sweep (a stop run through a prior extreme that closes back inside) is not followed by a tradable reversal.
- None of the refinements change this: trend alignment, a structure shift, equal lows, shallow-and-fast sweeps, or the weekly Monday/Tuesday pattern.
- This matches F33: most stop-outs of the two forward tests were real moves, not sweeps.

**Consequence.**
- The P19.2 gate needs H1 on at least 2 symbols. It is not met, so `app/strategies/sweep.py` is not built and the CRT family is not built either; no budget is spent.
- Phase 19 closes at 590 + 2 trials (the P19.0 variants). Reopening it needs a written case and a new registration, with all of them counted.

**Events** (sweeps and breakouts, before de-clustering):

| series | tf | sweeps N=20 | breakouts N=20 | sweeps N=50 | breakouts N=50 |
|---|---|---|---|---|---|
| BTC-USD | 1h | 3825 | 4085 | 2225 | 2353 |
| ETH-USD | 1h | 3730 | 4018 | 2162 | 2325 |
| SOL-USD | 1h | 3654 | 4465 | 2117 | 2559 |
| XRP-USD | 1h | 2181 | 2514 | 1248 | 1399 |
| BTC-USD | 15m | 5364 | 6603 | 3214 | 3773 |
| ETH-USD | 15m | 5126 | 5733 | 2960 | 3173 |
| DBC | 1d | 327 | 843 | 214 | 564 |
| EEM | 1d | 350 | 971 | 250 | 644 |
| EFA | 1d | 359 | 1057 | 249 | 711 |
| GLD | 1d | 311 | 866 | 196 | 543 |
| IEF | 1d | 379 | 942 | 224 | 588 |
| IWM | 1d | 568 | 1010 | 366 | 642 |
| QQQ | 1d | 635 | 1170 | 453 | 829 |
| SPY | 1d | 780 | 1385 | 548 | 973 |
| TLT | 1d | 409 | 911 | 252 | 541 |
| UUP | 1d | 259 | 779 | 156 | 474 |

| hyp | series | tf | N | h | n1 | n2 | mean1 (bp) | mean2 (bp) | statistic | p | pass |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H1 | BTC-USD | 15m | 20 | 4 | 4043 | – | -1.1 | – | -1.285 | 0.901 | fail |
| H1 | BTC-USD | 15m | 20 | 8 | 3222 | – | -1.2 | – | -0.922 | 0.822 | fail |
| H1 | BTC-USD | 15m | 20 | 16 | 2326 | – | +0.4 | – | +0.190 | 0.425 | fail |
| H1 | BTC-USD | 15m | 50 | 4 | 2458 | – | -0.9 | – | -0.763 | 0.777 | fail |
| H1 | BTC-USD | 15m | 50 | 8 | 2022 | – | +0.9 | – | +0.538 | 0.295 | fail |
| H1 | BTC-USD | 15m | 50 | 16 | 1580 | – | +1.1 | – | +0.376 | 0.353 | fail |
| H1 | ETH-USD | 15m | 20 | 4 | 3941 | – | -0.8 | – | -0.614 | 0.73 | fail |
| H1 | ETH-USD | 15m | 20 | 8 | 3145 | – | -1.5 | – | -0.767 | 0.778 | fail |
| H1 | ETH-USD | 15m | 20 | 16 | 2327 | – | -1.5 | – | -0.489 | 0.688 | fail |
| H1 | ETH-USD | 15m | 50 | 4 | 2350 | – | -2.2 | – | -1.164 | 0.878 | fail |
| H1 | ETH-USD | 15m | 50 | 8 | 1945 | – | -2.6 | – | -0.946 | 0.828 | fail |
| H1 | ETH-USD | 15m | 50 | 16 | 1540 | – | -3.3 | – | -0.819 | 0.793 | fail |
| H1 | DBC | 1d | 20 | 4 | 260 | – | -27.1 | – | -1.747 | 0.959 | fail |
| H1 | DBC | 1d | 20 | 8 | 208 | – | -43.6 | – | -1.651 | 0.95 | fail |
| H1 | DBC | 1d | 20 | 16 | 158 | – | -39.0 | – | -0.995 | 0.839 | fail |
| H1 | DBC | 1d | 50 | 4 | 164 | – | -41.6 | – | -2.128 | 0.983 | fail |
| H1 | DBC | 1d | 50 | 8 | 131 | – | -80.6 | – | -2.402 | 0.991 | fail |
| H1 | DBC | 1d | 50 | 16 | 108 | – | -52.7 | – | -1.096 | 0.862 | fail |
| H1 | EEM | 1d | 20 | 4 | 282 | – | +0.4 | – | +0.025 | 0.49 | fail |
| H1 | EEM | 1d | 20 | 8 | 230 | – | +4.7 | – | +0.176 | 0.43 | fail |
| H1 | EEM | 1d | 20 | 16 | 175 | – | -43.1 | – | -0.975 | 0.835 | fail |
| H1 | EEM | 1d | 50 | 4 | 201 | – | +11.5 | – | +0.552 | 0.291 | fail |
| H1 | EEM | 1d | 50 | 8 | 166 | – | -11.1 | – | -0.343 | 0.634 | fail |
| H1 | EEM | 1d | 50 | 16 | 128 | – | -38.9 | – | -0.798 | 0.787 | fail |
| H1 | EFA | 1d | 20 | 4 | 296 | – | +6.0 | – | +0.423 | 0.336 | fail |
| H1 | EFA | 1d | 20 | 8 | 251 | – | +19.8 | – | +0.932 | 0.176 | fail |
| H1 | EFA | 1d | 20 | 16 | 194 | – | +70.0 | – | +2.128 | 0.0173 | fail |
| H1 | EFA | 1d | 50 | 4 | 206 | – | +4.2 | – | +0.261 | 0.397 | fail |
| H1 | EFA | 1d | 50 | 8 | 177 | – | +20.7 | – | +0.818 | 0.207 | fail |
| H1 | EFA | 1d | 50 | 16 | 148 | – | +34.7 | – | +1.016 | 0.156 | fail |
| H1 | GLD | 1d | 20 | 4 | 258 | – | -2.0 | – | -0.141 | 0.556 | fail |
| H1 | GLD | 1d | 20 | 8 | 214 | – | -19.4 | – | -0.867 | 0.807 | fail |
| H1 | GLD | 1d | 20 | 16 | 164 | – | -5.2 | – | -0.159 | 0.563 | fail |
| H1 | GLD | 1d | 50 | 4 | 155 | – | -10.6 | – | -0.568 | 0.715 | fail |
| H1 | GLD | 1d | 50 | 8 | 129 | – | -23.4 | – | -0.721 | 0.764 | fail |
| H1 | GLD | 1d | 50 | 16 | 104 | – | +9.2 | – | +0.218 | 0.414 | fail |
| H1 | IEF | 1d | 20 | 4 | 307 | – | -13.0 | – | -2.797 | 0.997 | fail |
| H1 | IEF | 1d | 20 | 8 | 248 | – | -13.3 | – | -1.729 | 0.958 | fail |
| H1 | IEF | 1d | 20 | 16 | 193 | – | -21.3 | – | -1.788 | 0.962 | fail |
| H1 | IEF | 1d | 50 | 4 | 185 | – | -6.2 | – | -0.957 | 0.83 | fail |
| H1 | IEF | 1d | 50 | 8 | 153 | – | -11.6 | – | -1.157 | 0.875 | fail |
| H1 | IEF | 1d | 50 | 16 | 126 | – | -15.3 | – | -1.031 | 0.848 | fail |
| H1 | IWM | 1d | 20 | 4 | 439 | – | -9.3 | – | -0.640 | 0.739 | fail |
| H1 | IWM | 1d | 20 | 8 | 347 | – | -3.2 | – | -0.145 | 0.557 | fail |
| H1 | IWM | 1d | 20 | 16 | 246 | – | +6.7 | – | +0.210 | 0.417 | fail |
| H1 | IWM | 1d | 50 | 4 | 288 | – | -0.9 | – | -0.045 | 0.518 | fail |
| H1 | IWM | 1d | 50 | 8 | 228 | – | +5.4 | – | +0.187 | 0.426 | fail |
| H1 | IWM | 1d | 50 | 16 | 175 | – | +4.1 | – | +0.099 | 0.461 | fail |
| H1 | QQQ | 1d | 20 | 4 | 478 | – | +2.4 | – | +0.183 | 0.427 | fail |
| H1 | QQQ | 1d | 20 | 8 | 377 | – | -6.0 | – | -0.273 | 0.607 | fail |
| H1 | QQQ | 1d | 20 | 16 | 265 | – | +30.8 | – | +0.871 | 0.192 | fail |
| H1 | QQQ | 1d | 50 | 4 | 339 | – | +8.4 | – | +0.553 | 0.29 | fail |
| H1 | QQQ | 1d | 50 | 8 | 265 | – | +0.6 | – | +0.022 | 0.491 | fail |
| H1 | QQQ | 1d | 50 | 16 | 190 | – | +10.9 | – | +0.264 | 0.396 | fail |
| H1 | SPY | 1d | 20 | 4 | 586 | – | -1.0 | – | -0.114 | 0.545 | fail |
| H1 | SPY | 1d | 20 | 8 | 460 | – | -8.0 | – | -0.531 | 0.702 | fail |
| H1 | SPY | 1d | 20 | 16 | 321 | – | +2.6 | – | +0.108 | 0.457 | fail |
| H1 | SPY | 1d | 50 | 4 | 416 | – | +5.0 | – | +0.471 | 0.319 | fail |
| H1 | SPY | 1d | 50 | 8 | 337 | – | -6.6 | – | -0.372 | 0.645 | fail |
| H1 | SPY | 1d | 50 | 16 | 242 | – | +31.0 | – | +1.154 | 0.125 | fail |
| H1 | TLT | 1d | 20 | 4 | 316 | – | -19.1 | – | -2.084 | 0.981 | fail |
| H1 | TLT | 1d | 20 | 8 | 257 | – | -23.8 | – | -1.798 | 0.963 | fail |
| H1 | TLT | 1d | 20 | 16 | 202 | – | -11.9 | – | -0.534 | 0.703 | fail |
| H1 | TLT | 1d | 50 | 4 | 193 | – | -22.1 | – | -1.722 | 0.957 | fail |
| H1 | TLT | 1d | 50 | 8 | 165 | – | -24.4 | – | -1.435 | 0.923 | fail |
| H1 | TLT | 1d | 50 | 16 | 136 | – | -38.9 | – | -1.297 | 0.902 | fail |
| H1 | UUP | 1d | 20 | 4 | 211 | – | +5.9 | – | +0.886 | 0.188 | fail |
| H1 | UUP | 1d | 20 | 8 | 174 | – | +13.1 | – | +1.269 | 0.103 | fail |
| H1 | UUP | 1d | 20 | 16 | 138 | – | +29.2 | – | +1.693 | 0.0463 | fail |
| H1 | UUP | 1d | 50 | 4 | 129 | – | -1.9 | – | -0.192 | 0.576 | fail |
| H1 | UUP | 1d | 50 | 8 | 111 | – | +3.1 | – | +0.238 | 0.406 | fail |
| H1 | UUP | 1d | 50 | 16 | 92 | – | +1.8 | – | +0.083 | 0.467 | fail |
| H1 | BTC-USD | 1h | 20 | 4 | 2926 | – | +0.4 | – | +0.193 | 0.424 | fail |
| H1 | BTC-USD | 1h | 20 | 8 | 2332 | – | +0.6 | – | +0.163 | 0.435 | fail |
| H1 | BTC-USD | 1h | 20 | 16 | 1732 | – | -0.3 | – | -0.052 | 0.521 | fail |
| H1 | BTC-USD | 1h | 50 | 4 | 1741 | – | +2.4 | – | +0.766 | 0.222 | fail |
| H1 | BTC-USD | 1h | 50 | 8 | 1436 | – | +2.8 | – | +0.583 | 0.28 | fail |
| H1 | BTC-USD | 1h | 50 | 16 | 1144 | – | +5.2 | – | +0.720 | 0.236 | fail |
| H1 | ETH-USD | 1h | 20 | 4 | 2812 | – | +1.9 | – | +0.587 | 0.279 | fail |
| H1 | ETH-USD | 1h | 20 | 8 | 2290 | – | +0.7 | – | +0.143 | 0.443 | fail |
| H1 | ETH-USD | 1h | 20 | 16 | 1719 | – | +5.8 | – | +0.771 | 0.22 | fail |
| H1 | ETH-USD | 1h | 50 | 4 | 1654 | – | +5.8 | – | +1.351 | 0.0885 | fail |
| H1 | ETH-USD | 1h | 50 | 8 | 1378 | – | +2.6 | – | +0.405 | 0.343 | fail |
| H1 | ETH-USD | 1h | 50 | 16 | 1100 | – | +5.4 | – | +0.548 | 0.292 | fail |
| H1 | SOL-USD | 1h | 20 | 4 | 2780 | – | -7.8 | – | -1.942 | 0.974 | fail |
| H1 | SOL-USD | 1h | 20 | 8 | 2237 | – | -7.2 | – | -1.191 | 0.883 | fail |
| H1 | SOL-USD | 1h | 20 | 16 | 1661 | – | -10.1 | – | -1.000 | 0.841 | fail |
| H1 | SOL-USD | 1h | 50 | 4 | 1645 | – | -7.3 | – | -1.346 | 0.911 | fail |
| H1 | SOL-USD | 1h | 50 | 8 | 1351 | – | -5.4 | – | -0.657 | 0.744 | fail |
| H1 | SOL-USD | 1h | 50 | 16 | 1077 | – | -4.4 | – | -0.323 | 0.627 | fail |
| H1 | XRP-USD | 1h | 20 | 4 | 1655 | – | -4.2 | – | -0.976 | 0.835 | fail |
| H1 | XRP-USD | 1h | 20 | 8 | 1351 | – | -7.2 | – | -1.097 | 0.864 | fail |
| H1 | XRP-USD | 1h | 20 | 16 | 994 | – | -24.0 | – | -2.262 | 0.988 | fail |
| H1 | XRP-USD | 1h | 50 | 4 | 969 | – | +0.0 | – | +0.007 | 0.497 | fail |
| H1 | XRP-USD | 1h | 50 | 8 | 805 | – | -10.0 | – | -1.045 | 0.852 | fail |
| H1 | XRP-USD | 1h | 50 | 16 | 629 | – | -16.6 | – | -1.118 | 0.868 | fail |
| H2 | BTC-USD | 15m | 20 | 4 | 1845 | 1930 | -0.0 | -2.3 | +1.291 | 0.0984 | fail |
| H2 | BTC-USD | 15m | 20 | 8 | 1463 | 1548 | +0.3 | -2.7 | +1.144 | 0.126 | fail |
| H2 | BTC-USD | 15m | 20 | 16 | 1065 | 1107 | +3.5 | -2.5 | +1.360 | 0.087 | fail |
| H2 | BTC-USD | 15m | 50 | 4 | 1102 | 1184 | -1.2 | -0.7 | -0.190 | 0.575 | fail |
| H2 | BTC-USD | 15m | 50 | 8 | 901 | 981 | +0.7 | +0.8 | -0.041 | 0.516 | fail |
| H2 | BTC-USD | 15m | 50 | 16 | 712 | 759 | +1.7 | +0.9 | +0.136 | 0.446 | fail |
| H2 | ETH-USD | 15m | 20 | 4 | 1777 | 1884 | -1.9 | -1.0 | -0.324 | 0.627 | fail |
| H2 | ETH-USD | 15m | 20 | 8 | 1420 | 1501 | -2.6 | -1.7 | -0.210 | 0.583 | fail |
| H2 | ETH-USD | 15m | 20 | 16 | 1052 | 1110 | +2.5 | -4.5 | +1.066 | 0.143 | fail |
| H2 | ETH-USD | 15m | 50 | 4 | 1025 | 1144 | -2.4 | -3.3 | +0.223 | 0.412 | fail |
| H2 | ETH-USD | 15m | 50 | 8 | 850 | 944 | -4.3 | -3.1 | -0.211 | 0.583 | fail |
| H2 | ETH-USD | 15m | 50 | 16 | 672 | 757 | +1.2 | -7.9 | +1.072 | 0.142 | fail |
| H2 | DBC | 1d | 20 | 4 | 66 | 185 | +6.4 | -34.7 | +1.216 | 0.113 | fail |
| H2 | DBC | 1d | 20 | 8 | 56 | 146 | -24.4 | -47.6 | +0.407 | 0.342 | fail |
| H2 | DBC | 1d | 20 | 16 | 44 | 109 | +2.0 | -48.1 | +0.575 | 0.283 | fail |
| H2 | DBC | 1d | 50 | 4 | 23 | 140 | +27.2 | -54.1 | +1.727 | 0.0464 | fail |
| H2 | DBC | 1d | 50 | 8 | 21 | 109 | -31.9 | -94.2 | +0.765 | 0.225 | fail |
| H2 | DBC | 1d | 50 | 16 | 19 | 88 | +72.3 | -88.2 | +1.280 | 0.106 | fail |
| H2 | EEM | 1d | 20 | 4 | 71 | 205 | -5.7 | -2.2 | -0.080 | 0.532 | fail |
| H2 | EEM | 1d | 20 | 8 | 63 | 161 | +41.1 | -12.6 | +0.972 | 0.166 | fail |
| H2 | EEM | 1d | 20 | 16 | 50 | 121 | -102.0 | -20.4 | -0.796 | 0.786 | fail |
| H2 | EEM | 1d | 50 | 4 | 22 | 174 | +77.4 | -3.1 | +0.957 | 0.174 | fail |
| H2 | EEM | 1d | 50 | 8 | 20 | 141 | +12.2 | -21.7 | +0.391 | 0.349 | fail |
| H2 | EEM | 1d | 50 | 16 | 13 | 111 | -116.7 | -47.0 | -0.432 | 0.664 | fail |
| H2 | EFA | 1d | 20 | 4 | 81 | 207 | +34.6 | -5.8 | +1.218 | 0.113 | fail |
| H2 | EFA | 1d | 20 | 8 | 68 | 176 | +53.5 | +0.3 | +0.995 | 0.161 | fail |
| H2 | EFA | 1d | 20 | 16 | 56 | 132 | +162.9 | +19.8 | +1.705 | 0.046 | fail |
| H2 | EFA | 1d | 50 | 4 | 27 | 174 | +27.7 | -2.7 | +0.680 | 0.251 | fail |
| H2 | EFA | 1d | 50 | 8 | 22 | 151 | +59.8 | +6.8 | +0.567 | 0.288 | fail |
| H2 | EFA | 1d | 50 | 16 | 20 | 125 | +158.7 | -4.1 | +1.329 | 0.0985 | fail |
| H2 | GLD | 1d | 20 | 4 | 66 | 179 | +1.6 | -16.1 | +0.509 | 0.306 | fail |
| H2 | GLD | 1d | 20 | 8 | 56 | 148 | -11.8 | -42.1 | +0.694 | 0.244 | fail |
| H2 | GLD | 1d | 20 | 16 | 44 | 113 | +31.3 | -54.0 | +1.220 | 0.113 | fail |
| H2 | GLD | 1d | 50 | 4 | 19 | 130 | -73.0 | -16.1 | -1.233 | 0.886 | fail |
| H2 | GLD | 1d | 50 | 8 | 17 | 107 | -26.0 | -50.7 | +0.334 | 0.37 | fail |
| H2 | GLD | 1d | 50 | 16 | 14 | 86 | +11.4 | -36.7 | +0.466 | 0.323 | fail |
| H2 | IEF | 1d | 20 | 4 | 89 | 210 | -12.3 | -16.5 | +0.467 | 0.321 | fail |
| H2 | IEF | 1d | 20 | 8 | 76 | 165 | -9.1 | -23.5 | +0.924 | 0.179 | fail |
| H2 | IEF | 1d | 20 | 16 | 58 | 129 | -37.5 | -23.3 | -0.570 | 0.715 | fail |
| H2 | IEF | 1d | 50 | 4 | 26 | 153 | +3.5 | -12.0 | +1.060 | 0.147 | fail |
| H2 | IEF | 1d | 50 | 8 | 23 | 124 | -0.2 | -23.7 | +0.844 | 0.203 | fail |
| H2 | IEF | 1d | 50 | 16 | 21 | 99 | -8.7 | -27.8 | +0.544 | 0.295 | fail |
| H2 | IWM | 1d | 20 | 4 | 130 | 295 | +7.7 | -19.1 | +0.917 | 0.18 | fail |
| H2 | IWM | 1d | 20 | 8 | 107 | 228 | +9.9 | -15.5 | +0.530 | 0.298 | fail |
| H2 | IWM | 1d | 20 | 16 | 77 | 161 | +28.3 | -5.3 | +0.461 | 0.323 | fail |
| H2 | IWM | 1d | 50 | 4 | 42 | 239 | -17.6 | -3.9 | -0.302 | 0.618 | fail |
| H2 | IWM | 1d | 50 | 8 | 38 | 186 | +12.7 | -6.5 | +0.286 | 0.388 | fail |
| H2 | IWM | 1d | 50 | 16 | 32 | 139 | -60.0 | -1.3 | -0.616 | 0.73 | fail |
| H2 | QQQ | 1d | 20 | 4 | 114 | 350 | +14.5 | -9.9 | +0.759 | 0.225 | fail |
| H2 | QQQ | 1d | 20 | 8 | 94 | 273 | -0.2 | -20.2 | +0.373 | 0.355 | fail |
| H2 | QQQ | 1d | 20 | 16 | 70 | 187 | +98.4 | -17.8 | +1.414 | 0.08 | fail |
| H2 | QQQ | 1d | 50 | 4 | 40 | 291 | +100.5 | -11.5 | +2.159 | 0.018 | fail |
| H2 | QQQ | 1d | 50 | 8 | 36 | 223 | +27.2 | -19.3 | +0.630 | 0.266 | fail |
| H2 | QQQ | 1d | 50 | 16 | 29 | 156 | +224.1 | -56.0 | +2.720 | 0.00473 | fail |
| H2 | SPY | 1d | 20 | 4 | 151 | 429 | +4.7 | -10.8 | +0.799 | 0.212 | fail |
| H2 | SPY | 1d | 20 | 8 | 121 | 334 | +23.8 | -34.8 | +1.777 | 0.0384 | fail |
| H2 | SPY | 1d | 20 | 16 | 87 | 229 | +49.7 | -40.5 | +1.715 | 0.0441 | fail |
| H2 | SPY | 1d | 50 | 4 | 44 | 369 | +26.3 | -8.7 | +0.951 | 0.173 | fail |
| H2 | SPY | 1d | 50 | 8 | 41 | 294 | +64.1 | -37.8 | +2.126 | 0.0189 | fail |
| H2 | SPY | 1d | 50 | 16 | 33 | 207 | +204.5 | -34.6 | +3.506 | 0.000493 | fail |
| H2 | TLT | 1d | 20 | 4 | 85 | 217 | -15.4 | -23.5 | +0.423 | 0.336 | fail |
| H2 | TLT | 1d | 20 | 8 | 70 | 177 | -41.5 | -23.4 | -0.616 | 0.73 | fail |
| H2 | TLT | 1d | 20 | 16 | 56 | 139 | -4.8 | -15.9 | +0.232 | 0.408 | fail |
| H2 | TLT | 1d | 50 | 4 | 23 | 166 | -38.7 | -22.4 | -0.515 | 0.695 | fail |
| H2 | TLT | 1d | 50 | 8 | 21 | 141 | -14.5 | -32.8 | +0.393 | 0.349 | fail |
| H2 | TLT | 1d | 50 | 16 | 21 | 112 | +79.6 | -67.2 | +2.267 | 0.0146 | fail |
| H2 | UUP | 1d | 20 | 4 | 58 | 146 | +21.3 | -0.4 | +1.471 | 0.072 | fail |
| H2 | UUP | 1d | 20 | 8 | 50 | 118 | +15.9 | +8.8 | +0.301 | 0.382 | fail |
| H2 | UUP | 1d | 20 | 16 | 38 | 95 | +47.4 | +22.0 | +0.684 | 0.248 | fail |
| H2 | UUP | 1d | 50 | 4 | 19 | 105 | -9.5 | -2.3 | -0.189 | 0.574 | fail |
| H2 | UUP | 1d | 50 | 8 | 19 | 88 | +17.1 | -3.5 | +0.574 | 0.286 | fail |
| H2 | UUP | 1d | 50 | 16 | 16 | 73 | +44.5 | -9.9 | +1.290 | 0.103 | fail |
| H2 | BTC-USD | 1h | 20 | 4 | 1362 | 1491 | +3.3 | -1.0 | +0.986 | 0.162 | fail |
| H2 | BTC-USD | 1h | 20 | 8 | 1082 | 1191 | +8.2 | -5.7 | +2.043 | 0.0206 | fail |
| H2 | BTC-USD | 1h | 20 | 16 | 809 | 881 | +12.4 | -11.6 | +2.180 | 0.0147 | fail |
| H2 | BTC-USD | 1h | 50 | 4 | 758 | 940 | +5.7 | -0.2 | +0.947 | 0.172 | fail |
| H2 | BTC-USD | 1h | 50 | 8 | 608 | 792 | +14.2 | -6.7 | +2.240 | 0.0126 | fail |
| H2 | BTC-USD | 1h | 50 | 16 | 501 | 615 | +27.2 | -12.3 | +2.788 | 0.0027 | fail |
| H2 | ETH-USD | 1h | 20 | 4 | 1328 | 1419 | +5.2 | -0.9 | +0.993 | 0.16 | fail |
| H2 | ETH-USD | 1h | 20 | 8 | 1076 | 1161 | +7.0 | -5.5 | +1.354 | 0.0879 | fail |
| H2 | ETH-USD | 1h | 20 | 16 | 798 | 881 | +15.3 | -2.1 | +1.173 | 0.12 | fail |
| H2 | ETH-USD | 1h | 50 | 4 | 692 | 926 | +4.6 | +6.0 | -0.165 | 0.565 | fail |
| H2 | ETH-USD | 1h | 50 | 8 | 577 | 771 | +0.3 | +3.0 | -0.217 | 0.586 | fail |
| H2 | ETH-USD | 1h | 50 | 16 | 462 | 613 | +10.0 | +0.7 | +0.483 | 0.314 | fail |
| H2 | SOL-USD | 1h | 20 | 4 | 1290 | 1468 | -0.3 | -14.7 | +1.804 | 0.0357 | fail |
| H2 | SOL-USD | 1h | 20 | 8 | 1046 | 1173 | +7.8 | -19.9 | +2.289 | 0.0111 | fail |
| H2 | SOL-USD | 1h | 20 | 16 | 782 | 865 | +6.2 | -24.1 | +1.507 | 0.066 | fail |
| H2 | SOL-USD | 1h | 50 | 4 | 689 | 941 | +1.3 | -14.4 | +1.469 | 0.071 | fail |
| H2 | SOL-USD | 1h | 50 | 8 | 569 | 771 | +16.3 | -21.6 | +2.318 | 0.0103 | fail |
| H2 | SOL-USD | 1h | 50 | 16 | 461 | 607 | +20.9 | -24.8 | +1.726 | 0.0424 | fail |
| H2 | XRP-USD | 1h | 20 | 4 | 743 | 912 | -3.8 | -4.3 | +0.057 | 0.477 | fail |
| H2 | XRP-USD | 1h | 20 | 8 | 607 | 744 | -3.1 | -10.2 | +0.550 | 0.291 | fail |
| H2 | XRP-USD | 1h | 20 | 16 | 450 | 544 | -21.9 | -25.5 | +0.168 | 0.433 | fail |
| H2 | XRP-USD | 1h | 50 | 4 | 401 | 568 | +3.4 | -2.1 | +0.432 | 0.333 | fail |
| H2 | XRP-USD | 1h | 50 | 8 | 337 | 468 | -3.2 | -14.4 | +0.605 | 0.273 | fail |
| H2 | XRP-USD | 1h | 50 | 16 | 267 | 362 | -12.5 | -18.9 | +0.215 | 0.415 | fail |
| H3 | BTC-USD | 15m | 20 | 4 | 587 | 3456 | -3.2 | -0.5 | -1.071 | 0.858 | fail |
| H3 | BTC-USD | 15m | 20 | 8 | 469 | 2753 | -2.3 | +0.1 | -0.640 | 0.739 | fail |
| H3 | BTC-USD | 15m | 20 | 16 | 345 | 1981 | +1.0 | -0.4 | +0.247 | 0.403 | fail |
| H3 | BTC-USD | 15m | 50 | 4 | 344 | 2114 | -0.0 | -0.1 | +0.016 | 0.493 | fail |
| H3 | BTC-USD | 15m | 50 | 8 | 297 | 1725 | +0.0 | +0.3 | -0.055 | 0.522 | fail |
| H3 | BTC-USD | 15m | 50 | 16 | 220 | 1360 | +2.2 | +0.2 | +0.294 | 0.384 | fail |
| H3 | ETH-USD | 15m | 20 | 4 | 473 | 3468 | -1.1 | -2.3 | +0.276 | 0.391 | fail |
| H3 | ETH-USD | 15m | 20 | 8 | 384 | 2761 | -0.8 | -2.0 | +0.191 | 0.424 | fail |
| H3 | ETH-USD | 15m | 20 | 16 | 282 | 2045 | -8.9 | -2.3 | -0.618 | 0.731 | fail |
| H3 | ETH-USD | 15m | 50 | 4 | 250 | 2100 | -3.6 | -1.7 | -0.309 | 0.621 | fail |
| H3 | ETH-USD | 15m | 50 | 8 | 220 | 1725 | -3.6 | -2.2 | -0.152 | 0.56 | fail |
| H3 | ETH-USD | 15m | 50 | 16 | 170 | 1370 | -11.3 | -5.8 | -0.377 | 0.647 | fail |
| H3 | DBC | 1d | 20 | 4 | 29 | 231 | -13.7 | -17.0 | +0.074 | 0.471 | fail |
| H3 | DBC | 1d | 20 | 8 | 21 | 186 | +66.1 | -31.6 | +1.205 | 0.12 | fail |
| H3 | DBC | 1d | 20 | 16 | 18 | 140 | -86.7 | -29.0 | -0.537 | 0.702 | fail |
| H3 | DBC | 1d | 50 | 4 | 16 | 148 | -2.2 | -25.8 | +0.408 | 0.344 | fail |
| H3 | DBC | 1d | 50 | 8 | 10 | 120 | +168.8 | -57.3 | +2.399 | 0.0174 | fail |
| H3 | DBC | 1d | 50 | 16 | 8 | 100 | +35.3 | -50.9 | +0.365 | 0.363 | fail |
| H3 | EEM | 1d | 20 | 4 | 43 | 238 | -11.1 | +0.6 | -0.220 | 0.587 | fail |
| H3 | EEM | 1d | 20 | 8 | 34 | 195 | -125.8 | +24.3 | -1.786 | 0.959 | fail |
| H3 | EEM | 1d | 20 | 16 | 23 | 152 | -107.3 | -40.5 | -0.619 | 0.73 | fail |
| H3 | EEM | 1d | 50 | 4 | 31 | 169 | -56.4 | -25.7 | -0.469 | 0.679 | fail |
| H3 | EEM | 1d | 50 | 8 | 26 | 139 | -167.8 | -31.7 | -1.404 | 0.915 | fail |
| H3 | EEM | 1d | 50 | 16 | 17 | 111 | -220.4 | -73.1 | -1.472 | 0.925 | fail |
| H3 | EFA | 1d | 20 | 4 | 48 | 248 | -15.5 | +20.4 | -0.973 | 0.833 | fail |
| H3 | EFA | 1d | 20 | 8 | 38 | 213 | -8.0 | +2.9 | -0.198 | 0.578 | fail |
| H3 | EFA | 1d | 20 | 16 | 31 | 163 | +61.2 | +15.5 | +0.574 | 0.284 | fail |
| H3 | EFA | 1d | 50 | 4 | 29 | 177 | +11.0 | +13.2 | -0.050 | 0.52 | fail |
| H3 | EFA | 1d | 50 | 8 | 24 | 153 | -17.8 | -11.5 | -0.098 | 0.539 | fail |
| H3 | EFA | 1d | 50 | 16 | 19 | 129 | -123.3 | +26.1 | -1.278 | 0.893 | fail |
| H3 | GLD | 1d | 20 | 4 | 33 | 225 | -89.4 | -17.3 | -1.386 | 0.913 | fail |
| H3 | GLD | 1d | 20 | 8 | 28 | 186 | -46.1 | -33.1 | -0.202 | 0.579 | fail |
| H3 | GLD | 1d | 20 | 16 | 20 | 144 | -84.9 | -24.0 | -0.735 | 0.766 | fail |
| H3 | GLD | 1d | 50 | 4 | 16 | 139 | -44.4 | -35.2 | -0.125 | 0.549 | fail |
| H3 | GLD | 1d | 50 | 8 | 16 | 113 | -23.9 | -48.2 | +0.256 | 0.4 | fail |
| H3 | GLD | 1d | 50 | 16 | 12 | 92 | -27.9 | -38.4 | +0.085 | 0.467 | fail |
| H3 | IEF | 1d | 20 | 4 | 33 | 274 | +28.8 | -4.6 | +2.392 | 0.0106 | fail |
| H3 | IEF | 1d | 20 | 8 | 30 | 218 | +22.4 | -7.7 | +1.498 | 0.0714 | fail |
| H3 | IEF | 1d | 20 | 16 | 24 | 169 | +8.5 | -22.0 | +1.069 | 0.146 | fail |
| H3 | IEF | 1d | 50 | 4 | 23 | 162 | +38.2 | -9.4 | +2.856 | 0.00371 | fail |
| H3 | IEF | 1d | 50 | 8 | 19 | 134 | +7.8 | -7.1 | +0.583 | 0.283 | fail |
| H3 | IEF | 1d | 50 | 16 | 15 | 111 | +16.2 | -8.8 | +0.760 | 0.228 | fail |
| H3 | IWM | 1d | 20 | 4 | 51 | 388 | -3.5 | +6.4 | -0.217 | 0.585 | fail |
| H3 | IWM | 1d | 20 | 8 | 40 | 307 | -15.7 | -4.1 | -0.172 | 0.568 | fail |
| H3 | IWM | 1d | 20 | 16 | 22 | 224 | +138.7 | +7.7 | +1.052 | 0.152 | fail |
| H3 | IWM | 1d | 50 | 4 | 34 | 254 | +9.9 | +8.0 | +0.040 | 0.484 | fail |
| H3 | IWM | 1d | 50 | 8 | 28 | 200 | -33.3 | +12.9 | -0.631 | 0.734 | fail |
| H3 | IWM | 1d | 50 | 16 | 15 | 160 | +68.3 | +12.8 | +0.348 | 0.366 | fail |
| H3 | QQQ | 1d | 20 | 4 | 65 | 413 | -29.5 | -0.9 | -0.696 | 0.756 | fail |
| H3 | QQQ | 1d | 20 | 8 | 48 | 329 | -96.8 | -32.8 | -0.945 | 0.826 | fail |
| H3 | QQQ | 1d | 20 | 16 | 39 | 226 | +31.6 | +19.3 | +0.111 | 0.456 | fail |
| H3 | QQQ | 1d | 50 | 4 | 46 | 293 | -32.6 | -16.5 | -0.328 | 0.628 | fail |
| H3 | QQQ | 1d | 50 | 8 | 31 | 234 | -94.0 | -64.1 | -0.315 | 0.623 | fail |
| H3 | QQQ | 1d | 50 | 16 | 22 | 168 | -5.6 | -3.8 | -0.011 | 0.504 | fail |
| H3 | SPY | 1d | 20 | 4 | 73 | 513 | +5.8 | -8.1 | +0.539 | 0.296 | fail |
| H3 | SPY | 1d | 20 | 8 | 60 | 400 | -34.6 | -5.9 | -0.751 | 0.773 | fail |
| H3 | SPY | 1d | 20 | 16 | 38 | 282 | +93.0 | -1.5 | +1.425 | 0.0802 | fail |
| H3 | SPY | 1d | 50 | 4 | 55 | 361 | -5.8 | -11.4 | +0.192 | 0.424 | fail |
| H3 | SPY | 1d | 50 | 8 | 48 | 289 | -81.5 | -9.3 | -1.747 | 0.957 | fail |
| H3 | SPY | 1d | 50 | 16 | 32 | 210 | +2.2 | +17.6 | -0.200 | 0.579 | fail |
| H3 | TLT | 1d | 20 | 4 | 35 | 281 | +34.4 | -4.0 | +1.766 | 0.0416 | fail |
| H3 | TLT | 1d | 20 | 8 | 24 | 233 | -10.8 | +14.0 | -0.460 | 0.675 | fail |
| H3 | TLT | 1d | 20 | 16 | 21 | 180 | -72.7 | +9.8 | -1.131 | 0.866 | fail |
| H3 | TLT | 1d | 50 | 4 | 23 | 170 | +7.8 | -0.7 | +0.287 | 0.388 | fail |
| H3 | TLT | 1d | 50 | 8 | 17 | 148 | -25.2 | +19.0 | -0.660 | 0.741 | fail |
| H3 | TLT | 1d | 50 | 16 | 15 | 120 | -27.8 | -24.2 | -0.040 | 0.516 | fail |
| H3 | UUP | 1d | 20 | 4 | 40 | 171 | +9.3 | -2.4 | +0.868 | 0.194 | fail |
| H3 | UUP | 1d | 20 | 8 | 35 | 139 | -4.3 | -4.6 | +0.013 | 0.495 | fail |
| H3 | UUP | 1d | 20 | 16 | 28 | 109 | -9.8 | +15.2 | -0.715 | 0.761 | fail |
| H3 | UUP | 1d | 50 | 4 | 28 | 101 | +20.9 | -6.4 | +1.651 | 0.052 | fail |
| H3 | UUP | 1d | 50 | 8 | 24 | 87 | -11.5 | -12.6 | +0.036 | 0.486 | fail |
| H3 | UUP | 1d | 50 | 16 | 21 | 70 | +12.7 | +11.6 | +0.027 | 0.489 | fail |
| H3 | BTC-USD | 1h | 20 | 4 | 400 | 2526 | +4.6 | +1.1 | +0.604 | 0.273 | fail |
| H3 | BTC-USD | 1h | 20 | 8 | 321 | 2011 | +5.0 | -1.7 | +0.679 | 0.249 | fail |
| H3 | BTC-USD | 1h | 20 | 16 | 255 | 1477 | +1.4 | -1.3 | +0.185 | 0.427 | fail |
| H3 | BTC-USD | 1h | 50 | 4 | 251 | 1490 | +4.2 | +0.6 | +0.469 | 0.32 | fail |
| H3 | BTC-USD | 1h | 50 | 8 | 196 | 1239 | +13.0 | -0.9 | +1.048 | 0.148 | fail |
| H3 | BTC-USD | 1h | 50 | 16 | 164 | 980 | +0.5 | +3.4 | -0.170 | 0.567 | fail |
| H3 | ETH-USD | 1h | 20 | 4 | 360 | 2452 | +15.3 | -1.8 | +1.937 | 0.0267 | fail |
| H3 | ETH-USD | 1h | 20 | 8 | 307 | 1983 | +31.4 | -4.7 | +2.654 | 0.00414 | fail |
| H3 | ETH-USD | 1h | 20 | 16 | 231 | 1488 | +44.4 | +3.4 | +1.779 | 0.0382 | fail |
| H3 | ETH-USD | 1h | 50 | 4 | 213 | 1441 | +21.1 | -4.6 | +2.397 | 0.00858 | fail |
| H3 | ETH-USD | 1h | 50 | 8 | 174 | 1204 | +35.3 | -4.1 | +2.390 | 0.00881 | fail |
| H3 | ETH-USD | 1h | 50 | 16 | 124 | 976 | +44.7 | -1.3 | +1.622 | 0.0533 | fail |
| H3 | SOL-USD | 1h | 20 | 4 | 347 | 2433 | -1.9 | +1.7 | -0.323 | 0.627 | fail |
| H3 | SOL-USD | 1h | 20 | 8 | 271 | 1966 | +7.5 | +0.0 | +0.451 | 0.326 | fail |
| H3 | SOL-USD | 1h | 20 | 16 | 195 | 1466 | +33.0 | -15.1 | +1.717 | 0.0436 | fail |
| H3 | SOL-USD | 1h | 50 | 4 | 179 | 1466 | +3.9 | +1.8 | +0.129 | 0.449 | fail |
| H3 | SOL-USD | 1h | 50 | 8 | 137 | 1214 | +19.7 | +0.5 | +0.813 | 0.209 | fail |
| H3 | SOL-USD | 1h | 50 | 16 | 99 | 978 | +60.6 | -8.9 | +1.750 | 0.0412 | fail |
| H3 | XRP-USD | 1h | 20 | 4 | 209 | 1445 | -12.6 | -7.4 | -0.417 | 0.662 | fail |
| H3 | XRP-USD | 1h | 20 | 8 | 174 | 1176 | +2.7 | -7.4 | +0.560 | 0.288 | fail |
| H3 | XRP-USD | 1h | 20 | 16 | 121 | 873 | -24.2 | -25.9 | +0.061 | 0.476 | fail |
| H3 | XRP-USD | 1h | 50 | 4 | 114 | 854 | -8.6 | -15.0 | +0.361 | 0.359 | fail |
| H3 | XRP-USD | 1h | 50 | 8 | 98 | 706 | +10.4 | -19.9 | +1.294 | 0.0989 | fail |
| H3 | XRP-USD | 1h | 50 | 16 | 73 | 556 | +12.4 | -33.4 | +1.146 | 0.127 | fail |
| H4 | BTC-USD | 15m | 20 | 4 | 1059 | 2984 | -0.8 | -1.2 | +0.241 | 0.405 | fail |
| H4 | BTC-USD | 15m | 20 | 8 | 899 | 2323 | -3.2 | -0.5 | -0.985 | 0.838 | fail |
| H4 | BTC-USD | 15m | 20 | 16 | 645 | 1681 | -1.6 | +1.1 | -0.584 | 0.72 | fail |
| H4 | BTC-USD | 15m | 50 | 4 | 609 | 1849 | -1.5 | -0.7 | -0.310 | 0.622 | fail |
| H4 | BTC-USD | 15m | 50 | 8 | 542 | 1480 | -1.0 | +1.7 | -0.731 | 0.768 | fail |
| H4 | BTC-USD | 15m | 50 | 16 | 428 | 1152 | -2.9 | +2.5 | -0.857 | 0.804 | fail |
| H4 | ETH-USD | 15m | 20 | 4 | 1053 | 2888 | -0.1 | -1.0 | +0.300 | 0.382 | fail |
| H4 | ETH-USD | 15m | 20 | 8 | 874 | 2271 | -4.1 | -0.5 | -0.822 | 0.794 | fail |
| H4 | ETH-USD | 15m | 20 | 16 | 644 | 1683 | -0.1 | -2.1 | +0.288 | 0.387 | fail |
| H4 | ETH-USD | 15m | 50 | 4 | 564 | 1786 | -5.2 | -1.2 | -0.891 | 0.813 | fail |
| H4 | ETH-USD | 15m | 50 | 8 | 475 | 1470 | -7.8 | -0.9 | -1.003 | 0.842 | fail |
| H4 | ETH-USD | 15m | 50 | 16 | 381 | 1159 | -2.3 | -3.7 | +0.135 | 0.446 | fail |
| H4 | DBC | 1d | 20 | 4 | 50 | 210 | -36.2 | -25.9 | -0.253 | 0.599 | fail |
| H4 | DBC | 1d | 20 | 8 | 45 | 163 | -72.4 | -38.2 | -0.551 | 0.708 | fail |
| H4 | DBC | 1d | 20 | 16 | 32 | 126 | +41.6 | -65.8 | +1.286 | 0.102 | fail |
| H4 | DBC | 1d | 50 | 4 | 37 | 127 | -27.4 | -47.6 | +0.432 | 0.334 | fail |
| H4 | DBC | 1d | 50 | 8 | 35 | 96 | -84.8 | -83.0 | -0.026 | 0.51 | fail |
| H4 | DBC | 1d | 50 | 16 | 29 | 79 | +52.6 | -98.3 | +1.331 | 0.0949 | fail |
| H4 | EEM | 1d | 20 | 4 | 58 | 224 | -1.9 | -2.4 | +0.013 | 0.495 | fail |
| H4 | EEM | 1d | 20 | 8 | 47 | 183 | +15.0 | -4.9 | +0.366 | 0.357 | fail |
| H4 | EEM | 1d | 20 | 16 | 42 | 133 | -128.9 | -26.6 | -1.197 | 0.883 | fail |
| H4 | EEM | 1d | 50 | 4 | 37 | 164 | -5.3 | +7.2 | -0.254 | 0.6 | fail |
| H4 | EEM | 1d | 50 | 8 | 33 | 133 | +26.9 | -35.7 | +0.928 | 0.178 | fail |
| H4 | EEM | 1d | 50 | 16 | 26 | 102 | -26.9 | -74.0 | +0.493 | 0.312 | fail |
| H4 | EFA | 1d | 20 | 4 | 66 | 230 | -4.9 | +6.3 | -0.367 | 0.643 | fail |
| H4 | EFA | 1d | 20 | 8 | 58 | 193 | +37.9 | +8.5 | +0.641 | 0.261 | fail |
| H4 | EFA | 1d | 20 | 16 | 42 | 152 | +16.2 | +72.9 | -0.754 | 0.773 | fail |
| H4 | EFA | 1d | 50 | 4 | 54 | 152 | -41.6 | +14.7 | -1.601 | 0.944 | fail |
| H4 | EFA | 1d | 50 | 8 | 47 | 130 | -41.3 | +32.1 | -1.344 | 0.909 | fail |
| H4 | EFA | 1d | 50 | 16 | 37 | 111 | -107.9 | +59.4 | -2.155 | 0.983 | fail |
| H4 | GLD | 1d | 20 | 4 | 38 | 220 | -68.0 | +4.4 | -1.757 | 0.957 | fail |
| H4 | GLD | 1d | 20 | 8 | 31 | 183 | -121.4 | -10.7 | -2.389 | 0.99 | fail |
| H4 | GLD | 1d | 20 | 16 | 24 | 140 | -178.4 | +8.1 | -2.192 | 0.982 | fail |
| H4 | GLD | 1d | 50 | 4 | 17 | 138 | -94.4 | -9.4 | -1.556 | 0.933 | fail |
| H4 | GLD | 1d | 50 | 8 | 15 | 114 | -120.2 | -29.0 | -0.966 | 0.827 | fail |
| H4 | GLD | 1d | 50 | 16 | 13 | 91 | -280.0 | +15.8 | -2.523 | 0.989 | fail |
| H4 | IEF | 1d | 20 | 4 | 56 | 251 | -8.4 | -15.1 | +0.556 | 0.29 | fail |
| H4 | IEF | 1d | 20 | 8 | 47 | 201 | -10.3 | -16.3 | +0.327 | 0.372 | fail |
| H4 | IEF | 1d | 20 | 16 | 38 | 155 | -10.4 | -29.1 | +0.588 | 0.279 | fail |
| H4 | IEF | 1d | 50 | 4 | 31 | 154 | -0.2 | -9.1 | +0.573 | 0.285 | fail |
| H4 | IEF | 1d | 50 | 8 | 27 | 126 | +0.4 | -17.9 | +0.820 | 0.208 | fail |
| H4 | IEF | 1d | 50 | 16 | 21 | 105 | -4.2 | -24.9 | +0.546 | 0.295 | fail |
| H4 | IWM | 1d | 20 | 4 | 85 | 354 | +4.3 | -15.1 | +0.573 | 0.284 | fail |
| H4 | IWM | 1d | 20 | 8 | 71 | 276 | +0.6 | -10.2 | +0.214 | 0.415 | fail |
| H4 | IWM | 1d | 20 | 16 | 52 | 194 | -13.4 | +1.5 | -0.206 | 0.581 | fail |
| H4 | IWM | 1d | 50 | 4 | 56 | 232 | +2.7 | -7.6 | +0.232 | 0.409 | fail |
| H4 | IWM | 1d | 50 | 8 | 47 | 181 | +12.5 | -8.4 | +0.334 | 0.37 | fail |
| H4 | IWM | 1d | 50 | 16 | 37 | 138 | -29.2 | -12.8 | -0.187 | 0.574 | fail |
| H4 | QQQ | 1d | 20 | 4 | 119 | 359 | -15.9 | +0.2 | -0.582 | 0.72 | fail |
| H4 | QQQ | 1d | 20 | 8 | 101 | 276 | -20.6 | -16.4 | -0.080 | 0.532 | fail |
| H4 | QQQ | 1d | 20 | 16 | 66 | 199 | +49.5 | -9.1 | +0.665 | 0.254 | fail |
| H4 | QQQ | 1d | 50 | 4 | 85 | 254 | +31.1 | -12.7 | +1.265 | 0.104 | fail |
| H4 | QQQ | 1d | 50 | 8 | 73 | 192 | +30.2 | -36.0 | +1.255 | 0.106 | fail |
| H4 | QQQ | 1d | 50 | 16 | 57 | 133 | +61.5 | -60.6 | +1.232 | 0.111 | fail |
| H4 | SPY | 1d | 20 | 4 | 133 | 453 | -11.9 | -4.9 | -0.373 | 0.645 | fail |
| H4 | SPY | 1d | 20 | 8 | 109 | 351 | -7.8 | -22.7 | +0.471 | 0.319 | fail |
| H4 | SPY | 1d | 20 | 16 | 63 | 258 | +35.7 | -26.9 | +1.025 | 0.154 | fail |
| H4 | SPY | 1d | 50 | 4 | 117 | 299 | -34.6 | +6.8 | -1.764 | 0.96 | fail |
| H4 | SPY | 1d | 50 | 8 | 99 | 238 | -42.5 | -18.4 | -0.706 | 0.76 | fail |
| H4 | SPY | 1d | 50 | 16 | 71 | 171 | -47.3 | +17.0 | -1.067 | 0.856 | fail |
| H4 | TLT | 1d | 20 | 4 | 59 | 257 | +1.5 | -24.7 | +1.067 | 0.145 | fail |
| H4 | TLT | 1d | 20 | 8 | 50 | 207 | +20.0 | -36.1 | +1.514 | 0.0674 | fail |
| H4 | TLT | 1d | 20 | 16 | 41 | 161 | +55.3 | -32.0 | +1.298 | 0.1 | fail |
| H4 | TLT | 1d | 50 | 4 | 44 | 149 | +9.7 | -32.8 | +1.346 | 0.0914 | fail |
| H4 | TLT | 1d | 50 | 8 | 39 | 126 | +7.0 | -37.0 | +0.960 | 0.171 | fail |
| H4 | TLT | 1d | 50 | 16 | 34 | 102 | -41.0 | -42.8 | +0.021 | 0.491 | fail |
| H4 | UUP | 1d | 20 | 4 | 23 | 188 | -10.3 | +7.3 | -0.663 | 0.743 | fail |
| H4 | UUP | 1d | 20 | 8 | 20 | 154 | -6.5 | +14.2 | -0.546 | 0.705 | fail |
| H4 | UUP | 1d | 20 | 16 | 18 | 120 | +57.8 | +22.1 | +0.716 | 0.24 | fail |
| H4 | UUP | 1d | 50 | 4 | 21 | 108 | -4.8 | -2.1 | -0.090 | 0.535 | fail |
| H4 | UUP | 1d | 50 | 8 | 20 | 91 | +1.9 | +1.7 | +0.005 | 0.498 | fail |
| H4 | UUP | 1d | 50 | 16 | 18 | 74 | -0.5 | -0.8 | +0.005 | 0.498 | fail |
| H4 | BTC-USD | 1h | 20 | 4 | 728 | 2198 | +3.3 | -0.5 | +0.727 | 0.234 | fail |
| H4 | BTC-USD | 1h | 20 | 8 | 616 | 1716 | -2.1 | +1.5 | -0.465 | 0.679 | fail |
| H4 | BTC-USD | 1h | 20 | 16 | 460 | 1272 | -3.8 | +0.9 | -0.351 | 0.637 | fail |
| H4 | BTC-USD | 1h | 50 | 4 | 404 | 1337 | +7.3 | +0.9 | +0.846 | 0.199 | fail |
| H4 | BTC-USD | 1h | 50 | 8 | 350 | 1086 | +11.9 | -0.2 | +1.170 | 0.121 | fail |
| H4 | BTC-USD | 1h | 50 | 16 | 281 | 863 | +30.9 | -3.2 | +2.134 | 0.0167 | fail |
| H4 | ETH-USD | 1h | 20 | 4 | 679 | 2133 | -5.3 | +4.1 | -1.317 | 0.906 | fail |
| H4 | ETH-USD | 1h | 20 | 8 | 584 | 1706 | +0.1 | +0.8 | -0.068 | 0.527 | fail |
| H4 | ETH-USD | 1h | 20 | 16 | 443 | 1276 | +6.4 | +5.5 | +0.054 | 0.479 | fail |
| H4 | ETH-USD | 1h | 50 | 4 | 376 | 1278 | +0.6 | +7.3 | -0.627 | 0.735 | fail |
| H4 | ETH-USD | 1h | 50 | 8 | 336 | 1042 | +10.1 | +0.2 | +0.672 | 0.251 | fail |
| H4 | ETH-USD | 1h | 50 | 16 | 272 | 828 | +22.5 | -0.4 | +1.056 | 0.146 | fail |
| H4 | SOL-USD | 1h | 20 | 4 | 706 | 2074 | -3.3 | -9.3 | +0.674 | 0.25 | fail |
| H4 | SOL-USD | 1h | 20 | 8 | 591 | 1646 | -7.1 | -7.3 | +0.020 | 0.492 | fail |
| H4 | SOL-USD | 1h | 20 | 16 | 439 | 1222 | +29.2 | -24.3 | +2.366 | 0.00911 | fail |
| H4 | SOL-USD | 1h | 50 | 4 | 398 | 1247 | -10.5 | -6.3 | -0.340 | 0.633 | fail |
| H4 | SOL-USD | 1h | 50 | 8 | 337 | 1014 | -13.8 | -2.8 | -0.639 | 0.739 | fail |
| H4 | SOL-USD | 1h | 50 | 16 | 268 | 809 | -27.2 | +3.0 | -1.069 | 0.857 | fail |
| H4 | XRP-USD | 1h | 20 | 4 | 461 | 1194 | +4.8 | -7.5 | +1.454 | 0.0731 | fail |
| H4 | XRP-USD | 1h | 20 | 8 | 392 | 959 | +11.3 | -14.5 | +2.015 | 0.0221 | fail |
| H4 | XRP-USD | 1h | 20 | 16 | 292 | 702 | -0.5 | -33.6 | +1.427 | 0.077 | fail |
| H4 | XRP-USD | 1h | 50 | 4 | 250 | 719 | +0.7 | -0.0 | +0.056 | 0.477 | fail |
| H4 | XRP-USD | 1h | 50 | 8 | 221 | 584 | +1.3 | -14.0 | +0.855 | 0.197 | fail |
| H4 | XRP-USD | 1h | 50 | 16 | 179 | 450 | +10.0 | -26.6 | +1.344 | 0.0898 | fail |
| H5 | BTC-USD | 15m | 20 | 4 | 707 | 357 | -1.4 | -2.3 | +0.267 | 0.395 | fail |
| H5 | BTC-USD | 15m | 20 | 8 | 570 | 289 | -1.6 | -8.3 | +1.227 | 0.11 | fail |
| H5 | BTC-USD | 15m | 20 | 16 | 418 | 201 | -3.0 | -12.8 | +1.040 | 0.149 | fail |
| H5 | BTC-USD | 15m | 50 | 4 | 523 | 206 | -2.4 | -0.2 | -0.487 | 0.687 | fail |
| H5 | BTC-USD | 15m | 50 | 8 | 453 | 174 | +2.6 | -5.1 | +1.087 | 0.139 | fail |
| H5 | BTC-USD | 15m | 50 | 16 | 360 | 126 | -2.0 | -14.6 | +1.127 | 0.13 | fail |
| H5 | ETH-USD | 15m | 20 | 4 | 668 | 355 | -0.7 | -7.4 | +1.188 | 0.118 | fail |
| H5 | ETH-USD | 15m | 20 | 8 | 524 | 286 | -1.3 | -14.6 | +1.530 | 0.0633 | fail |
| H5 | ETH-USD | 15m | 20 | 16 | 382 | 191 | -7.1 | -17.4 | +0.728 | 0.233 | fail |
| H5 | ETH-USD | 15m | 50 | 4 | 485 | 197 | -0.5 | -7.7 | +0.882 | 0.189 | fail |
| H5 | ETH-USD | 15m | 50 | 8 | 404 | 157 | -8.7 | -12.0 | +0.278 | 0.391 | fail |
| H5 | ETH-USD | 15m | 50 | 16 | 328 | 116 | -7.6 | -20.7 | +0.759 | 0.224 | fail |
| H5 | DBC | 1d | 20 | 4 | 12 | 30 | -198.2 | -31.3 | -1.631 | 0.938 | fail |
| H5 | DBC | 1d | 20 | 8 | 9 | 25 | -420.1 | -44.9 | -2.984 | 0.995 | fail |
| H5 | DBC | 1d | 20 | 16 | 5 | 18 | -435.7 | +24.2 | -1.886 | 0.945 | fail |
| H5 | DBC | 1d | 50 | 4 | 7 | 22 | -250.3 | -51.1 | -1.790 | 0.943 | fail |
| H5 | DBC | 1d | 50 | 8 | 6 | 19 | -259.0 | -91.0 | -0.797 | 0.773 | fail |
| H5 | DBC | 1d | 50 | 16 | 5 | 15 | -390.2 | -135.7 | -0.936 | 0.81 | fail |
| H5 | EEM | 1d | 20 | 4 | 18 | 26 | -31.3 | +92.0 | -1.352 | 0.908 | fail |
| H5 | EEM | 1d | 20 | 8 | 10 | 21 | +9.1 | +97.1 | -0.508 | 0.691 | fail |
| H5 | EEM | 1d | 20 | 16 | 7 | 16 | -566.9 | +206.5 | -2.276 | 0.975 | fail |
| H5 | EEM | 1d | 50 | 4 | 14 | 19 | -39.6 | +133.6 | -1.622 | 0.942 | fail |
| H5 | EEM | 1d | 50 | 8 | 7 | 16 | -88.3 | -4.2 | -0.405 | 0.654 | fail |
| H5 | EEM | 1d | 50 | 16 | 4 | 12 | -720.3 | +261.9 | -1.661 | 0.91 | fail |
| H5 | EFA | 1d | 20 | 4 | 15 | 30 | +52.2 | -50.4 | +1.095 | 0.142 | fail |
| H5 | EFA | 1d | 20 | 8 | 11 | 24 | +241.0 | +24.1 | +1.821 | 0.0431 | fail |
| H5 | EFA | 1d | 20 | 16 | 8 | 22 | +342.1 | -87.6 | +1.704 | 0.0579 | fail |
| H5 | EFA | 1d | 50 | 4 | 10 | 18 | +108.8 | -47.4 | +1.495 | 0.074 | fail |
| H5 | EFA | 1d | 50 | 8 | 7 | 14 | +244.6 | +52.3 | +1.563 | 0.0702 | fail |
| H5 | EFA | 1d | 50 | 16 | 3 | 14 | -29.0 | +66.4 | -0.392 | 0.644 | fail |
| H5 | GLD | 1d | 20 | 4 | 22 | 25 | +16.7 | -60.3 | +1.034 | 0.154 | fail |
| H5 | GLD | 1d | 20 | 8 | 17 | 22 | -164.3 | -53.3 | -0.881 | 0.807 | fail |
| H5 | GLD | 1d | 20 | 16 | 14 | 16 | -344.8 | -116.7 | -1.427 | 0.918 | fail |
| H5 | GLD | 1d | 50 | 4 | 15 | 18 | -62.6 | -105.9 | +0.497 | 0.312 | fail |
| H5 | GLD | 1d | 50 | 8 | 12 | 15 | -125.0 | -77.3 | -0.273 | 0.606 | fail |
| H5 | GLD | 1d | 50 | 16 | 10 | 10 | -184.3 | -165.0 | -0.096 | 0.538 | fail |
| H5 | IEF | 1d | 20 | 4 | 18 | 40 | -8.3 | -10.9 | +0.129 | 0.449 | fail |
| H5 | IEF | 1d | 20 | 8 | 14 | 32 | -31.7 | -16.7 | -0.385 | 0.648 | fail |
| H5 | IEF | 1d | 20 | 16 | 11 | 26 | -22.7 | -50.6 | +0.463 | 0.324 | fail |
| H5 | IEF | 1d | 50 | 4 | 11 | 30 | +18.2 | -5.6 | +0.827 | 0.209 | fail |
| H5 | IEF | 1d | 50 | 8 | 10 | 24 | -17.1 | -20.9 | +0.080 | 0.469 | fail |
| H5 | IEF | 1d | 50 | 16 | 7 | 22 | -13.3 | -15.9 | +0.032 | 0.487 | fail |
| H5 | IWM | 1d | 20 | 4 | 40 | 31 | -27.3 | -153.7 | +1.119 | 0.134 | fail |
| H5 | IWM | 1d | 20 | 8 | 33 | 28 | +60.5 | -186.0 | +1.500 | 0.0704 | fail |
| H5 | IWM | 1d | 20 | 16 | 22 | 19 | +112.3 | -265.5 | +1.937 | 0.0315 | fail |
| H5 | IWM | 1d | 50 | 4 | 27 | 20 | -61.6 | -124.0 | +0.383 | 0.352 | fail |
| H5 | IWM | 1d | 50 | 8 | 23 | 19 | +45.6 | -138.5 | +0.876 | 0.194 | fail |
| H5 | IWM | 1d | 50 | 16 | 13 | 12 | -15.2 | +35.2 | -0.174 | 0.568 | fail |
| H5 | QQQ | 1d | 20 | 4 | 34 | 50 | -50.0 | -72.3 | +0.288 | 0.387 | fail |
| H5 | QQQ | 1d | 20 | 8 | 30 | 38 | -145.8 | -1.9 | -1.529 | 0.934 | fail |
| H5 | QQQ | 1d | 20 | 16 | 22 | 29 | -183.2 | -97.4 | -0.540 | 0.704 | fail |
| H5 | QQQ | 1d | 50 | 4 | 17 | 30 | -63.0 | -62.4 | -0.006 | 0.502 | fail |
| H5 | QQQ | 1d | 50 | 8 | 15 | 26 | -216.5 | -32.0 | -1.504 | 0.926 | fail |
| H5 | QQQ | 1d | 50 | 16 | 12 | 16 | -198.2 | -192.4 | -0.030 | 0.512 | fail |
| H5 | SPY | 1d | 20 | 4 | 49 | 48 | -50.0 | -6.7 | -0.842 | 0.799 | fail |
| H5 | SPY | 1d | 20 | 8 | 37 | 36 | -57.2 | -96.3 | +0.471 | 0.319 | fail |
| H5 | SPY | 1d | 20 | 16 | 25 | 31 | -82.3 | -165.6 | +0.748 | 0.229 | fail |
| H5 | SPY | 1d | 50 | 4 | 36 | 29 | -48.8 | -23.3 | -0.372 | 0.644 | fail |
| H5 | SPY | 1d | 50 | 8 | 28 | 27 | +5.4 | -113.2 | +1.370 | 0.0885 | fail |
| H5 | SPY | 1d | 50 | 16 | 21 | 17 | +80.1 | -103.6 | +1.195 | 0.122 | fail |
| H5 | TLT | 1d | 20 | 4 | 18 | 38 | -62.4 | -67.5 | +0.077 | 0.47 | fail |
| H5 | TLT | 1d | 20 | 8 | 15 | 32 | -76.8 | -82.3 | +0.076 | 0.47 | fail |
| H5 | TLT | 1d | 20 | 16 | 12 | 23 | +17.7 | -205.7 | +1.459 | 0.0792 | fail |
| H5 | TLT | 1d | 50 | 4 | 15 | 24 | -93.0 | -52.7 | -0.532 | 0.7 | fail |
| H5 | TLT | 1d | 50 | 8 | 13 | 21 | -48.6 | -50.4 | +0.020 | 0.492 | fail |
| H5 | TLT | 1d | 50 | 16 | 11 | 16 | -3.8 | -233.7 | +1.190 | 0.124 | fail |
| H5 | UUP | 1d | 20 | 4 | 13 | 27 | +12.1 | -31.9 | +1.309 | 0.1 | fail |
| H5 | UUP | 1d | 20 | 8 | 12 | 21 | -49.5 | -50.2 | +0.010 | 0.496 | fail |
| H5 | UUP | 1d | 20 | 16 | 9 | 15 | -111.2 | -67.5 | -0.456 | 0.673 | fail |
| H5 | UUP | 1d | 50 | 4 | 11 | 18 | -17.2 | -35.5 | +0.462 | 0.324 | fail |
| H5 | UUP | 1d | 50 | 8 | 11 | 15 | -67.3 | -41.6 | -0.371 | 0.642 | fail |
| H5 | UUP | 1d | 50 | 16 | 10 | 11 | -135.7 | -99.3 | -0.349 | 0.634 | fail |
| H5 | BTC-USD | 1h | 20 | 4 | 574 | 262 | -8.2 | -11.2 | +0.321 | 0.374 | fail |
| H5 | BTC-USD | 1h | 20 | 8 | 459 | 198 | -3.4 | -13.9 | +0.743 | 0.229 | fail |
| H5 | BTC-USD | 1h | 20 | 16 | 347 | 153 | -25.2 | -13.2 | -0.533 | 0.703 | fail |
| H5 | BTC-USD | 1h | 50 | 4 | 411 | 131 | +2.0 | -14.6 | +1.193 | 0.117 | fail |
| H5 | BTC-USD | 1h | 50 | 8 | 347 | 98 | +3.0 | -3.0 | +0.295 | 0.384 | fail |
| H5 | BTC-USD | 1h | 50 | 16 | 287 | 73 | -9.5 | +22.4 | -0.949 | 0.828 | fail |
| H5 | ETH-USD | 1h | 20 | 4 | 524 | 257 | -7.8 | +5.7 | -1.008 | 0.843 | fail |
| H5 | ETH-USD | 1h | 20 | 8 | 437 | 205 | -11.7 | +28.2 | -2.129 | 0.983 | fail |
| H5 | ETH-USD | 1h | 20 | 16 | 348 | 141 | +0.6 | +23.6 | -0.702 | 0.758 | fail |
| H5 | ETH-USD | 1h | 50 | 4 | 391 | 141 | -10.8 | +17.3 | -1.450 | 0.926 | fail |
| H5 | ETH-USD | 1h | 50 | 8 | 345 | 113 | -16.3 | +39.5 | -2.007 | 0.977 | fail |
| H5 | ETH-USD | 1h | 50 | 16 | 284 | 89 | -24.8 | +31.8 | -1.473 | 0.929 | fail |
| H5 | SOL-USD | 1h | 20 | 4 | 426 | 304 | -23.7 | -12.3 | -0.711 | 0.761 | fail |
| H5 | SOL-USD | 1h | 20 | 8 | 342 | 228 | -36.4 | -18.7 | -0.745 | 0.772 | fail |
| H5 | SOL-USD | 1h | 20 | 16 | 247 | 192 | -19.7 | +21.3 | -1.059 | 0.855 | fail |
| H5 | SOL-USD | 1h | 50 | 4 | 323 | 172 | -21.0 | -13.0 | -0.427 | 0.665 | fail |
| H5 | SOL-USD | 1h | 50 | 8 | 268 | 130 | -19.8 | +6.5 | -0.906 | 0.817 | fail |
| H5 | SOL-USD | 1h | 50 | 16 | 212 | 113 | -16.8 | +26.7 | -0.866 | 0.806 | fail |
| H5 | XRP-USD | 1h | 20 | 4 | 294 | 141 | +0.5 | -14.7 | +0.803 | 0.211 | fail |
| H5 | XRP-USD | 1h | 20 | 8 | 244 | 114 | +11.9 | -14.9 | +0.918 | 0.18 | fail |
| H5 | XRP-USD | 1h | 20 | 16 | 179 | 73 | +8.5 | -57.3 | +1.137 | 0.129 | fail |
| H5 | XRP-USD | 1h | 50 | 4 | 225 | 75 | -8.4 | -10.5 | +0.076 | 0.47 | fail |
| H5 | XRP-USD | 1h | 50 | 8 | 193 | 60 | -19.0 | -28.4 | +0.214 | 0.415 | fail |
| H5 | XRP-USD | 1h | 50 | 16 | 162 | 50 | +7.2 | -106.2 | +1.377 | 0.0863 | fail |
| H6 | BTC-USD | 1d | – | – | 65 | 294 | -44.7 | -2.8 | -0.714 | 0.761 | fail |
| H6 | DBC | 1d | – | – | 153 | 1040 | +2.8 | +7.7 | -0.331 | 0.63 | fail |
| H6 | EEM | 1d | – | – | 145 | 1182 | +10.5 | +8.9 | +0.081 | 0.468 | fail |
| H6 | EFA | 1d | – | – | 169 | 1262 | +3.5 | +8.2 | -0.302 | 0.619 | fail |
| H6 | ETH-USD | 1d | – | – | 74 | 294 | -10.5 | +12.8 | -0.273 | 0.607 | fail |
| H6 | GLD | 1d | – | – | 168 | 1101 | +5.0 | +8.0 | -0.212 | 0.584 | fail |
| H6 | IEF | 1d | – | – | 147 | 1218 | +1.8 | +2.4 | -0.118 | 0.547 | fail |
| H6 | IWM | 1d | – | – | 224 | 1324 | -6.9 | +5.0 | -0.680 | 0.752 | fail |
| H6 | QQQ | 1d | – | – | 233 | 1386 | +1.4 | +15.3 | -0.774 | 0.78 | fail |
| H6 | SOL-USD | 1d | – | – | 62 | 284 | -41.4 | +33.1 | -0.641 | 0.738 | fail |
| H6 | SPY | 1d | – | – | 306 | 1695 | -5.5 | +6.7 | -1.163 | 0.877 | fail |
| H6 | TLT | 1d | – | – | 182 | 1218 | +13.2 | +1.2 | +1.206 | 0.115 | fail |
| H6 | UUP | 1d | – | – | 120 | 987 | -2.6 | +0.3 | -0.399 | 0.655 | fail |
| H6 | XRP-USD | 1d | – | – | 50 | 178 | +23.1 | -29.1 | +0.496 | 0.311 | fail |
| H7 | BTC-USD | 15m | 20 | 4 | 4043 | 4162 | -1.1 | +1.2 | -1.821 | 0.0686 | fail |
| H7 | BTC-USD | 15m | 20 | 8 | 3222 | 3289 | -1.2 | +1.7 | -1.506 | 0.132 | fail |
| H7 | BTC-USD | 15m | 20 | 16 | 2326 | 2440 | +0.4 | +3.1 | -0.885 | 0.376 | fail |
| H7 | BTC-USD | 15m | 50 | 4 | 2458 | 2402 | -0.9 | +1.0 | -1.071 | 0.284 | fail |
| H7 | BTC-USD | 15m | 50 | 8 | 2022 | 1953 | +0.9 | +1.5 | -0.203 | 0.839 | fail |
| H7 | BTC-USD | 15m | 50 | 16 | 1580 | 1553 | +1.1 | +0.6 | +0.116 | 0.907 | fail |
| H7 | ETH-USD | 15m | 20 | 4 | 3941 | 3814 | -0.8 | -0.8 | -0.015 | 0.988 | fail |
| H7 | ETH-USD | 15m | 20 | 8 | 3145 | 3078 | -1.5 | -2.2 | +0.220 | 0.825 | fail |
| H7 | ETH-USD | 15m | 20 | 16 | 2327 | 2333 | -1.5 | -5.7 | +0.922 | 0.357 | fail |
| H7 | ETH-USD | 15m | 50 | 4 | 2350 | 2160 | -2.2 | -0.6 | -0.551 | 0.582 | fail |
| H7 | ETH-USD | 15m | 50 | 8 | 1945 | 1816 | -2.6 | -2.4 | -0.045 | 0.964 | fail |
| H7 | ETH-USD | 15m | 50 | 16 | 1540 | 1465 | -3.3 | -4.5 | +0.204 | 0.838 | fail |
| H7 | DBC | 1d | 20 | 4 | 260 | 437 | -27.9 | -23.2 | -0.246 | 0.806 | fail |
| H7 | DBC | 1d | 20 | 8 | 208 | 316 | -45.6 | -41.0 | -0.142 | 0.887 | fail |
| H7 | DBC | 1d | 20 | 16 | 158 | 214 | -44.0 | -56.6 | +0.240 | 0.81 | fail |
| H7 | DBC | 1d | 50 | 4 | 164 | 280 | -43.1 | -38.2 | -0.198 | 0.843 | fail |
| H7 | DBC | 1d | 50 | 8 | 131 | 198 | -83.5 | -68.2 | -0.365 | 0.716 | fail |
| H7 | DBC | 1d | 50 | 16 | 108 | 150 | -57.8 | -89.3 | +0.500 | 0.618 | fail |
| H7 | EEM | 1d | 20 | 4 | 282 | 520 | -2.3 | +14.1 | -0.737 | 0.462 | fail |
| H7 | EEM | 1d | 20 | 8 | 230 | 371 | -0.9 | +17.1 | -0.515 | 0.607 | fail |
| H7 | EEM | 1d | 20 | 16 | 175 | 252 | -51.2 | +1.1 | -0.881 | 0.379 | fail |
| H7 | EEM | 1d | 50 | 4 | 201 | 343 | +4.9 | +15.5 | -0.385 | 0.7 | fail |
| H7 | EEM | 1d | 50 | 8 | 166 | 252 | -23.2 | +7.2 | -0.709 | 0.479 | fail |
| H7 | EEM | 1d | 50 | 16 | 128 | 186 | -64.4 | -8.5 | -0.840 | 0.402 | fail |
| H7 | EFA | 1d | 20 | 4 | 296 | 568 | +3.8 | +15.6 | -0.676 | 0.5 | fail |
| H7 | EFA | 1d | 20 | 8 | 251 | 417 | +15.3 | +8.7 | +0.249 | 0.803 | fail |
| H7 | EFA | 1d | 20 | 16 | 194 | 279 | +60.6 | -6.7 | +1.550 | 0.122 | fail |
| H7 | EFA | 1d | 50 | 4 | 206 | 387 | -0.1 | +23.5 | -1.159 | 0.247 | fail |
| H7 | EFA | 1d | 50 | 8 | 177 | 289 | +12.6 | +2.9 | +0.308 | 0.758 | fail |
| H7 | EFA | 1d | 50 | 16 | 148 | 202 | +17.6 | -8.3 | +0.542 | 0.588 | fail |
| H7 | GLD | 1d | 20 | 4 | 258 | 462 | -6.3 | -16.1 | +0.565 | 0.573 | fail |
| H7 | GLD | 1d | 20 | 8 | 214 | 339 | -26.8 | -9.0 | -0.625 | 0.533 | fail |
| H7 | GLD | 1d | 20 | 16 | 164 | 232 | -19.2 | +4.9 | -0.547 | 0.585 | fail |
| H7 | GLD | 1d | 50 | 4 | 155 | 281 | -18.7 | -23.2 | +0.199 | 0.842 | fail |
| H7 | GLD | 1d | 50 | 8 | 129 | 208 | -39.6 | -8.1 | -0.799 | 0.425 | fail |
| H7 | GLD | 1d | 50 | 16 | 104 | 156 | -21.1 | -24.0 | +0.052 | 0.959 | fail |
| H7 | IEF | 1d | 20 | 4 | 307 | 522 | -13.9 | +0.3 | -2.446 | 0.0147 | fail |
| H7 | IEF | 1d | 20 | 8 | 248 | 383 | -15.1 | -2.5 | -1.310 | 0.191 | fail |
| H7 | IEF | 1d | 20 | 16 | 193 | 260 | -25.4 | -8.4 | -1.088 | 0.277 | fail |
| H7 | IEF | 1d | 50 | 4 | 185 | 314 | -7.6 | -4.0 | -0.460 | 0.646 | fail |
| H7 | IEF | 1d | 50 | 8 | 153 | 236 | -14.7 | -5.9 | -0.705 | 0.481 | fail |
| H7 | IEF | 1d | 50 | 16 | 126 | 172 | -21.4 | -12.5 | -0.464 | 0.643 | fail |
| H7 | IWM | 1d | 20 | 4 | 439 | 550 | -11.4 | +1.7 | -0.724 | 0.469 | fail |
| H7 | IWM | 1d | 20 | 8 | 347 | 401 | -8.0 | -5.0 | -0.104 | 0.918 | fail |
| H7 | IWM | 1d | 20 | 16 | 246 | 272 | -1.7 | -7.7 | +0.127 | 0.899 | fail |
| H7 | IWM | 1d | 50 | 4 | 288 | 344 | -5.6 | -10.4 | +0.196 | 0.845 | fail |
| H7 | IWM | 1d | 50 | 8 | 228 | 255 | -4.1 | -5.5 | +0.039 | 0.969 | fail |
| H7 | IWM | 1d | 50 | 16 | 175 | 190 | -16.2 | +11.3 | -0.469 | 0.64 | fail |
| H7 | QQQ | 1d | 20 | 4 | 478 | 610 | -3.8 | +10.2 | -0.820 | 0.413 | fail |
| H7 | QQQ | 1d | 20 | 8 | 377 | 452 | -17.6 | +20.2 | -1.278 | 0.202 | fail |
| H7 | QQQ | 1d | 20 | 16 | 265 | 297 | +5.5 | +6.8 | -0.027 | 0.979 | fail |
| H7 | QQQ | 1d | 50 | 4 | 339 | 430 | -1.7 | +10.6 | -0.597 | 0.551 | fail |
| H7 | QQQ | 1d | 50 | 8 | 265 | 318 | -17.8 | +14.4 | -0.928 | 0.354 | fail |
| H7 | QQQ | 1d | 50 | 16 | 190 | 222 | -24.0 | -25.7 | +0.030 | 0.976 | fail |
| H7 | SPY | 1d | 20 | 4 | 586 | 770 | -6.5 | +2.7 | -0.826 | 0.409 | fail |
| H7 | SPY | 1d | 20 | 8 | 460 | 552 | -19.1 | +12.8 | -1.651 | 0.0991 | fail |
| H7 | SPY | 1d | 20 | 16 | 321 | 370 | -14.6 | +14.3 | -0.938 | 0.349 | fail |
| H7 | SPY | 1d | 50 | 4 | 416 | 525 | -4.8 | -0.2 | -0.332 | 0.74 | fail |
| H7 | SPY | 1d | 50 | 8 | 337 | 376 | -25.5 | +8.6 | -1.472 | 0.142 | fail |
| H7 | SPY | 1d | 50 | 16 | 242 | 265 | -1.9 | +0.4 | -0.064 | 0.949 | fail |
| H7 | TLT | 1d | 20 | 4 | 316 | 506 | -19.8 | +14.5 | -2.795 | 0.00533 | fail |
| H7 | TLT | 1d | 20 | 8 | 257 | 374 | -25.2 | +9.8 | -1.888 | 0.0595 | fail |
| H7 | TLT | 1d | 20 | 16 | 202 | 256 | -14.3 | +1.5 | -0.508 | 0.611 | fail |
| H7 | TLT | 1d | 50 | 4 | 193 | 298 | -23.1 | +5.9 | -1.727 | 0.0848 | fail |
| H7 | TLT | 1d | 50 | 8 | 165 | 231 | -26.6 | +6.9 | -1.402 | 0.162 | fail |
| H7 | TLT | 1d | 50 | 16 | 136 | 174 | -42.4 | +0.8 | -1.125 | 0.262 | fail |
| H7 | UUP | 1d | 20 | 4 | 211 | 426 | +5.4 | +2.0 | +0.411 | 0.681 | fail |
| H7 | UUP | 1d | 20 | 8 | 174 | 319 | +11.8 | +7.7 | +0.328 | 0.743 | fail |
| H7 | UUP | 1d | 20 | 16 | 138 | 208 | +26.8 | +7.0 | +0.903 | 0.367 | fail |
| H7 | UUP | 1d | 50 | 4 | 129 | 263 | -2.5 | +5.9 | -0.727 | 0.468 | fail |
| H7 | UUP | 1d | 50 | 8 | 111 | 194 | +1.7 | +2.6 | -0.056 | 0.956 | fail |
| H7 | UUP | 1d | 50 | 16 | 92 | 140 | -0.8 | -9.0 | +0.303 | 0.762 | fail |
| H7 | BTC-USD | 1h | 20 | 4 | 2926 | 2679 | +0.4 | +1.1 | -0.193 | 0.847 | fail |
| H7 | BTC-USD | 1h | 20 | 8 | 2332 | 2184 | +0.5 | -0.2 | +0.150 | 0.881 | fail |
| H7 | BTC-USD | 1h | 20 | 16 | 1732 | 1666 | -0.3 | -2.5 | +0.269 | 0.788 | fail |
| H7 | BTC-USD | 1h | 50 | 4 | 1741 | 1566 | +2.4 | +2.5 | -0.028 | 0.978 | fail |
| H7 | BTC-USD | 1h | 50 | 8 | 1436 | 1296 | +2.7 | +0.9 | +0.254 | 0.799 | fail |
| H7 | BTC-USD | 1h | 50 | 16 | 1144 | 1053 | +5.1 | -2.4 | +0.697 | 0.486 | fail |
| H7 | ETH-USD | 1h | 20 | 4 | 2812 | 2722 | +1.8 | -1.5 | +0.728 | 0.467 | fail |
| H7 | ETH-USD | 1h | 20 | 8 | 2290 | 2211 | +0.7 | -2.8 | +0.507 | 0.612 | fail |
| H7 | ETH-USD | 1h | 20 | 16 | 1719 | 1691 | +5.8 | -5.9 | +1.075 | 0.282 | fail |
| H7 | ETH-USD | 1h | 50 | 4 | 1654 | 1563 | +5.8 | +0.4 | +0.849 | 0.396 | fail |
| H7 | ETH-USD | 1h | 50 | 8 | 1378 | 1307 | +2.6 | -3.2 | +0.613 | 0.54 | fail |
| H7 | ETH-USD | 1h | 50 | 16 | 1100 | 1071 | +5.3 | -5.3 | +0.743 | 0.458 | fail |
| H7 | SOL-USD | 1h | 20 | 4 | 2780 | 2878 | -7.7 | +2.2 | -1.734 | 0.083 | fail |
| H7 | SOL-USD | 1h | 20 | 8 | 2237 | 2325 | -7.3 | +2.1 | -1.067 | 0.286 | fail |
| H7 | SOL-USD | 1h | 20 | 16 | 1661 | 1723 | -10.2 | -2.8 | -0.508 | 0.611 | fail |
| H7 | SOL-USD | 1h | 50 | 4 | 1645 | 1682 | -7.4 | +0.8 | -1.050 | 0.294 | fail |
| H7 | SOL-USD | 1h | 50 | 8 | 1351 | 1395 | -5.6 | +4.6 | -0.862 | 0.389 | fail |
| H7 | SOL-USD | 1h | 50 | 16 | 1077 | 1108 | -4.5 | -4.9 | +0.020 | 0.984 | fail |
| H7 | XRP-USD | 1h | 20 | 4 | 1655 | 1656 | -4.1 | +1.5 | -0.886 | 0.376 | fail |
| H7 | XRP-USD | 1h | 20 | 8 | 1351 | 1349 | -7.0 | -1.7 | -0.561 | 0.575 | fail |
| H7 | XRP-USD | 1h | 20 | 16 | 994 | 1017 | -23.9 | -14.2 | -0.645 | 0.519 | fail |
| H7 | XRP-USD | 1h | 50 | 4 | 969 | 912 | +0.1 | -0.9 | +0.105 | 0.916 | fail |
| H7 | XRP-USD | 1h | 50 | 8 | 805 | 767 | -9.8 | -7.1 | -0.192 | 0.848 | fail |
| H7 | XRP-USD | 1h | 50 | 16 | 629 | 605 | -16.2 | -25.6 | +0.436 | 0.663 | fail |

## F33. Sweep diagnostic on the stop-outs of #3214 and #4027 (P19.0): 11 of 207 stop-outs (5 %) were wick-through sweeps; the declared swing-stop variant makes IS worse for both

*(2026-12-31, Phase 19's P19.0, the owner's spec. Declared in RESEARCH_BACKLOG B18 before computing. `sweep_diag.py --write --record`; tables `sweep_diag` and `sweep_stopouts`; shown on the forward-trade autopsy panel.)*

**What was measured.**
- **Trades:** every stop-out of #3214 (ETH 1h) and #4027 (BTC 1h) in their pinned IS and OOS windows, and in their paper forward trades. That is 207 stop-outs.
- **Stop-bar type:** each stop bar was typed against the extreme of the 20 bars before it.
- **Return to entry:** whether price came back to the entry price within 1, 2 and 4 times the trade's holding time.

**Stop-outs.**
- **Types across all 207:**
  - no_break: 49. The fixed ATR stop sat inside the swing.
  - sweep: 11, beyond the 20-bar extreme by less than 0.3 ATR and closing back inside.
  - deep_wick: 40, beyond by 0.3 ATR or more and closing back inside.
  - body_close: 107, a full-body close beyond.
- **Most stop-outs are not sweeps:** about half are full-body closes through the level.
- **Return to entry:** over the 202 historical stop-outs, price came back within 1x / 2x / 4x the holding time in 34% / 48% / 54% of cases.
  - This is a description, not an edge. No comparison set was declared, and a random price path also revisits a nearby price often.

**The declared variant** (one trial per strategy; candidates #7301 and #7302, filter_of the parents, `passed = 0`):
- The stop sits 0.5 ATR beyond the 20-bar swing extreme, instead of the fixed ATR stop.
- The variant's median stop distance was 4.9 ATR for #3214 (fixed: 2.31) and 5.7 ATR for #4027 (fixed: 3.2).
- Wider stops mean longer holds and fewer trades.
- **IS:** the variant turns both strategies' gains into losses.
  - #3214: SR/trade +0.065 becomes -0.019 (net +1,279 becomes -415).
  - #4027: SR/trade +0.160 becomes -0.035 (net +3,218 becomes -446).
- **OOS:**
  - #3214: SR/trade +0.213 becomes +0.321, on 36 trades instead of 50.
  - #4027: SR/trade +0.243 becomes +0.248, but net falls from +1,929 to +928 on 21 trades instead of 43.
- **Paper:** 5 and 2 trades, far too few to read.
- Neither variant passes the optimizer's IS gates.
- #3214's better OOS on the trial that fails IS is the pattern A2 and A1 exist to discount. It is not evidence.

**What it means.**
- These two strategies' stops are mostly hit by real moves through the level (body closes), not by brief sweeps.
- Moving the stop beyond the swing does not rescue them: in-sample both get worse.
- This P19.0 result does not count for or against P19.1's hypotheses, which test sweeps as entry events on all bars, not as stop-outs.

**Consequence.**
- The forward tests are unchanged: #3214, #4027 and #5833, with their parameters and clocks.
- A2's N is now 901 for smrt_v41 ETH 1h and 301 for core BTC 1h.
- Using the swing stop anywhere would need its own registration and the adversary.
- P19.1 (the sweep event ledger) is queued for the owner's go.

| strategy | window | stop-outs | no break | sweep | deep wick | body close | sweep share | back to entry 1x / 2x / 4x |
|---|---|---|---|---|---|---|---|---|
| smrt-v41-eth-3214 | IS | 80 | 23 | 5 | 13 | 39 | 6% | 32% / 46% / 56% |
| smrt-v41-eth-3214 | OOS | 32 | 6 | 2 | 7 | 17 | 6% | 34% / 50% / 53% |
| smrt-v41-eth-3214 | forward (paper) | 3 | 2 | 0 | 0 | 1 | 0% | 0% / 0% / 33% |
| core-btc-4027 | IS | 66 | 12 | 3 | 16 | 35 | 5% | 36% / 48% / 53% |
| core-btc-4027 | OOS | 24 | 5 | 1 | 4 | 14 | 4% | 29% / 46% / 54% |
| core-btc-4027 | forward (paper) | 2 | 1 | 0 | 0 | 1 | 0% | 50% / 50% / 50% |

| strategy | window | trades | stop-outs | net $ | PF | SR/trade | variant trades | variant stop-outs | variant net $ | variant PF | variant SR/trade |
|---|---|---|---|---|---|---|---|---|---|---|---|
| smrt-v41-eth-3214 | IS | 112 | 80 | +1279 | 1.15 | +0.065 | 91 | 60 | -415 | 0.94 | -0.019 |
| smrt-v41-eth-3214 | OOS | 50 | 32 | +2308 | 1.62 | +0.213 | 36 | 16 | +2471 | 2.12 | +0.321 |
| smrt-v41-eth-3214 | forward (paper) | 5 | 3 | +296 | 1.87 | +0.262 | 2 | 0 | +643 | – | +104.979 |
| core-btc-4027 | IS | 108 | 66 | +3218 | 1.41 | +0.160 | 67 | 48 | -446 | 0.91 | -0.035 |
| core-btc-4027 | OOS | 43 | 24 | +1929 | 1.64 | +0.243 | 21 | 12 | +928 | 1.68 | +0.248 |
| core-btc-4027 | forward (paper) | 2 | 2 | -212 | 0.00 | -117.907 | 1 | 1 | -103 | 0.00 | – |

## F32. POC retest on Nasdaq (P18.6; QQQ and the 5 largest Nasdaq stocks, 5m SIP bars 2016-2026): 0 of 54 pass; QQQ's H8 fails

*(2026-12-31, the owner's request after F31. Declared in RESEARCH_BACKLOG B17 before computing. `poc_nasdaq.py --run`, which uses poc_events.py's B16 rules in bars; table `poc_tests_nasdaq`.)*

**What was tested.**
- **Rules:** B16's, unchanged in bars, on B14's 5-minute SIP bars. Ranges, breakouts and setups stay inside one regular session, and a setup ends at the close.
- **Events:** 222-280 POC retests per symbol over 11 years, 173-230 of them first retests. A whole range, breakout and retest seldom fits in one session.
- **Pass bar:** p < 0.05 / 372, counting every test in the family.

**Result.** 0 of 54 pass.
- **6 of 54 are untestable:** H10 at +16 bars on every symbol, where at most one later retest has an outcome before the close. They count as tests in the family's N all the same.
- **H8 (POC retest > the setup's own continuation).** For QQQ: +4: -2.29 vs -0.04 bp (p 0.69), +8: +1.77 vs +0.09 bp (p 0.39), +16: +2.94 vs +0.97 bp (p 0.42).
  - 10 of 18 H8 rows have the stated sign.
  - The smallest p in the table is MSFT H8 at +16 bars, p 0.030 (n 54). That is about 226 times the bar.
  - At +16 bars only 54-68 events per symbol have an outcome before the close.
- **H9 (POC vs VWAP, two-sided)** and **H10 (first retest > later)** have nothing near the bar either. H10's later-retest groups are only 10-27 events per symbol at +4 and +8 bars.

**What it means.** On Nasdaq's ETF and its five largest stocks, a return to the breakout range's POC is followed by about what the breakout already earns. The crypto pattern (retests doing worse, F31) is not repeated, and neither is any edge.

**Consequence.**
- The B17 gate is not met, so no equity proposal is made.
- The family (VWAP and POC anchors) closes at 372 tests with no pass. Reopening it needs a written case and a new registration, with all 372 counted.

| hyp | symbol | h | n1 | n2 | mean1 (bp) | mean2 (bp) | statistic | p | pass |
|---|---|---|---|---|---|---|---|---|---|
| H8 | AAPL | 4 | 181 | 12559 | +0.63 | +0.48 | +0.059 | 0.476 | fail |
| H8 | AAPL | 8 | 125 | 10049 | +5.71 | +0.25 | +1.061 | 0.144 | fail |
| H8 | AAPL | 16 | 68 | 5916 | +13.90 | -0.33 | +1.734 | 0.0415 | fail |
| H8 | AMZN | 4 | 180 | 11658 | +2.52 | +0.04 | +0.800 | 0.212 | fail |
| H8 | AMZN | 8 | 131 | 9268 | +6.17 | -0.08 | +1.014 | 0.155 | fail |
| H8 | AMZN | 16 | 64 | 5479 | +11.43 | +0.34 | +0.803 | 0.211 | fail |
| H8 | GOOGL | 4 | 178 | 11710 | -2.04 | -0.18 | -0.776 | 0.781 | fail |
| H8 | GOOGL | 8 | 134 | 9437 | -0.19 | -0.12 | -0.016 | 0.506 | fail |
| H8 | GOOGL | 16 | 66 | 5604 | +0.30 | +0.25 | +0.006 | 0.498 | fail |
| H8 | MSFT | 4 | 163 | 11094 | -2.32 | +0.02 | -0.872 | 0.809 | fail |
| H8 | MSFT | 8 | 124 | 8814 | -0.32 | -0.25 | -0.018 | 0.507 | fail |
| H8 | MSFT | 16 | 54 | 5205 | +12.38 | -0.52 | +1.874 | 0.0304 | fail |
| H8 | NVDA | 4 | 142 | 10842 | -2.25 | +0.90 | -0.510 | 0.695 | fail |
| H8 | NVDA | 8 | 100 | 8548 | -2.55 | +1.60 | -0.767 | 0.778 | fail |
| H8 | NVDA | 16 | 48 | 4947 | -16.64 | +2.00 | -1.336 | 0.909 | fail |
| H8 | QQQ | 4 | 144 | 11024 | -2.29 | -0.04 | -0.503 | 0.692 | fail |
| H8 | QQQ | 8 | 98 | 8839 | +1.77 | +0.09 | +0.269 | 0.394 | fail |
| H8 | QQQ | 16 | 46 | 5248 | +2.94 | +0.97 | +0.196 | 0.422 | fail |
| H9 | AAPL | 4 | 181 | 4518 | +0.63 | -0.17 | +0.299 | 0.766 | fail |
| H9 | AAPL | 8 | 125 | 3693 | +5.71 | +0.35 | +1.058 | 0.292 | fail |
| H9 | AAPL | 16 | 68 | 2647 | +13.90 | -0.20 | +1.787 | 0.0783 | fail |
| H9 | AMZN | 4 | 180 | 4279 | +2.52 | -0.05 | +0.831 | 0.407 | fail |
| H9 | AMZN | 8 | 131 | 3503 | +6.17 | -0.03 | +1.018 | 0.311 | fail |
| H9 | AMZN | 16 | 64 | 2553 | +11.43 | +0.19 | +0.829 | 0.41 | fail |
| H9 | GOOGL | 4 | 178 | 4502 | -2.04 | -0.35 | -0.711 | 0.478 | fail |
| H9 | GOOGL | 8 | 134 | 3629 | -0.19 | -0.45 | +0.055 | 0.956 | fail |
| H9 | GOOGL | 16 | 66 | 2653 | +0.30 | +0.15 | +0.018 | 0.985 | fail |
| H9 | MSFT | 4 | 163 | 4516 | -2.32 | +0.09 | -0.904 | 0.367 | fail |
| H9 | MSFT | 8 | 124 | 3666 | -0.32 | -0.28 | -0.009 | 0.992 | fail |
| H9 | MSFT | 16 | 54 | 2644 | +12.38 | +0.15 | +1.940 | 0.0575 | fail |
| H9 | NVDA | 4 | 142 | 4255 | -2.25 | +0.27 | -0.409 | 0.683 | fail |
| H9 | NVDA | 8 | 100 | 3506 | -2.55 | +1.88 | -0.842 | 0.402 | fail |
| H9 | NVDA | 16 | 48 | 2559 | -16.64 | +3.68 | -1.546 | 0.129 | fail |
| H9 | QQQ | 4 | 144 | 4596 | -2.29 | +0.10 | -0.535 | 0.593 | fail |
| H9 | QQQ | 8 | 98 | 3735 | +1.77 | +0.03 | +0.282 | 0.779 | fail |
| H9 | QQQ | 16 | 46 | 2714 | +2.94 | -0.23 | +0.329 | 0.743 | fail |
| H10 | AAPL | 4 | 153 | 28 | +0.68 | +0.38 | +0.054 | 0.479 | fail |
| H10 | AAPL | 8 | 112 | 13 | +6.43 | -0.50 | +0.658 | 0.259 | fail |
| H10 | AAPL | 16 | 67 | 1 | +13.96 | +9.28 | – | – | n/a |
| H10 | AMZN | 4 | 153 | 27 | +3.21 | -1.45 | +0.724 | 0.236 | fail |
| H10 | AMZN | 8 | 121 | 10 | +7.38 | -8.48 | +1.555 | 0.0663 | fail |
| H10 | AMZN | 16 | 63 | 1 | +11.48 | +8.06 | – | – | n/a |
| H10 | GOOGL | 4 | 147 | 31 | -2.06 | -1.94 | -0.022 | 0.509 | fail |
| H10 | GOOGL | 8 | 120 | 14 | +1.68 | -16.24 | +1.038 | 0.158 | fail |
| H10 | GOOGL | 16 | 65 | 1 | -0.04 | +22.48 | – | – | n/a |
| H10 | MSFT | 4 | 132 | 31 | -1.71 | -4.94 | +0.461 | 0.324 | fail |
| H10 | MSFT | 8 | 111 | 13 | -0.79 | +3.70 | -0.317 | 0.622 | fail |
| H10 | MSFT | 16 | 53 | 1 | +12.60 | +0.73 | – | – | n/a |
| H10 | NVDA | 4 | 115 | 27 | +5.15 | -33.76 | +1.473 | 0.0761 | fail |
| H10 | NVDA | 8 | 89 | 11 | +0.21 | -24.89 | +1.847 | 0.0428 | fail |
| H10 | NVDA | 16 | 48 | 0 | -16.64 | – | – | – | n/a |
| H10 | QQQ | 4 | 120 | 24 | +1.18 | -19.63 | +0.940 | 0.178 | fail |
| H10 | QQQ | 8 | 87 | 11 | +4.20 | -17.47 | +1.438 | 0.0852 | fail |
| H10 | QQQ | 16 | 45 | 1 | +3.38 | -16.84 | – | – | n/a |

## F31. POC retest after a consolidation breakout (P18.5, the owner's second anchor): 0 of 18 pass; H8 fails on both pairs, and the retests do worse than the breakout itself

*(The family's later rows: F32, the same study on Nasdaq; F36, the historical POC stack, whose H11a, H11b and H12 sit in `poc_tests` beside the rows below.)*

*(2026-12-31, the owner's amendment to P18.2. Declared in RESEARCH_BACKLOG B16 before computing. `poc_events.py --run`; tables `poc_events` and `poc_tests`.)*

**What was tested.**
- **Data:** 15m BTC-USD and ETH-USD, 2025-01-01 to 2026-12-29.
- **Range:** a mechanical consolidation, the longest window of 16 bars or more ending within the last 96 bars, with ADX(14) < 20 on every bar and a width under 3 ATR.
- **Profile:** a fixed-range volume profile in 20 bps bins, giving the POC and a 70 % value area.
- **Breakout:** 2 closes at least 1 ATR beyond the range's edge.
- **Event:** the first return to within 0.15 ATR of the POC, and later returns after a re-arm.
- **Pass bar:** p < 0.05 / 318, counting every VWAP-family test.

**Events.**
- BTC: 505 retests (297 first). ETH: 464 retests (257 first).
- Ranges averaged 21.5 bars. Breakout impulses averaged 3.9 ATR on BTC and 4.3 ATR on ETH.
- Price closed back through the POC within 4 hours after about 80 % of retests: "POC held" was 20-21 %.

**Result.** 0 of 18 pass.
- **H8 (POC retest > the breakout's own continuation):** the sign is wrong at every horizon on both pairs.
  - BTC: retests −2.5 / −4.2 / −5.6 bp at +4 / +8 / +16 bars, against +0.4 / +0.6 / +0.3 bp for setup bars.
  - ETH: −6.3 / −11.8 / −4.8 bp, against about 0.
  - One-sided p values are 0.70-0.96.
- **H9 (POC retest vs VWAP touch, two-sided):** the smallest p is 0.032 (ETH at +8 bars), and the POC retests come out *worse*. That is 200 times the bar.
- **H10 (first retest > later ones):** p is 0.27-0.65, with mixed signs.

**What it means.** In these two years, a return to the breakout range's POC tends to precede failure of the breakout, not continuation. The effect is small and not significant. The volume-profile anchor shows no edge, and neither did VWAP (F28-F30).

**Consequence.**
- The P18.3 gate is not met for either anchor, so no strategy family is built.
- The VWAP family, now including the POC anchor, closes at 318 tests with no pass.
- Reopening it needs a written case in DECISION_LOG and a new registration, with all 318 counted.

**Notes.**
- **Hand check:** two events were recomputed independently and match. The checks covered the range rules, the breakout closes, the POC (re-estimated by sampling each bar's volume at 400 points), the zone and the return.
- **Setups:** a setup lives up to 96 bars and blocks new breakouts while it is active. Setups were active on about 46 % of bars.
- **My readings in B16:** H8's baseline is the setup's own bars, H1's construction. H9 compares against the pooled B12 VWAP events.

| hyp | pair | h | n1 | n2 | mean1 (bp) | mean2 (bp) | statistic | p | pass |
|---|---|---|---|---|---|---|---|---|---|
| H8 | BTC | 4 | 488 | 32896 | -2.51 | +0.42 | -1.164 | 0.878 | fail |
| H8 | BTC | 8 | 439 | 32892 | -4.18 | +0.60 | -1.230 | 0.891 | fail |
| H8 | BTC | 16 | 372 | 32884 | -5.57 | +0.32 | -0.963 | 0.832 | fail |
| H8 | ETH | 4 | 443 | 31697 | -6.26 | -0.15 | -1.793 | 0.963 | fail |
| H8 | ETH | 8 | 397 | 31697 | -11.83 | -0.33 | -1.762 | 0.961 | fail |
| H8 | ETH | 16 | 347 | 31694 | -4.79 | -0.03 | -0.521 | 0.699 | fail |
| H9 | BTC | 4 | 488 | 3395 | -2.51 | +0.21 | -1.041 | 0.298 | fail |
| H9 | BTC | 8 | 439 | 2752 | -4.18 | +1.20 | -1.358 | 0.175 | fail |
| H9 | BTC | 16 | 372 | 2087 | -5.57 | +1.90 | -1.222 | 0.222 | fail |
| H9 | ETH | 4 | 443 | 3495 | -6.26 | +0.88 | -2.016 | 0.0443 | fail |
| H9 | ETH | 8 | 397 | 2825 | -11.83 | +2.34 | -2.146 | 0.0324 | fail |
| H9 | ETH | 16 | 347 | 2074 | -4.79 | +1.66 | -0.710 | 0.478 | fail |
| H10 | BTC | 4 | 297 | 191 | -2.64 | -2.31 | -0.068 | 0.527 | fail |
| H10 | BTC | 8 | 294 | 145 | -5.19 | -2.15 | -0.390 | 0.652 | fail |
| H10 | BTC | 16 | 288 | 84 | -4.91 | -7.83 | +0.197 | 0.422 | fail |
| H10 | ETH | 4 | 256 | 187 | -5.24 | -7.66 | +0.359 | 0.36 | fail |
| H10 | ETH | 8 | 253 | 144 | -12.19 | -11.19 | -0.078 | 0.531 | fail |
| H10 | ETH | 16 | 244 | 103 | -1.77 | -11.95 | +0.616 | 0.269 | fail |

## F30. VWAP bounce on Nasdaq (QQQ and the 5 largest Nasdaq stocks, 5-minute bars, 2016-2026): 0 of 216 pass; QQQ's H1 fails in both event sets

*(2026-12-30, P18.4, the owner's request after F29. Declared in RESEARCH_BACKLOG B14 before any bar was fetched. Bars: `eq_bars_5m` in stocks.db; code: `vwap_nasdaq.py`, which reuses `vwap_events.py`; table `vwap_tests_nasdaq`.)*

**What was tested.** The F28/F29 rules on Nasdaq, in bars.
- **Instruments:** QQQ, plus AAPL, GOOGL, MSFT, NVDA and AMZN.
- **Bars:** Alpaca 5-minute SIP bars (consolidated volume), split-adjusted, regular hours only. 2,763 sessions per symbol.
- **One anchor**, the regular session; H6 does not apply.
- **Two event sets:**
  - **all:** long and short events on every day (B12);
  - **upday:** long events on days up from the 09:30 open (B13).
- **Events per symbol:** about 5,100-5,600 in the "all" set, and 1,700-2,100 long events on up-so-far days.
- **Pass bar:** Bonferroni over every VWAP test so far (84 + 216 = 300), p < 0.000167.

**Result.** 0 of 216 pass.
- **H1:** a pullback to VWAP is followed by about what any bar in the same trend earns. QQQ's H1 p values are 0.43-0.93 in both sets.
- **Across all symbols:** only 11 of 36 H1 rows have the right sign (events beating the trend), fewer than the 18 a coin would give.
- **The smallest p** is 0.009 (AMZN upday H3 at +4 bars), 55 times the bar.
- **Chance check:** 1 of 216 tests fall under p = 0.01, about the 2 that chance alone would give.

**What it means.**
- The idea failed on crypto (F28), on crypto trend days (F29), and now on Nasdaq's ETF and its five largest stocks, with full-market volume and the rules unchanged.
- The idea is that a pullback to VWAP in a trend gives better continuation than the trend itself. Across 300 tests over three looks, no test supports it.
- The five stocks are today's winners, and survivor bias would have flattered them. Even so, nothing shows.

**Consequence.**
- The B14 gate (QQQ H1 plus 3 of 5 stocks) is not met, so no equity strategy is proposed.
- The VWAP family closes at 300 tests. Reopening it needs a written case in DECISION_LOG and a new registration, with all 300 counted as prior trials.
- The bars stay in stocks.db for the record.
- The forward tests, the playbox and the budgets are unchanged.

**Notes.**
- 19-28 sessions per symbol are short. Most are the market's half-days.
- Outcomes that would run past the 16:00 close are dropped.
- ATR runs continuously across sessions, as declared, so the first bar's true range includes the overnight gap.
- Two events were recomputed by hand from raw bars (VWAP, outcome dropped at the close): both match.

| set | hyp | symbol | h | n1 | n2 | mean1 (bp) | mean2 (bp) | statistic | p | pass |
|---|---|---|---|---|---|---|---|---|---|---|
| all | H1 | AAPL | 4 | 4518 | 119379 | -0.17 | +0.24 | -0.950 | 0.829 | fail |
| all | H1 | AAPL | 8 | 3693 | 110404 | +0.35 | +0.46 | -0.159 | 0.563 | fail |
| all | H1 | AAPL | 16 | 2647 | 92660 | -0.20 | +0.62 | -0.718 | 0.764 | fail |
| all | H1 | AMZN | 4 | 4279 | 121531 | -0.05 | +0.31 | -0.724 | 0.765 | fail |
| all | H1 | AMZN | 8 | 3503 | 112457 | -0.03 | +0.63 | -0.833 | 0.798 | fail |
| all | H1 | AMZN | 16 | 2553 | 94513 | +0.19 | +1.16 | -0.713 | 0.762 | fail |
| all | H1 | GOOGL | 4 | 4502 | 119532 | -0.35 | +0.02 | -0.815 | 0.792 | fail |
| all | H1 | GOOGL | 8 | 3629 | 110615 | -0.45 | +0.08 | -0.740 | 0.77 | fail |
| all | H1 | GOOGL | 16 | 2653 | 92966 | +0.15 | +0.16 | -0.010 | 0.504 | fail |
| all | H1 | MSFT | 4 | 4516 | 119777 | +0.09 | +0.09 | -0.000 | 0.5 | fail |
| all | H1 | MSFT | 8 | 3666 | 110998 | -0.28 | +0.15 | -0.657 | 0.744 | fail |
| all | H1 | MSFT | 16 | 2644 | 93492 | +0.15 | +0.30 | -0.136 | 0.554 | fail |
| all | H1 | NVDA | 4 | 4255 | 122514 | +0.27 | +0.43 | -0.230 | 0.591 | fail |
| all | H1 | NVDA | 8 | 3506 | 113465 | +1.88 | +0.85 | +0.946 | 0.172 | fail |
| all | H1 | NVDA | 16 | 2559 | 95435 | +3.68 | +1.79 | +0.992 | 0.161 | fail |
| all | H1 | QQQ | 4 | 4596 | 118901 | +0.10 | +0.23 | -0.357 | 0.64 | fail |
| all | H1 | QQQ | 8 | 3735 | 109953 | +0.03 | +0.41 | -0.675 | 0.75 | fail |
| all | H1 | QQQ | 16 | 2714 | 92078 | -0.23 | +0.64 | -0.891 | 0.814 | fail |
| all | H2 | AAPL | 4 | 2585 | 1933 | -0.86 | +0.76 | -2.031 | 0.979 | fail |
| all | H2 | AAPL | 8 | 2453 | 1240 | +0.09 | +0.87 | -0.600 | 0.726 | fail |
| all | H2 | AAPL | 16 | 2178 | 469 | -0.55 | +1.40 | -0.811 | 0.791 | fail |
| all | H2 | AMZN | 4 | 2482 | 1797 | -0.25 | +0.23 | -0.499 | 0.691 | fail |
| all | H2 | AMZN | 8 | 2372 | 1131 | -0.13 | +0.19 | -0.212 | 0.584 | fail |
| all | H2 | AMZN | 16 | 2119 | 434 | -0.72 | +4.64 | -1.747 | 0.959 | fail |
| all | H2 | GOOGL | 4 | 2571 | 1931 | -0.20 | -0.56 | +0.406 | 0.342 | fail |
| all | H2 | GOOGL | 8 | 2448 | 1181 | -0.06 | -1.25 | +0.904 | 0.183 | fail |
| all | H2 | GOOGL | 16 | 2173 | 480 | +0.38 | -0.91 | +0.512 | 0.304 | fail |
| all | H2 | MSFT | 4 | 2584 | 1932 | -0.31 | +0.63 | -1.055 | 0.854 | fail |
| all | H2 | MSFT | 8 | 2467 | 1199 | -0.53 | +0.23 | -0.607 | 0.728 | fail |
| all | H2 | MSFT | 16 | 2188 | 456 | +0.15 | +0.12 | +0.015 | 0.494 | fail |
| all | H2 | NVDA | 4 | 2492 | 1763 | +0.25 | +0.29 | -0.029 | 0.511 | fail |
| all | H2 | NVDA | 8 | 2371 | 1135 | +1.74 | +2.16 | -0.198 | 0.578 | fail |
| all | H2 | NVDA | 16 | 2125 | 434 | +4.07 | +1.75 | +0.571 | 0.284 | fail |
| all | H2 | QQQ | 4 | 2621 | 1975 | +0.09 | +0.11 | -0.031 | 0.512 | fail |
| all | H2 | QQQ | 8 | 2514 | 1221 | +0.30 | -0.52 | +0.773 | 0.22 | fail |
| all | H2 | QQQ | 16 | 2214 | 500 | +0.01 | -1.29 | +0.678 | 0.249 | fail |
| all | H3 | AAPL | 4 | 2647 | 1871 | -0.44 | +0.22 | -0.814 | 0.792 | fail |
| all | H3 | AAPL | 8 | 2267 | 1426 | -0.20 | +1.23 | -1.106 | 0.866 | fail |
| all | H3 | AAPL | 16 | 1680 | 967 | -1.32 | +1.74 | -1.512 | 0.935 | fail |
| all | H3 | AMZN | 4 | 2512 | 1767 | +0.67 | -1.06 | +1.835 | 0.0333 | fail |
| all | H3 | AMZN | 8 | 2140 | 1363 | -0.01 | -0.06 | +0.034 | 0.486 | fail |
| all | H3 | AMZN | 16 | 1609 | 944 | -1.18 | +2.53 | -1.586 | 0.944 | fail |
| all | H3 | GOOGL | 4 | 2552 | 1950 | -0.61 | -0.01 | -0.662 | 0.746 | fail |
| all | H3 | GOOGL | 8 | 2162 | 1467 | -0.85 | +0.14 | -0.753 | 0.774 | fail |
| all | H3 | GOOGL | 16 | 1631 | 1022 | +0.30 | -0.09 | +0.183 | 0.427 | fail |
| all | H3 | MSFT | 4 | 2526 | 1990 | -0.40 | +0.71 | -1.251 | 0.894 | fail |
| all | H3 | MSFT | 8 | 2164 | 1502 | -1.14 | +0.95 | -1.669 | 0.952 | fail |
| all | H3 | MSFT | 16 | 1637 | 1007 | -0.27 | +0.83 | -0.550 | 0.709 | fail |
| all | H3 | NVDA | 4 | 2603 | 1652 | +0.06 | +0.60 | -0.393 | 0.653 | fail |
| all | H3 | NVDA | 8 | 2214 | 1292 | +2.18 | +1.37 | +0.376 | 0.354 | fail |
| all | H3 | NVDA | 16 | 1678 | 881 | +4.78 | +1.58 | +0.914 | 0.18 | fail |
| all | H3 | QQQ | 4 | 2436 | 2160 | +0.04 | +0.16 | -0.180 | 0.571 | fail |
| all | H3 | QQQ | 8 | 2045 | 1690 | -0.12 | +0.22 | -0.327 | 0.628 | fail |
| all | H3 | QQQ | 16 | 1526 | 1188 | -0.41 | +0.00 | -0.248 | 0.598 | fail |
| all | H4 | AAPL | 4 | 2480 | 2038 | -0.32 | +0.02 | -0.421 | 0.663 | fail |
| all | H4 | AAPL | 8 | 2148 | 1545 | -0.13 | +1.02 | -0.925 | 0.823 | fail |
| all | H4 | AAPL | 16 | 1617 | 1030 | -0.18 | -0.24 | +0.033 | 0.487 | fail |
| all | H4 | AMZN | 4 | 2333 | 1946 | -0.42 | +0.40 | -0.866 | 0.807 | fail |
| all | H4 | AMZN | 8 | 2042 | 1461 | -0.64 | +0.83 | -1.016 | 0.845 | fail |
| all | H4 | AMZN | 16 | 1566 | 987 | +0.20 | +0.19 | +0.005 | 0.498 | fail |
| all | H4 | GOOGL | 4 | 2467 | 2035 | +0.48 | -1.36 | +2.055 | 0.02 | fail |
| all | H4 | GOOGL | 8 | 2144 | 1485 | +0.13 | -1.28 | +1.049 | 0.147 | fail |
| all | H4 | GOOGL | 16 | 1636 | 1017 | +0.54 | -0.48 | +0.463 | 0.322 | fail |
| all | H4 | MSFT | 4 | 2494 | 2022 | -0.09 | +0.31 | -0.452 | 0.674 | fail |
| all | H4 | MSFT | 8 | 2178 | 1488 | +0.18 | -0.96 | +0.894 | 0.186 | fail |
| all | H4 | MSFT | 16 | 1660 | 984 | -0.03 | +0.45 | -0.238 | 0.594 | fail |
| all | H4 | NVDA | 4 | 2297 | 1958 | -0.16 | +0.77 | -0.704 | 0.759 | fail |
| all | H4 | NVDA | 8 | 2007 | 1499 | +1.44 | +2.47 | -0.500 | 0.692 | fail |
| all | H4 | NVDA | 16 | 1552 | 1007 | +5.08 | +1.52 | +1.029 | 0.152 | fail |
| all | H4 | QQQ | 4 | 2520 | 2076 | -0.04 | +0.27 | -0.466 | 0.679 | fail |
| all | H4 | QQQ | 8 | 2200 | 1535 | -0.55 | +0.86 | -1.305 | 0.904 | fail |
| all | H4 | QQQ | 16 | 1660 | 1054 | -0.34 | -0.06 | -0.158 | 0.563 | fail |
| all | H5 | AAPL | 4 | 1502 | 1608 | -0.56 | -0.26 | -0.336 | 0.632 | fail |
| all | H5 | AAPL | 8 | 1246 | 1303 | +0.46 | -0.93 | +0.982 | 0.163 | fail |
| all | H5 | AAPL | 16 | 910 | 949 | -0.01 | -2.36 | +1.087 | 0.139 | fail |
| all | H5 | AMZN | 4 | 1453 | 1464 | -1.09 | -0.10 | -0.885 | 0.812 | fail |
| all | H5 | AMZN | 8 | 1187 | 1222 | -0.68 | -0.39 | -0.167 | 0.566 | fail |
| all | H5 | AMZN | 16 | 892 | 900 | -1.29 | +0.59 | -0.678 | 0.751 | fail |
| all | H5 | GOOGL | 4 | 1509 | 1488 | -1.24 | +0.63 | -1.839 | 0.967 | fail |
| all | H5 | GOOGL | 8 | 1256 | 1172 | -3.29 | +1.37 | -2.986 | 0.999 | fail |
| all | H5 | GOOGL | 16 | 959 | 845 | -2.03 | +1.47 | -1.387 | 0.917 | fail |
| all | H5 | MSFT | 4 | 1531 | 1538 | -0.65 | +0.07 | -0.769 | 0.779 | fail |
| all | H5 | MSFT | 8 | 1260 | 1244 | -0.12 | -0.57 | +0.314 | 0.377 | fail |
| all | H5 | MSFT | 16 | 938 | 891 | +0.06 | +1.32 | -0.542 | 0.706 | fail |
| all | H5 | NVDA | 4 | 1477 | 1427 | +1.28 | -0.93 | +1.417 | 0.0782 | fail |
| all | H5 | NVDA | 8 | 1258 | 1157 | +2.12 | +0.35 | +0.795 | 0.213 | fail |
| all | H5 | NVDA | 16 | 936 | 844 | +6.35 | -0.17 | +1.670 | 0.0476 | fail |
| all | H5 | QQQ | 4 | 1493 | 1558 | +0.50 | +0.26 | +0.306 | 0.38 | fail |
| all | H5 | QQQ | 8 | 1216 | 1257 | +1.38 | -0.49 | +1.510 | 0.0655 | fail |
| all | H5 | QQQ | 16 | 908 | 893 | +2.54 | -1.27 | +1.942 | 0.0262 | fail |
| all | H7 | AAPL | 4 | 4518 | – | – | – | -0.012 | 0.404 | fail |
| all | H7 | AAPL | 8 | 3693 | – | – | – | -0.022 | 0.178 | fail |
| all | H7 | AAPL | 16 | 2647 | – | – | – | -0.027 | 0.166 | fail |
| all | H7 | AMZN | 4 | 4279 | – | – | – | -0.004 | 0.79 | fail |
| all | H7 | AMZN | 8 | 3503 | – | – | – | +0.003 | 0.869 | fail |
| all | H7 | AMZN | 16 | 2553 | – | – | – | +0.008 | 0.668 | fail |
| all | H7 | GOOGL | 4 | 4502 | – | – | – | -0.003 | 0.845 | fail |
| all | H7 | GOOGL | 8 | 3629 | – | – | – | +0.012 | 0.478 | fail |
| all | H7 | GOOGL | 16 | 2653 | – | – | – | -0.001 | 0.948 | fail |
| all | H7 | MSFT | 4 | 4516 | – | – | – | +0.016 | 0.274 | fail |
| all | H7 | MSFT | 8 | 3666 | – | – | – | +0.007 | 0.665 | fail |
| all | H7 | MSFT | 16 | 2644 | – | – | – | +0.016 | 0.414 | fail |
| all | H7 | NVDA | 4 | 4255 | – | – | – | +0.001 | 0.948 | fail |
| all | H7 | NVDA | 8 | 3506 | – | – | – | -0.014 | 0.417 | fail |
| all | H7 | NVDA | 16 | 2559 | – | – | – | -0.045 | 0.0215 | fail |
| all | H7 | QQQ | 4 | 4596 | – | – | – | -0.012 | 0.413 | fail |
| all | H7 | QQQ | 8 | 3735 | – | – | – | -0.003 | 0.856 | fail |
| all | H7 | QQQ | 16 | 2714 | – | – | – | -0.009 | 0.624 | fail |
| upday | H1 | AAPL | 4 | 1627 | 55972 | -0.29 | +0.28 | -0.769 | 0.779 | fail |
| upday | H1 | AAPL | 8 | 1345 | 51812 | -0.61 | +0.59 | -1.114 | 0.867 | fail |
| upday | H1 | AAPL | 16 | 992 | 43636 | -1.14 | +0.90 | -1.096 | 0.863 | fail |
| upday | H1 | AMZN | 4 | 1442 | 53946 | +0.57 | +0.41 | +0.173 | 0.431 | fail |
| upday | H1 | AMZN | 8 | 1203 | 50038 | +0.77 | +0.72 | +0.038 | 0.485 | fail |
| upday | H1 | AMZN | 16 | 899 | 42305 | -0.19 | +0.94 | -0.525 | 0.7 | fail |
| upday | H1 | GOOGL | 4 | 1602 | 54288 | +0.87 | +0.14 | +1.011 | 0.156 | fail |
| upday | H1 | GOOGL | 8 | 1305 | 50245 | +1.26 | +0.22 | +0.933 | 0.175 | fail |
| upday | H1 | GOOGL | 16 | 976 | 42267 | +2.83 | +0.33 | +1.360 | 0.087 | fail |
| upday | H1 | MSFT | 4 | 1566 | 54619 | -0.63 | +0.08 | -0.981 | 0.837 | fail |
| upday | H1 | MSFT | 8 | 1294 | 50595 | -0.16 | +0.21 | -0.344 | 0.635 | fail |
| upday | H1 | MSFT | 16 | 979 | 42691 | +0.98 | +0.57 | +0.223 | 0.412 | fail |
| upday | H1 | NVDA | 4 | 1577 | 56502 | -0.81 | +0.44 | -1.132 | 0.871 | fail |
| upday | H1 | NVDA | 8 | 1316 | 52499 | +1.58 | +0.70 | +0.488 | 0.313 | fail |
| upday | H1 | NVDA | 16 | 987 | 44489 | +3.09 | +1.67 | +0.481 | 0.315 | fail |
| upday | H1 | QQQ | 4 | 1723 | 61810 | -0.48 | +0.33 | -1.468 | 0.929 | fail |
| upday | H1 | QQQ | 8 | 1421 | 57208 | -0.24 | +0.64 | -0.998 | 0.841 | fail |
| upday | H1 | QQQ | 16 | 1076 | 48141 | +1.41 | +1.14 | +0.183 | 0.427 | fail |
| upday | H2 | AAPL | 4 | 911 | 716 | -0.94 | +0.54 | -1.043 | 0.852 | fail |
| upday | H2 | AAPL | 8 | 876 | 469 | -0.55 | -0.72 | +0.082 | 0.467 | fail |
| upday | H2 | AAPL | 16 | 806 | 186 | -1.12 | -1.24 | +0.029 | 0.489 | fail |
| upday | H2 | AMZN | 4 | 815 | 627 | +0.81 | +0.25 | +0.327 | 0.372 | fail |
| upday | H2 | AMZN | 8 | 783 | 420 | +1.47 | -0.54 | +0.748 | 0.227 | fail |
| upday | H2 | AMZN | 16 | 719 | 180 | -1.67 | +5.73 | -1.527 | 0.936 | fail |
| upday | H2 | GOOGL | 4 | 869 | 733 | +0.59 | +1.19 | -0.433 | 0.667 | fail |
| upday | H2 | GOOGL | 8 | 841 | 464 | +1.73 | +0.41 | +0.621 | 0.267 | fail |
| upday | H2 | GOOGL | 16 | 782 | 194 | +3.30 | +0.93 | +0.664 | 0.254 | fail |
| upday | H2 | MSFT | 4 | 874 | 692 | -1.10 | -0.03 | -0.749 | 0.773 | fail |
| upday | H2 | MSFT | 8 | 850 | 444 | -1.06 | +1.55 | -1.219 | 0.888 | fail |
| upday | H2 | MSFT | 16 | 797 | 182 | +0.33 | +3.84 | -0.851 | 0.802 | fail |
| upday | H2 | NVDA | 4 | 901 | 676 | -1.52 | +0.14 | -0.772 | 0.78 | fail |
| upday | H2 | NVDA | 8 | 869 | 447 | +1.56 | +1.63 | -0.023 | 0.509 | fail |
| upday | H2 | NVDA | 16 | 819 | 168 | +2.97 | +3.70 | -0.109 | 0.543 | fail |
| upday | H2 | QQQ | 4 | 931 | 792 | -0.58 | -0.37 | -0.198 | 0.578 | fail |
| upday | H2 | QQQ | 8 | 907 | 514 | +0.36 | -1.30 | +1.010 | 0.156 | fail |
| upday | H2 | QQQ | 16 | 841 | 235 | +2.45 | -2.31 | +1.708 | 0.0441 | fail |
| upday | H3 | AAPL | 4 | 983 | 644 | -0.94 | +0.70 | -1.087 | 0.861 | fail |
| upday | H3 | AAPL | 8 | 852 | 493 | -1.43 | +0.79 | -1.056 | 0.854 | fail |
| upday | H3 | AAPL | 16 | 647 | 345 | -2.14 | +0.73 | -0.791 | 0.785 | fail |
| upday | H3 | AMZN | 4 | 923 | 519 | +2.05 | -2.07 | +2.364 | 0.00914 | fail |
| upday | H3 | AMZN | 8 | 800 | 403 | +1.25 | -0.19 | +0.544 | 0.293 | fail |
| upday | H3 | AMZN | 16 | 615 | 284 | -0.09 | -0.39 | +0.073 | 0.471 | fail |
| upday | H3 | GOOGL | 4 | 924 | 678 | +0.31 | +1.62 | -0.928 | 0.823 | fail |
| upday | H3 | GOOGL | 8 | 783 | 522 | +0.83 | +1.90 | -0.513 | 0.696 | fail |
| upday | H3 | GOOGL | 16 | 607 | 369 | +3.49 | +1.74 | +0.523 | 0.301 | fail |
| upday | H3 | MSFT | 4 | 904 | 662 | -0.41 | -0.93 | +0.362 | 0.359 | fail |
| upday | H3 | MSFT | 8 | 770 | 524 | -0.34 | +0.10 | -0.211 | 0.584 | fail |
| upday | H3 | MSFT | 16 | 611 | 368 | +0.58 | +1.66 | -0.321 | 0.626 | fail |
| upday | H3 | NVDA | 4 | 1021 | 556 | -1.75 | +0.92 | -1.187 | 0.882 | fail |
| upday | H3 | NVDA | 8 | 881 | 435 | +1.35 | +2.06 | -0.186 | 0.574 | fail |
| upday | H3 | NVDA | 16 | 674 | 313 | +2.44 | +4.51 | -0.353 | 0.638 | fail |
| upday | H3 | QQQ | 4 | 873 | 850 | -0.44 | -0.52 | +0.078 | 0.469 | fail |
| upday | H3 | QQQ | 8 | 733 | 688 | +0.26 | -0.77 | +0.610 | 0.271 | fail |
| upday | H3 | QQQ | 16 | 570 | 506 | +1.73 | +1.05 | +0.250 | 0.401 | fail |
| upday | H4 | AAPL | 4 | 891 | 736 | -1.37 | +1.01 | -1.639 | 0.949 | fail |
| upday | H4 | AAPL | 8 | 793 | 552 | -2.34 | +1.86 | -2.064 | 0.98 | fail |
| upday | H4 | AAPL | 16 | 600 | 392 | -2.45 | +0.86 | -0.961 | 0.832 | fail |
| upday | H4 | AMZN | 4 | 784 | 658 | +0.32 | +0.86 | -0.318 | 0.625 | fail |
| upday | H4 | AMZN | 8 | 696 | 507 | -0.10 | +1.96 | -0.806 | 0.79 | fail |
| upday | H4 | AMZN | 16 | 543 | 356 | -1.28 | +1.47 | -0.695 | 0.756 | fail |
| upday | H4 | GOOGL | 4 | 872 | 730 | +1.41 | +0.22 | +0.854 | 0.197 | fail |
| upday | H4 | GOOGL | 8 | 771 | 534 | +2.01 | +0.17 | +0.848 | 0.198 | fail |
| upday | H4 | GOOGL | 16 | 597 | 379 | +3.62 | +1.58 | +0.594 | 0.276 | fail |
| upday | H4 | MSFT | 4 | 870 | 696 | -0.30 | -1.04 | +0.505 | 0.307 | fail |
| upday | H4 | MSFT | 8 | 767 | 527 | -0.25 | -0.04 | -0.098 | 0.539 | fail |
| upday | H4 | MSFT | 16 | 608 | 371 | +0.23 | +2.21 | -0.572 | 0.716 | fail |
| upday | H4 | NVDA | 4 | 853 | 724 | -1.19 | -0.36 | -0.381 | 0.649 | fail |
| upday | H4 | NVDA | 8 | 761 | 555 | +1.97 | +1.05 | +0.256 | 0.399 | fail |
| upday | H4 | NVDA | 16 | 589 | 398 | +4.78 | +0.60 | +0.734 | 0.231 | fail |
| upday | H4 | QQQ | 4 | 942 | 781 | -0.61 | -0.33 | -0.258 | 0.602 | fail |
| upday | H4 | QQQ | 8 | 834 | 587 | -0.54 | +0.19 | -0.407 | 0.658 | fail |
| upday | H4 | QQQ | 16 | 648 | 428 | -0.39 | +4.13 | -1.595 | 0.944 | fail |
| upday | H5 | AAPL | 4 | 540 | 614 | -0.55 | +0.14 | -0.459 | 0.677 | fail |
| upday | H5 | AAPL | 8 | 450 | 507 | +0.62 | -1.84 | +1.073 | 0.142 | fail |
| upday | H5 | AAPL | 16 | 337 | 374 | -1.28 | -2.01 | +0.195 | 0.423 | fail |
| upday | H5 | AMZN | 4 | 491 | 504 | -0.04 | +2.27 | -1.116 | 0.868 | fail |
| upday | H5 | AMZN | 8 | 414 | 424 | -0.77 | +2.34 | -1.011 | 0.844 | fail |
| upday | H5 | AMZN | 16 | 318 | 336 | -4.91 | +3.71 | -1.939 | 0.974 | fail |
| upday | H5 | GOOGL | 4 | 552 | 553 | -0.53 | +1.61 | -1.293 | 0.902 | fail |
| upday | H5 | GOOGL | 8 | 462 | 440 | -1.06 | +2.17 | -1.272 | 0.898 | fail |
| upday | H5 | GOOGL | 16 | 353 | 343 | -0.62 | +3.03 | -0.926 | 0.823 | fail |
| upday | H5 | MSFT | 4 | 544 | 563 | -0.94 | +0.08 | -0.610 | 0.729 | fail |
| upday | H5 | MSFT | 8 | 451 | 463 | +1.04 | +0.85 | +0.078 | 0.469 | fail |
| upday | H5 | MSFT | 16 | 359 | 351 | +2.23 | +3.32 | -0.278 | 0.61 | fail |
| upday | H5 | NVDA | 4 | 552 | 583 | +0.46 | -0.81 | +0.544 | 0.293 | fail |
| upday | H5 | NVDA | 8 | 488 | 471 | +2.61 | -0.39 | +0.832 | 0.203 | fail |
| upday | H5 | NVDA | 16 | 388 | 346 | +3.42 | -0.77 | +0.692 | 0.244 | fail |
| upday | H5 | QQQ | 4 | 553 | 661 | +0.97 | -1.24 | +1.703 | 0.0444 | fail |
| upday | H5 | QQQ | 8 | 460 | 552 | +1.16 | -1.19 | +1.170 | 0.121 | fail |
| upday | H5 | QQQ | 16 | 361 | 408 | +3.89 | -1.69 | +1.847 | 0.0326 | fail |
| upday | H7 | AAPL | 4 | 1627 | – | – | – | -0.015 | 0.551 | fail |
| upday | H7 | AAPL | 8 | 1345 | – | – | – | -0.041 | 0.132 | fail |
| upday | H7 | AAPL | 16 | 992 | – | – | – | -0.052 | 0.104 | fail |
| upday | H7 | AMZN | 4 | 1442 | – | – | – | +0.023 | 0.391 | fail |
| upday | H7 | AMZN | 8 | 1203 | – | – | – | +0.009 | 0.748 | fail |
| upday | H7 | AMZN | 16 | 899 | – | – | – | +0.035 | 0.291 | fail |
| upday | H7 | GOOGL | 4 | 1602 | – | – | – | -0.002 | 0.948 | fail |
| upday | H7 | GOOGL | 8 | 1305 | – | – | – | +0.001 | 0.972 | fail |
| upday | H7 | GOOGL | 16 | 976 | – | – | – | -0.014 | 0.665 | fail |
| upday | H7 | MSFT | 4 | 1566 | – | – | – | +0.011 | 0.662 | fail |
| upday | H7 | MSFT | 8 | 1294 | – | – | – | -0.008 | 0.772 | fail |
| upday | H7 | MSFT | 16 | 979 | – | – | – | +0.041 | 0.2 | fail |
| upday | H7 | NVDA | 4 | 1577 | – | – | – | +0.011 | 0.658 | fail |
| upday | H7 | NVDA | 8 | 1316 | – | – | – | -0.005 | 0.851 | fail |
| upday | H7 | NVDA | 16 | 987 | – | – | – | -0.043 | 0.172 | fail |
| upday | H7 | QQQ | 4 | 1723 | – | – | – | -0.012 | 0.605 | fail |
| upday | H7 | QQQ | 8 | 1421 | – | – | – | -0.006 | 0.819 | fail |
| upday | H7 | QQQ | 16 | 1076 | – | – | – | -0.005 | 0.877 | fail |

## F29. VWAP bounce on up-so-far days, long only (P18.2b): 0 of 42 pass; H1 fails on both pairs, so the gate stays shut

*(2026-12-30, the owner's request after F28. Declared in RESEARCH_BACKLOG B13 before computing; `vwap_events.py --run --upday`, table `vwap_tests_upday`.)*

**What changed from F28.**
- Only long events count, and only when the event bar closes above its session's opening price (00:00 UTC or 09:30 New York). That makes the day "up so far", known at the moment of the pullback.
- H1's baseline was restricted the same way.
- Every other rule is as declared in B12.
- The pass bar counts both sets of tests: p < 0.05 / 84 = 0.000595.

**Result.** 0 of 42 pass.
- **Events:** BTC 1,680, ETH 1,751.
- **H1:** the up-day filter did not help.
  - BTC events beat the baseline by about 1 bp at most.
  - ETH events did worse than the baseline at every horizon (−5.3 bp vs +2.3 bp at +16 bars).
  - H1 p values are 0.35 to 0.92.
- **Closest to the bar:** H6 ETH at +4 bars, p 0.010: US-anchor events ahead of UTC-anchor events. That is about 17 times the bar, and not consistent across horizons.
- **H2's first-retest edge on ETH** (F28's closest result) weakened to p 0.04-0.06.

**What it means.** On days already rising, a pullback to VWAP in an uptrend is followed by about what any uptrend bar on such a day earns. Restricting to trend days adds nothing on these two pairs in these two years.

**Consequence.**
- The P18.3 gate is not met, so no strategy family is built.
- Phase 18 has now made 84 tests with no pass.
- Any further VWAP definition is a new registration, and it inherits all 84 as prior trials.

| hyp | pair | h | n1 | n2 | mean1 (bp) | mean2 (bp) | statistic | p | pass |
|---|---|---|---|---|---|---|---|---|---|
| H1 | BTC | 4 | 1397 | 27512 | +0.50 | -0.07 | +0.393 | 0.347 | fail |
| H1 | BTC | 8 | 1192 | 27504 | -0.16 | +0.06 | -0.101 | 0.54 | fail |
| H1 | BTC | 16 | 955 | 27488 | +1.20 | +0.25 | +0.252 | 0.4 | fail |
| H1 | ETH | 4 | 1490 | 27866 | -0.44 | +1.02 | -0.717 | 0.763 | fail |
| H1 | ETH | 8 | 1249 | 27858 | -1.86 | +1.85 | -1.185 | 0.882 | fail |
| H1 | ETH | 16 | 961 | 27842 | -5.26 | +2.35 | -1.396 | 0.919 | fail |
| H2 | BTC | 4 | 610 | 787 | +1.26 | -0.08 | +0.496 | 0.31 | fail |
| H2 | BTC | 8 | 601 | 591 | +0.23 | -0.55 | +0.203 | 0.42 | fail |
| H2 | BTC | 16 | 588 | 367 | +4.03 | -3.34 | +1.169 | 0.121 | fail |
| H2 | ETH | 4 | 626 | 864 | -1.12 | +0.06 | -0.312 | 0.623 | fail |
| H2 | ETH | 8 | 620 | 629 | +2.91 | -6.57 | +1.767 | 0.0387 | fail |
| H2 | ETH | 16 | 597 | 364 | +0.03 | -13.94 | +1.554 | 0.0603 | fail |
| H3 | BTC | 4 | 786 | 611 | +0.45 | +0.57 | -0.042 | 0.517 | fail |
| H3 | BTC | 8 | 669 | 523 | -0.03 | -0.33 | +0.077 | 0.469 | fail |
| H3 | BTC | 16 | 527 | 428 | +4.60 | -2.98 | +1.216 | 0.112 | fail |
| H3 | ETH | 4 | 791 | 699 | -1.44 | +0.70 | -0.571 | 0.716 | fail |
| H3 | ETH | 8 | 671 | 578 | -1.76 | -1.98 | +0.040 | 0.484 | fail |
| H3 | ETH | 16 | 496 | 465 | -9.77 | -0.45 | -1.091 | 0.862 | fail |
| H4 | BTC | 4 | 754 | 643 | -1.46 | +2.80 | -1.560 | 0.94 | fail |
| H4 | BTC | 8 | 692 | 500 | -1.24 | +1.33 | -0.674 | 0.75 | fail |
| H4 | BTC | 16 | 577 | 378 | +1.43 | +0.85 | +0.095 | 0.462 | fail |
| H4 | ETH | 4 | 812 | 678 | -0.58 | -0.27 | -0.080 | 0.532 | fail |
| H4 | ETH | 8 | 721 | 528 | -0.73 | -3.41 | +0.482 | 0.315 | fail |
| H4 | ETH | 16 | 574 | 387 | -10.18 | +2.04 | -1.440 | 0.925 | fail |
| H5 | BTC | 4 | 420 | 563 | +0.30 | -0.33 | +0.192 | 0.424 | fail |
| H5 | BTC | 8 | 366 | 485 | +1.08 | -1.36 | +0.506 | 0.306 | fail |
| H5 | BTC | 16 | 281 | 397 | -0.12 | +0.87 | -0.129 | 0.551 | fail |
| H5 | ETH | 4 | 468 | 627 | +2.64 | -3.30 | +1.362 | 0.0867 | fail |
| H5 | ETH | 8 | 395 | 522 | +2.07 | -4.57 | +1.089 | 0.138 | fail |
| H5 | ETH | 16 | 292 | 408 | -7.11 | -4.91 | -0.211 | 0.584 | fail |
| H6 | BTC | 4 | 621 | 791 | +2.64 | -0.89 | +1.349 | 0.0888 | fail |
| H6 | BTC | 8 | 550 | 686 | +2.89 | -1.97 | +1.295 | 0.0978 | fail |
| H6 | BTC | 16 | 459 | 564 | +7.27 | -5.41 | +2.115 | 0.0173 | fail |
| H6 | ETH | 4 | 654 | 845 | +4.14 | -4.43 | +2.327 | 0.0101 | fail |
| H6 | ETH | 8 | 559 | 737 | +3.98 | -5.93 | +1.951 | 0.0256 | fail |
| H6 | ETH | 16 | 459 | 593 | +0.46 | -10.07 | +1.274 | 0.102 | fail |
| H7 | BTC | 4 | 1397 | – | – | – | -0.009 | 0.738 | fail |
| H7 | BTC | 8 | 1192 | – | – | – | -0.022 | 0.44 | fail |
| H7 | BTC | 16 | 955 | – | – | – | -0.057 | 0.0783 | fail |
| H7 | ETH | 4 | 1490 | – | – | – | -0.021 | 0.409 | fail |
| H7 | ETH | 8 | 1249 | – | – | – | +0.014 | 0.632 | fail |
| H7 | ETH | 16 | 961 | – | – | – | -0.012 | 0.717 | fail |

## F28. VWAP bounce on 15m BTC and ETH (Phase 18 event study): 0 of 42 tests pass; H1 fails on both pairs, so no strategy family is built

*(2026-12-30. V2_PROMPT 8n, RESEARCH_BACKLOG B12; definitions and tests were declared before any data was fetched. `vwap_events.py`, tables `vwap_events` and `vwap_tests`.)*

**What was tested.**
- Every pullback to session VWAP after a trend, on Coinbase 15m bars for BTC-USD and ETH-USD, 2025-01-01 to 2026-12-29.
- Two anchors: 00:00 UTC, and the US cash open at 09:30 New York.
- 8,753 events in total: BTC 4,325, ETH 4,428. By type: BTC near-miss 1235 (held 30 %); BTC penetration 1459 (held 9 %); BTC touch 1631 (held 27 %); ETH near-miss 1303 (held 30 %); ETH penetration 1392 (held 10 %); ETH touch 1733 (held 28 %).
- 42 declared tests (7 hypotheses x 3 horizons x 2 pairs). The pass bar is Bonferroni p < 0.05 / 42 = 0.00119.

**Result.** Nothing passes.
- **H1, the gate:** returns after an event are within a basis point or two of what any bar in the same trend state earned, at +4, +8 and +16 bars, on both pairs. Every H1 p is between 0.37 and 0.64.
- **Closest to the bar:** ETH's first retest beat later retests at +16 bars (H2, p 0.010) and +8 bars (p 0.021). That is about nine times the bar, and BTC shows nothing like it (p 0.11-0.20).
- **H7:** crossings at arming have no relation to the outcome (|rho| < 0.03).

**What it means.** A pullback to VWAP in a trend, as defined here, adds nothing to the trend itself on these two pairs in these two years.
- The raw effects are a few basis points.
- That is below Coinbase's costs per round trip. A strategy would need far more than this even if a test had passed.
- VWAP "held" after only 9-30 % of events: price usually crossed back within four hours.

**Consequence.**
- The P18.3 gate (H1 on both pairs at any horizon) is not met, so `strategies/vwap_bounce.py` is not built and no trial budget is spent. This is the finding.
- A different definition is a new registration, and these 42 tests count as its prior trials.
- Nothing else changes: the forward tests, the playbox and the budgets are untouched.

**The full table.** n1 and mean1 are the tested group; n2 and mean2 the comparison. For H1 the comparison is every bar in trend state (signed). Returns are in the trend direction, in basis points, without costs.

| hyp | pair | h | n1 | n2 | mean1 (bp) | mean2 (bp) | statistic | p | pass |
|---|---|---|---|---|---|---|---|---|---|
| H1 | BTC | 4 | 3395 | 59648 | +0.21 | +0.37 | -0.173 | 0.569 | fail |
| H1 | BTC | 8 | 2752 | 59636 | +1.20 | +0.71 | +0.318 | 0.375 | fail |
| H1 | BTC | 16 | 2087 | 59612 | +1.90 | +1.37 | +0.200 | 0.421 | fail |
| H1 | ETH | 4 | 3495 | 59948 | +0.88 | +1.12 | -0.175 | 0.569 | fail |
| H1 | ETH | 8 | 2825 | 59936 | +2.34 | +1.89 | +0.207 | 0.418 | fail |
| H1 | ETH | 16 | 2074 | 59911 | +1.66 | +3.05 | -0.360 | 0.641 | fail |
| H2 | BTC | 4 | 1617 | 1778 | +1.06 | -0.57 | +0.946 | 0.172 | fail |
| H2 | BTC | 8 | 1531 | 1221 | +2.22 | -0.08 | +0.854 | 0.197 | fail |
| H2 | BTC | 16 | 1337 | 750 | +3.89 | -1.63 | +1.238 | 0.108 | fail |
| H2 | ETH | 4 | 1604 | 1891 | +1.92 | +0.00 | +0.779 | 0.218 | fail |
| H2 | ETH | 8 | 1514 | 1311 | +5.87 | -1.74 | +2.040 | 0.0207 | fail |
| H2 | ETH | 16 | 1304 | 770 | +7.14 | -7.60 | +2.318 | 0.0103 | fail |
| H3 | BTC | 4 | 1887 | 1507 | -0.12 | +0.62 | -0.421 | 0.663 | fail |
| H3 | BTC | 8 | 1533 | 1218 | +0.39 | +2.25 | -0.692 | 0.756 | fail |
| H3 | BTC | 16 | 1149 | 937 | +1.98 | +1.86 | +0.027 | 0.489 | fail |
| H3 | ETH | 4 | 1884 | 1611 | -1.33 | +3.48 | -1.941 | 0.974 | fail |
| H3 | ETH | 8 | 1557 | 1268 | +2.43 | +2.24 | +0.049 | 0.48 | fail |
| H3 | ETH | 16 | 1133 | 941 | -0.70 | +4.51 | -0.833 | 0.797 | fail |
| H4 | BTC | 4 | 1834 | 1561 | -0.38 | +0.90 | -0.735 | 0.769 | fail |
| H4 | BTC | 8 | 1601 | 1151 | +1.55 | +0.72 | +0.306 | 0.38 | fail |
| H4 | BTC | 16 | 1259 | 828 | +4.01 | -1.29 | +1.246 | 0.106 | fail |
| H4 | ETH | 4 | 1909 | 1586 | +0.62 | +1.20 | -0.228 | 0.59 | fail |
| H4 | ETH | 8 | 1645 | 1180 | +3.21 | +1.13 | +0.540 | 0.295 | fail |
| H4 | ETH | 16 | 1257 | 817 | -0.39 | +4.82 | -0.828 | 0.796 | fail |
| H5 | BTC | 4 | 1007 | 1273 | +0.13 | +1.04 | -0.440 | 0.67 | fail |
| H5 | BTC | 8 | 831 | 1058 | +4.34 | +1.20 | +0.996 | 0.16 | fail |
| H5 | BTC | 16 | 612 | 811 | +5.54 | +1.50 | +0.759 | 0.224 | fail |
| H5 | ETH | 4 | 1065 | 1394 | +2.07 | -0.51 | +0.893 | 0.186 | fail |
| H5 | ETH | 8 | 862 | 1151 | +3.19 | -0.21 | +0.798 | 0.212 | fail |
| H5 | ETH | 16 | 612 | 857 | -2.93 | +1.71 | -0.633 | 0.736 | fail |
| H6 | BTC | 4 | 1539 | 1942 | +0.39 | -0.09 | +0.290 | 0.386 | fail |
| H6 | BTC | 8 | 1349 | 1654 | +2.26 | -0.75 | +1.189 | 0.117 | fail |
| H6 | BTC | 16 | 1139 | 1343 | +2.63 | +0.18 | +0.618 | 0.268 | fail |
| H6 | ETH | 4 | 1631 | 1968 | +1.09 | -0.15 | +0.519 | 0.302 | fail |
| H6 | ETH | 8 | 1405 | 1693 | +4.24 | -1.31 | +1.569 | 0.0583 | fail |
| H6 | ETH | 16 | 1149 | 1348 | +3.05 | +0.00 | +0.538 | 0.295 | fail |
| H7 | BTC | 4 | 3395 | – | – | – | -0.007 | 0.696 | fail |
| H7 | BTC | 8 | 2752 | – | – | – | -0.011 | 0.549 | fail |
| H7 | BTC | 16 | 2087 | – | – | – | -0.028 | 0.201 | fail |
| H7 | ETH | 4 | 3495 | – | – | – | -0.002 | 0.9 | fail |
| H7 | ETH | 8 | 2825 | – | – | – | +0.015 | 0.415 | fail |
| H7 | ETH | 16 | 2074 | – | – | – | +0.012 | 0.586 | fail |

**Implementation notes.**
- Horizons with a missing stored bar inside them were dropped. Coinbase is missing 43 and 45 of about 70,000 bars.
- H4 splits at the pair's median approach speed over all its events.
- H5 was tested as "near-miss > touch". Its failure is not evidence that near-misses are at least as good as touches.
- Welch tests use Student's t with Welch-Satterthwaite degrees of freedom.
- Before the run, three events were recomputed by hand from raw bars (VWAP, zone distance, +4-bar return): they match.

## F27. Forward-test signals now come from the engine itself (P4.6); parameters unchanged, the F13 and F19 clocks continue

*2026-12-22. Owner's spec P4.6. A change of plumbing, not a test: no
parameter, pass rule or trade count changes.*

- **What changed.** The forward tests' live signal is no longer a TradingView
  alert from the Pine port. `live_signals.py` runs the stored cfg of every
  `forward_test` strategy (#3214, #4027, #5833) through `engine.backtest`
  right after each hourly candle top-up has committed. It logs every
  evaluated bar in `signals_log`, and posts each entry or exit to davesbridge
  as the Pine alert's JSON plus `"source": "engine"` and a `code_hash` of
  `engine.py` and the family file. davesbridge stays `DRY_RUN`.
- **Why the engine is the reference.** The pass rules were always written on
  the engine's trades. F13 counts the paper loop plus `health.py`'s forward
  window, and F19 counts the engine's own SOL trades from 2026-10-29. The
  TradingView alerts were a check that the Pine port matches the engine. On
  finished candles that check stands at **4 of 4 bar-exact** (#3214: 3,
  #4027: 1): every alert fired on the engine's entry bar, same side, at the
  same close to the cent. Four alerts are consistent with an exact port; they
  are far short of what would prove one (P4.3 asks for 30 over 60 days at
  90 %), so this finding claims only that nothing seen so far separates the
  two.
- **The timing bug and its fix.** Signals 6 and 7 (#3214, 2026-12-17 20:00 and
  12-19 21:00 UTC) were first stored as disagreements. They were not: the
  collector stores the current hour while it is forming, and `paper.py` judged
  each bar at 21:07 and 22:17 on a half-formed candle, whose partial volume
  failed the 1.38x relative-volume filter. On the finished candles (which match
  Coinbase's API) the engine fires long on both bars at TradingView's prices.
  Fixed 2026-12-20: `paper.py` judges only bars with a later candle and
  `--recheck` corrected both rows, first results kept in their notes. P4.6
  removes the cause for live signals: they are chained to the candle commit
  and read only closed bars (tested), and the hourly top-up now runs a minute
  after the top of the hour, so a signal goes out about a minute after its
  bar closes.
- **Unchanged.** Every cfg, every pass rule (F13: PSR vs 0 >= 0.95 on forward
  trades only; F19 the same on SOL trades with signal >= 2026-10-29), the
  expected counts and the clocks. `health.py` keeps #5833 on the engine's own
  trades; engine signals do not switch a strategy to the paper source.
- **What it costs.** An engine signal can never disagree with the engine, so
  it is recorded as the forward signal but never counted in the P4.3
  agreement (`paper.evidence` reads TradingView rows only). Without
  TradingView alerts no strategy can collect P4.3 evidence for
  `paper_validated`; that would need TradingView alerts kept running, or a
  new promotion rule, registered before use.
- **Live from 2026-12-22.** `data/bridge.env` (owner's, gitignored) holds
  the webhook URL and secret, with `BRIDGE_SECRET_IN=json:secret`: davesbridge
  checks the JSON field `secret`, strips it, dedups on the rest of the body
  and logs that body verbatim, with no check on `side`, so exits go as
  `"side": "exit"`. The collector was rebuilt at 01:33 UTC; signals post from
  the first hourly fetch after that.
- **Both sources are kept on a shared bar.** An engine body differs from a
  TradingView body for the same bar by `source`, `bar` and `code_hash`, so
  davesbridge's dedup never merges them: both are stored. `paper.py` then
  reconciles the TradingView alert as before and records the engine signal
  as the forward signal.

---

## F26. Crash-risk composite: what it would have said

*2026-12-02, revised 2026-12-13 and 2026-12-15 (funding spread sources, below). Revised again 2026-12-31: a tenth gauge, S&P 100 breadth, is now in the composite; the new peaks and alarm table are in F35, and the numbers below are the nine-gauge version.
P7.11 (3)+(4), owner's spec; dashboard context, not a test and not a trading
rule. Computed by `app/crash_risk.py` from the stored series, on every trading
day 1997-01-02 to 2026-12-14 (7,565 days) where at least 7 of the 9 indicators
were published by that day (fixed release lags for monthly and weekly series).
Weights (2x HY spread, STLFSI4, yield curve, Sahm; 1x the rest), zones and
point anchors are conventions, not fitted. Nothing was tuned to these results.*

**Funding spread (owner's rule, primary swapped 2026-12-15).** DCPF3M - DTB3
(3-month financial commercial paper minus 3-month T-bill) when at most 3
trading days old; else SOFR - EFFR (from 2018-04) up to 10 trading days old;
else DCPF3M - DTB3 up to 10; stale (left out) only when both are older than 10.
Same zones for both (0.15 / 0.35). Since 2018-04: commercial paper on 2,094
days, SOFR - EFFR on 129.

**Missing series.** The HY spread (BAMLH0A0HYM2) exists here only from 2023-12
(FRED's licence), so it is missing from every crash below; breadth (RSP/SPY)
starts in 2016, so 2000-02 and 2008 also run without it. Days with 7 of 9:
4,904 (all without breadth and HY), 8 of 9: 1,889, all 9: 772.

Composite peak in each crash window:

| window | peak | date | missing that day |
|---|---|---|---|
| 2000-03 to 2002-10 | 60.3 | 2001-10-02 | breadth, HY spread |
| 2007-10 to 2009-03 | 72.5 | 2008-12-04 | breadth, HY spread |
| 2020-02 to 2020-04 | 63.7 | 2020-03-30 | HY spread |
| 2022-01 to 2022-10 | 42.3 | 2022-07-13 | HY spread |

Alarms: each first crossing above the level after at least 63 sessions without
one (a convention), with the S&P 500's (SPY) worst fall in the next 12 months.
Hit >= 20%, partial 10-20%, false alarm < 10%. "Already down" is SPY below its
prior 12-month high on the alarm day (information beside the class).

| level | date | score | next 12 months, max fall | class | already down |
|---|---|---|---|---|---|
| 65 | 2008-10-06 | 65.0 | 34.4% | hit | 31.7% |
| 65 | 2020-05-11 | 65.5 | 9.4% | false alarm | 13.0% |
| 50 | 1998-08-28 | 52.5 | 9.7% | false alarm | 12.8% |
| 50 | 2000-04-05 | 50.2 | 27.0% | hit | 2.8% |
| 50 | 2000-10-23 | 50.1 | 31.5% | hit | 8.0% |
| 50 | 2007-11-16 | 50.9 | 43.6% | hit | 6.8% |
| 50 | 2020-03-06 | 51.8 | 24.6% | hit | 12.1% |

Time by label: normal 55%, elevated 31%, stress 13%, crisis range 1.6%.
Latest (2026-12-14): 31, normal.

**Revisions.** As first computed (2026-12-02, commercial paper only, 10
calendar days stale limit): the same alarms; peaks 60.3, 72.5, 64.8, 42.3.
2026-12-13, SOFR - EFFR primary from 2018-04: SOFR - EFFR measures overnight
repo plumbing, not bank credit, and was green on 2,190 of 2,222 days (it read
-0.09 on 2020-03-25 while commercial paper paid 2.57 over bills), so the 2020
peak fell to 56.6, 2022 to 38.4, the May 2020 alarm at 65 vanished and the
March 2020 alarm at 50 moved to 03-17 (partial, 25.3% down). 2026-12-15, the
owner made commercial paper primary again: the table above.

**What the numbers show.**

- **Above 65 is rare and late.** It happened twice in 30 years. The one hit
  (October 2008) came a year after the top, with the market already down 32%;
  the other came in May 2020, after the bottom, driven by the Sahm rule, which
  peaks once unemployment has already risen. As a crash warning, 65 says what
  has happened, not what will.
- **Above 50 has the better record: 4 hits of 5.** Three came early in a fall
  (2000-04 at 2.8% down, 2000-10, 2007-11 at 6.8%) and the 1998 one missed the
  10% line by 0.3 points. Five alarms are far too few to estimate a hit rate
  with any confidence, and three of the hits fall in two bear markets.
- **2022 never reached 50.** A 25% fall driven by rates and valuations, with no
  credit or funding stress and no rise in unemployment, peaked at 42.
- **The crash peaks span 42 to 72**, so the dashboard's "range reached in past
  crashes" starts at 42.3, inside "elevated". Computed, not chosen; four
  episodes.

**What this licenses.** Context on the dashboard, with this table in the
composite's explanation. It is not a timing signal: no registration, no
strategy reads it, and V2_PROMPT 9 still holds (market context is never an
entry signal). A test of it as a rule would need its own registration, and
these 30 years are now spent as its in-sample record.

## F25. Treasury month-end rule against buy-and-hold: FAIL as registered; it earned more with far less risk, but the difference from holding cannot be told from luck

*2026-11-27. P10.4, V2_PROMPT 8d, registered and approved as written before the
run; evaluator committed (5de8f0b) before the run; run once per fund, read-only
on snapshot `etf-2026-10-30`, 2002-08 to 2026-09 (290 months). Rule: hold the fund
from the open of the month's fifth-last trading day to the close of its last,
cash at the 3-month yield otherwise, half the quoted spread on every switch.
Pass: PSR vs 0 >= 0.975 on monthly rule minus buy-and-hold.*

| | rule CAGR | max DD | vol | in market | buy-and-hold CAGR | max DD | vol | excess Sharpe | PSR | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| IEF | 3.97% | -6.3% | 2.9% | 24% | 3.20% | -23.9% | 6.8% | +0.094 | 0.677 | FAIL |
| TLT | 5.26% | -14.2% | 6.1% | 24% | 3.25% | -48.3% | 14.3% | +0.092 | 0.674 | FAIL |

**Verdict: FAIL for both funds, as registered.** No forward test is earned.

Information only, not part of the verdict:

| | vs buy-and-hold: 2x costs | entry a day later | 2002-2014 | 2014-2026 | vs cash alone |
|---|---|---|---|---|---|
| IEF | PSR 0.565 | 0.584 | -0.30 (PSR 0.15) | +0.51 (PSR 0.96) | Sharpe +0.85, PSR 1.000 |
| TLT | PSR 0.623 | 0.620 | -0.20 (PSR 0.23) | +0.39 (PSR 0.91) | Sharpe +0.67, PSR 0.999 |

**What the numbers show.**

- **The month-end effect is real and survives costs.** Against cash, being in
  Treasuries for only the last five days of each month earned 3.97% and 5.26% a
  year against cash's 1.79%, with PSR 0.999-1.000, and it holds at 2x costs, a
  day late and in both halves. That confirms F24 with costs included.
- **Against holding the bonds, it is not established.** The rule actually earned
  more than buy-and-hold (TLT 5.26% vs 3.25%) with a third of the drawdown, but
  the monthly difference is dominated by what bonds do in the three weeks the
  rule sits out. From 2002 to 2014, while falling rates rewarded holding, the
  rule trailed; from 2014, including the 2022 bond crash, it led. Twenty-four
  years of that is still too noisy to call (PSR 0.68).
- **So the registered caveat came out the other way round.** It expected the rule
  to give up return to the bonds' yield. It did not; it gave up the bond market's
  long swings, which helped in one half and hurt in the other.

**What this licenses.**

- **No rule switches on it.** As registered, a FAIL against buy-and-hold ends this
  rule; the dashboard may show F24 and F25 as dated facts.
- **A different question would be a new registration:** whether month-end
  Treasury exposure beats cash *forward*, from 2026-10 on, as a forward test
  counted as trial 2 of this family. That is a cash-alternative question, not a
  bond-investor's one, and it would have to be approved before any forward data
  is read.

---

## F24. Calendar effects on the research ten: Treasuries rise in the last five trading days of the month; every other calendar effect fails

*2026-11-27. P10.3, V2_PROMPT 8d, registered and approved as written before the
run; evaluator committed (b08bfc6) before the run; run once, read-only on
snapshot `etf-2026-10-30`. 4 hypotheses x 10 ETFs = 40 tests, bar p < 0.05/40 =
0.00125 plus the same sign in both halves; SPY's turn of month repeats F18 and
was not scored, so 39 were.*

**Result: 2 of 39 pass, both C4 (month end) in Treasuries.**

| ETF | on - off | t | p | first half / second half | gross, % a year | net of 2x spread, % a year |
|---|---|---|---|---|---|---|
| IEF (7-10y) | +5.1 bp a day | 4.16 | 0.000016 | +3.7 / +6.5 bp | +3.06 | +1.62 |
| TLT (20y+) | +8.6 bp a day | 3.35 | 0.00041 | +6.5 / +10.6 bp | +5.14 | +3.70 |

Over 2002-08 to 2026-09 (6,080 days, 1,450 of them month-end days), the last five
trading days of the month averaged 5-9 basis points a day more than other days
in both bond funds, in both halves of the period.

**Everything else failed.** No turn-of-month, weekday or options-expiration
effect in stocks (SPY, QQQ, IWM, EFA, EEM), gold, commodities or the dollar
clears the bar. The closest were EEM's turn of month (p 0.015) and IWM's month
end (p 0.033), both far from 0.00125 and both mostly from the first half.
SPY's turn of month (the F18 repeat) is +3.9 bp, p 0.11, as F18 found.

**What it does and does not mean.**

- **One effect, not two.** IEF and TLT hold the same kind of bond and move
  together; the two passes are one finding about Treasuries.
- **It has a known mechanism.** Bond index providers lengthen their indexes at
  each month end, and funds benchmarked to them buy longer Treasuries to match.
  That is a documented, published effect, so part of it may be widely traded
  already, and it may fade.
- **It is a calendar fact, not a strategy.** The "net" column charges twice the
  quoted spread on each of about 12 entries and exits a year; it is the on-day
  excess over other days, not the return of a book that holds bonds only at
  month end. Whether that book beats holding the bonds, after costs, is the
  next and separate question.

**What this licenses.**

- **One new registration is earned:** a cost-inclusive Treasury month-end rule
  (hold IEF or TLT in the last five trading days, cash or the other days),
  against buy-and-hold of the same fund, N = 1 per fund, written and approved
  before it runs. It counts this study as its family's first trial.
- **No stock calendar rule is earned.**
- **No message may quote it as a reason to trade.** The dashboard may show it as
  a dated fact with this entry's numbers.

---

## F23. Stock factor battery, point-in-time S&P 500, 2017-2026: FAIL, 0 of 6 testable; profitability not testable

*2026-11-20. Phase 15, V2_PROMPT 8j, approved as written 2026-11-18; code
committed (17400f9, run at 630f4d0) before the run; run once, read-only on
snapshot `f15-2026-10-30` in the P15.1 scratch copy
(`STOCKS_DB=data/scratch/p15/stocks.db`). Full result:
`data/scratch/p15/p15_3_result.json`, log `p15_3_run.log`. The `f15_*` tables were
copied into the live stocks.db afterwards, with identical counts and coverage, and
the scratch DB was deleted; the result JSON and logs stay.*

**Stop rules, checked before any return.** Price: 0.33% of 58,996
member-months unpriced (limit 2%), so the battery ran. Data: value 90.6%,
unchanged 10-K 95.7% (limit 80%). **Profitability 58.6%: not testable, and
it still counts as one of the seven trials.** Revenue without a cost-of-revenue
line is the main gap: utilities, banks, insurers, REITs, railroads and
airlines, not just the banks and insurers the rule expected. About 40 more
members (ORCL, T, VZ, TMO, GE among them) have both figures from different
fiscal years. That looks like a fault in picking the latest figure across
tags, but fixing it would add at most about 8 points, which is still under
80%. Nothing was changed after seeing the coverage: adding tags then would be
tuning the data until the rule passes.

Monthly excess = top fifth, equal weight, minus every priced member, equal
weight, after 10 bps a side; 117 months, 2017-02 to 2026-10. The benchmark
made +12.27%/yr.

| signal | excess %/yr | excess Sharpe | PSR (needs 0.99286) | verdict | 2017-21 / 2022-26 Sharpe | top − bottom %/yr | without 2020 Sharpe |
|---|---|---|---|---|---|---|---|
| momentum | +0.37 | 0.04 | 0.552 | FAIL | −0.30 / +0.31 | +2.2 | 0.08 |
| 52-week high | −2.63 | −0.32 | 0.162 | FAIL | −0.24 / −0.40 | −2.4 | −0.32 |
| low volatility | −2.19 | −0.22 | 0.245 | FAIL | −0.19 / −0.25 | −5.0 | −0.09 |
| short-term reversal | −2.43 | −0.28 | 0.197 | FAIL | +0.10 / −0.74 | +0.3 | −0.41 |
| profitability | — | — | — | NOT TESTABLE | — | — | — |
| value | +1.44 | 0.17 | 0.698 | FAIL | −0.15 / +0.72 | +0.8 | 0.26 |
| unchanged 10-K | +0.83 | 0.26 | 0.790 | FAIL | +0.27 / +0.26 | +2.1 | 0.44 |

- **No signal is close to the bar.** A pass needed an annualised excess
  Sharpe of about 0.79. The best is 0.26.
- **Three of the published effects pointed the wrong way here.** 52-week
  high, low volatility and reversal all trailed simply holding every member.
  The registration predicted several FAILs. This is consistent with these
  effects being weak or gone in US large caps after publication, and
  2017-2026 favoured the biggest, most volatile winners.
- **Unchanged 10-K is the most consistent and still far from evidence.**
  +0.27 and +0.26 Sharpe in the two halves, 0.44 without 2020, PSR 0.79.
  The original study found it strongest in small companies, so the S&P 500
  is where it should be weakest. A steady small number like this is what a
  real but tiny effect looks like, and also what luck looks like at 117
  months.
- **Value's second half (+0.72, PSR 0.95) is not a pass.** It is one half of
  one of seven trials, and the first half was negative. Choosing it now would
  be choosing the window after seeing it.
- **The worst-case delisting rule did not decide anything.** Without it
  every signal's Sharpe moves by less than 0.07.
- Deciles, turnover and cost drag were listed as information but the
  evaluator does not compute them. I did not add them after the run.

**What this licenses.** The stock factors family is closed at seven trials
with no pass, so no forward test is earned. Any variant (a fixed
profitability definition, small caps, other weights or windows) is a new
registration and adds to the family's trial count. After F9-F23, the record
is unchanged: nothing tested here has beaten simply holding the market.

---

## F22. Trend switching on the dashboard's 200-day rule: FAIL on every count; it cuts drawdowns and trades, not risk-adjusted return

*2026-11-20. Phase 16, V2_PROMPT 8k, approved as written before any run; code
committed (dbd74cd) before the runs; each run once. 16.1 on a scratch copy,
as registered; 16.2 read-only on snapshot `etf-2026-10-30`.*

**The rule** (the dashboard strip's, P7.7): Bull = close above its 200-day
average and the average higher than 20 days earlier; Bear = below and falling;
Flat = anything else.

### 16.2 Hold the market only while it is Bull, cash (3-month yield) otherwise

| market | window | switched CAGR | max DD | in market | hold CAGR | max DD | excess Sharpe | PSR (needs 0.9875) |
|---|---|---|---|---|---|---|---|---|
| SPY | 1993-12..2026-10 | 8.92% | -24.1% | 74% | 10.81% | -55.2% | -0.208 | 0.120 |
| IEF | 2003-06..2026-10 | 2.59% | -11.4% | 57% | 2.89% | -23.9% | -0.087 | 0.339 |
| GLD | 2005-10..2026-10 | 8.05% | -31.7% | 59% | 10.13% | -45.6% | -0.221 | 0.155 |
| UUP | 2008-01..2026-10 | 1.53% | -17.2% | 48% | 2.15% | -22.2% | -0.142 | 0.268 |

**Verdict: FAIL, 0 of 4.** Neither 2x costs nor fills a day later changes a
verdict. SPY's first half (1993-2010) is about even (+0.03); its second half
is clearly negative (-0.52, PSR 0.013). Bitcoin, information only (2021-12 to
2026-11, five years): 12.66% a year switched against 4.71% held, max drawdown
-34% against -69%, yet the monthly excess Sharpe is -0.025 (PSR 0.48): one
short window, two bear phases, not evidence.

### 16.1 Crypto strategies gated by the BTC trend (longs in Bull, shorts in Bear, none in Flat)

| child (parent) | trades, parent -> child | SR/trade | DSR | verdict |
|---|---|---|---|---|
| #7301 (#3214, V4.1 ETH) | 162 -> 73 | 0.113 -> 0.259 | 0.000 -> 0.000 | REJECTED: A2 |
| #7302 (#4027, core BTC) | 151 -> 74 | 0.184 -> 0.209 | 0.264 -> 0.406 | REJECTED: A1, A2 |
| #7303 (#5833, squeeze SOL) | 110 -> 45 | 0.145 -> 0.047 | 0.005 -> 0.012 | REJECTED: A1, A2, A6 |

In the OOS windows (2025-03 to 2026-10) the BTC trend was Bull 43%, Flat 13%,
Bear 44% of days, so the gate removed about half of every parent's trades.

**What the numbers show.**

- **The same trade-off as F8, F12, F14 and F17.** Switching on trend roughly
  halves the worst drawdown and gives up return; gating a strategy can lift its
  profit per trade but halves its trades, and the evidence does not grow. The
  best child (#7302) moved its DSR from 0.26 to 0.41, against 0.95 needed, and
  now fails A1 for too few trades.
- **It is not the rule's details.** Costs, a day's delay and either half of the
  window do not rescue any market.

**What this licenses.**

- **No strategy switches on the trend.** The strip stays dashboard context; the
  forward tests run unchanged.
- **Drawdown control is a risk preference, not an edge.** If smaller drawdowns
  matter more than return, the switched books deliver that, at the cost shown.
  That is a choice for the owner, not a finding of skill.
- **Another rule is a new hypothesis** (a different average, a momentum score,
  per-pair trends), with its own registration, counting this phase as trial 1.

---

## F21. P13 route A, drift after material agreements on 2005-2026 history: not testable on free data (the registered stop rule fired)

*2026-11-10. V2_PROMPT 8i, route A. No price was fetched for the test and no
return was looked at: this is the registered coverage check, run on SEC filings,
the point-in-time member list and Tiingo's free ticker list alone.*

- **Members:** 1,036 S&P 500 member intervals from 2004 (fja05680 plus 12 later
  Wikipedia changes), 495-507 members on every date from 2005.
- **Identity:** 969 intervals (93.5%) mapped to an SEC CIK, each checked against
  the company's own 10-K/10-Q history. Spot-checks rejected three looser methods
  before they were used (date pairing without a ticker fit, inferred renames, and
  full-text picks the ticker does not fit: Bear Stearns had mapped to Intuitive
  Surgical, SunGard to a Behringer Harvard fund). The last spot-checks, 29 of
  29, were right.
- **Events:** 7,919 eligible item 1.01 8-Ks (after the registered exclusions:
  22,257 at non-members, 7,117 with item 2.02 or 2.03, 2,376 within 20 trading
  days of an earlier 1.01, 609 amendments, 1,181 before 2005).

| | events | share | registered limit |
|---|---|---|---|
| at companies Tiingo's free data cannot price | 1,043 | **13.2%** | 5% |
| presumably lost at the 67 unmapped members | ~227 | 2.8% | 2% |

**Verdict: not testable on free data.** The test was not run, as the rule says.
The unpriced events are mostly 2005-2010 members later acquired or bankrupt
(Bear Stearns, Wyeth, BellSouth, Novell, Biomet): Tiingo's free list does not
carry them.

| years | events | unpriced |
|---|---|---|
| 2005-2010 | 3,795 | 22.5% |
| 2011-2015 | 1,531 | 8.0% |
| 2016-2026 | 2,593 | 2.6% |

**What this licenses.**

- **Route A as registered is closed.** It produced no evidence either way.
- **A 2016-on version would clear the coverage bar,** but choosing that window
  after seeing these counts is a change of rule. It may only be run as a new
  registration, approved before any price is fetched. No return has been seen,
  so such a registration would not be fitted to outcomes.
- **Route B is unaffected** (forward from 2026-11-09, no missing data).
- **The members, CIK map and filings stay** in stocks.db for route B and any
  later registration.

---

## F20. Pre-registered cross-sectional momentum, sector and country ETFs: FAIL; ranking by 12-1 momentum picked no better than holding all 26

*2026-11-08. Phase 14, `xsmom.py` on snapshot `xsmom-2026-11-06`. One fixed rule,
N = 1, written in V2_PROMPT 8h and approved by the owner before any of its data
was fetched; code committed (e304b7e) before the run; run once. 26 ETFs fixed by
launch cohort (9 original sector SPDRs, 17 original MSCI country funds), first
fill 2000-01-03, 26.8 years, 323 months. Read-only: nothing was written to
forge.db.*

| | CAGR | max DD | vol | Sharpe |
|---|---|---|---|---|
| book (top 3 sectors + top 6 countries) | 7.37% | -54.1% | 18.5% | 0.54 |
| equal-weight benchmark, same 26 | 7.63% | -57.9% | 18.6% | 0.55 |

**Verdict: FAIL.** Monthly book minus benchmark: annualised Sharpe **-0.062**, PSR
vs 0 **0.374** against the 0.95 needed. The book trailed by about a quarter of a
point a year, at the same risk.

Information only, not part of the verdict:

| | excess Sharpe | PSR |
|---|---|---|
| sectors sleeve alone (CAGR 9.20% vs 8.86%) | +0.050 | 0.602 |
| countries sleeve alone (CAGR 5.20% vs 6.17%) | -0.209 | 0.139 |
| 2x costs | -0.111 | 0.282 |
| fills one day later | -0.066 | 0.366 |
| 2000-2012, 156 months | -0.015 | 0.479 |
| 2013-2026, 167 months | -0.118 | 0.330 |
| top third minus bottom third (-0.31% a year) | -0.034 | 0.431 |

**What the numbers show.**

- **No selection skill, in either half.** Unlike F12, F14 and F17, this is not a
  risk trade: the book's volatility and drawdown match the benchmark's. It simply
  picked funds that did no better than the rest. The top third did not beat the
  bottom third (-0.31% a year).
- **Costs are not the reason.** Turnover was modest (20% of the book changed name
  a month), and the result was already negative before costs mattered: halving
  them cannot turn -0.06 into the +0.32 the pass needed.
- **Sectors: a whisper, not a result.** The sector sleeve alone was slightly
  ahead (+0.05, PSR 0.60). That is not evidence, and choosing it after seeing
  this table would be exactly the search the registration rules out.
- **Consistent with the literature's decay.** Industry and country momentum were
  published in 1997-99; this sample starts in 2000, and the later half is worse.

**What this licenses.**

- **The hypothesis is closed.** No forward test is earned.
- **Variants are new hypotheses.** A sector-only book, another lookback (6-1,
  3-1), another sleeve size or another universe each need their own registration
  before any run, and count this as trial 1 of their family.
- **Breadth alone did not help.** Phase 14 tested the lever F9-F17 pointed to,
  many independent bets per hypothesis, with a textbook signal on a universe free
  of survivorship bias. It still found nothing. Across crypto timing (F1-F11),
  ETF timing (F16), the ETF trend book (F17), TSP rules (F12, F14) and now
  cross-sectional selection, nothing in this repo has beaten simply holding the
  market it trades.

---

## F19. #5833 registered as the SOL squeeze forward test

*Registered 2026-11-07 as lineage strategy #3 `squeeze-sol-5833` (squeeze
family, SOL-USD 1h, DNA `a241465fd8809f42`, status `backtest_winner`,
adversary verdict REJECTED on A2, report 56; see F11).*

- **Why this one.** F11 licensed one hypothesis: squeeze on SOL, the only
  family/pair where most random trials made money in-sample (185/300). It
  offered two fixed parameter sets, the median of the 25 survivors or #5833,
  the one with no soft fails. #5833 was chosen because it is an existing
  candidate with a fixed DNA and an adversary report; the median would have
  been a new, never-tested cfg. **Its trades after 2026-10-29 were not looked
  at before choosing.**
- **N = 1 forward test.** The pass rule: PSR vs 0 ≥ 0.95 on forward trades
  only, i.e. SOL trades with signal at or after the end of its pinned
  validation window, 2026-10-29T02:00 UTC, the start F11 fixed. Re-runs of
  history do not count.
- **Expected:** about 110 trades at SR 0.15, at roughly 20 trades a year:
  **5–6 years.** That is the honest price of this hypothesis at 1h.
- **No re-tuning of any parameter from here on.** Any change creates a new
  candidate and restarts the clock.

`health.py` watches it through the `forward_test` marker, which promotes
nothing, from the next daily run (engine trades; no TradingView script is
needed for the count).

---

## F18. Pattern ledger: of 52 traditional market patterns, none is established; 5 are suggestive, about what luck would give

*2026-11-01. `patterns.py`, list and labels committed (e68a728) before the first
run. SPY from 1993, other ETFs from their start, macro from 1990 (Treasury, CBOE,
BLS) and 2000 (NY Fed), through 2026-10-30. A macro value is read only from its
release date. Windows never overlap; each pattern is compared with the same asset
on days the signal was off; Benjamini-Hochberg at q = 0.10 across the 40 patterns
with at least 8 windows. BLS values are today's vintage, so revisions are a small
remaining leak. Eight more could not be tested (`patterns.NOT_TESTED`).*

| label | count |
|---|---|
| SUPPORTED | **0** |
| SUGGESTIVE | 5 |
| OPPOSITE | 1 |
| NOT SUPPORTED | 34 |
| TOO FEW (under 8 windows) | 12 |

| suggestive | asset, days | on | normal | up | windows | p |
|---|---|---|---|---|---|---|
| Turn of the month | SPY, 4 | +0.4% | +0.1% | 63% | 405 | 0.022 |
| After a midterm election | SPY, 126 | +10.5% | +5.8% | 100% | 8 | 0.033 |
| Falling dollar lifts commodities | DBC, 126 | +6.9% | +0.6% | 56% | 27 | 0.061 |
| September is weak | SPY, 21 | -0.3% | +1.0% | 53% | 34 | 0.064 |
| Buy a 10% correction | SPY, 126 | +10.2% | +5.8% | 76% | 17 | 0.099 |

**What the table shows.**

- **Five at p < 0.10 from 40 tests is close to chance.** About four would clear
  that bar by luck alone. None survives the correction for testing this many.
- **The one result that does survive is backwards.** After a falling dollar, foreign
  stocks trailed US stocks: EFA minus SPY -4.2% against +0.8%, and ahead in only 15%
  of 27 windows. Both halves of the history agree.
- **The dollar and gold claim fails in the ledger too:** GLD +2.3% against +3.9%.
- **Many famous warnings did not hold.** After a death cross SPY rose 8.4% against
  5.8%. New highs, a 60% run-up, low VIX, Sell in May (still +4.0%, up in 76% of
  windows) and rising yields all failed as warnings.
- **Stocks' upward drift dominates.** Most stock patterns, good or bad, were up in
  70-90% of windows. This matches F12-F17.
- **The biggest macro events are too rare to judge.** Inversions, first Fed cuts and
  hikes, high inflation and Sahm signals have 3 to 7 windows, in one period of
  history. Some averages look large (inflation above 4%: SPY +0.1% against +14.1%,
  6 windows), but that is a reason to look closer, not evidence.

### What this licenses

Show these as context, with the evidence and the label. Do not act on them. None
is a trading rule, and a SUGGESTIVE label does not earn a place in one. The ledger
re-tests weekly, so labels can change as data arrives.

---

## F17. Pre-registered ETF trend book: FAIL against buy-and-hold; it cut risk more than return, but that is not what was tested

*2026-11-01. Phase 10, `etf_portfolio.py` on snapshot `etf-2026-10-30`. One fixed
rule, N = 1, written in V2_PROMPT 8d before any portfolio backtest existed, and
run once. First fill 2008-04-01, 18.6 years, 223 months, ten ETFs. Long or flat
on the 12-month return, each sleeve sized to 10% volatility, P9.2 costs, cash
earning nothing. Read-only: nothing was written to forge.db.*

| | CAGR | max DD (daily) | Sharpe | volatility |
|---|---|---|---|---|
| book | 3.72% | -8.6% | 0.96 | 3.9% |
| equal-weight benchmark | 7.17% | -32.3% | 0.76 | 9.7% |

**Verdict: FAIL.** Monthly book minus benchmark: annualised Sharpe -0.46, PSR vs
0 **0.032** against the 0.95 needed. The book trailed by about 3.7 points a year.

| annualised | book | benchmark |
|---|---|---|
| 2008-2009 | 1.62% | -0.43% |
| 2010-2019 | 3.77% | 6.98% |
| 2020-2026 | 4.17% | 9.46% |

**What the numbers show.**

- **The same trade as F12 and F14.** It won in 2008-09 and lagged for the 17 years
  after. It buys smaller drawdowns, not return.
- **Most of the gap is lower risk.** Mean notional was 0.55x (highest 1.20x, above
  1x on 3% of days), so the book sat about 45% in cash earning nothing. The rule
  as registered compares that with a fully invested benchmark.
- **Volatility-matched, it looks better but still does not clear the bar.**
  Information only, and chosen after seeing the result: scaling the benchmark to
  0.40x gives 2.91% CAGR and a -12.4% monthly drawdown, against the book's 3.72%
  and -6.8%. Excess Sharpe +0.23, PSR 0.838, below 0.95.
- **Robust to how it is run.** 2x costs: PSR 0.031. Fills one day later: 0.029.
  Borrowing at 3% above 1x: 0.031. Implementation does not explain the result.
- **Profit was not one lucky sleeve.** QQQ 23%, SPY 20%, GLD 14%, and the other
  seven 3-8% each. Every sleeve made money.

### Conclusion

A diversified, volatility-scaled 12-month trend book did not beat holding the
same ten ETFs. It gave a smoother ride with about half the return, and it did not
show that the smoother ride was better than simply holding less stock.

### What this licenses

- **No forward test.** Only a pass earns one.
- **Do not rewrite the test and call it the same one.** Changing the benchmark,
  paying interest on cash or adding leverage after this result would be a new
  hypothesis chosen with the answer in view. It would need its own registration
  and could not use this run as support.
- **Use the book's lesson as a risk choice, not a return source.** To reduce
  drawdowns, holding less stock did nearly as well, with no monthly trades. The
  equal-weight benchmark's 7.17% took no signals at all.
- **Caveats.** Ten ETFs chosen today carry hindsight. Cash at 0% is against the
  book, and 2008-2026 is one path that favoured US large-cap stocks.

---

## F16. Core family, daily, ten ETFs: all 8 testable candidates REJECTED on A2; the entries show no timing skill

*2026-11-01. P9.3, on the live DB: `equities.py --snapshot etf-2026-10-30`
(62,266 Tiingo adjusted bars, 1993-01-29 to 2026-10-30, sha256 c4d4ab7b...),
then `optimizer.py --family core --tf 1d --trials 100 --seed 9101` on SPY QQQ
IWM EFA EEM TLT IEF GLD DBC UUP (candidates #6301-#7300), then `adversary.py`
on every survivor with >= 30 OOS trades (adversarial_reports #63-#70). The
budget was declared before the run and spent once: 1,000 trials, all distinct.
Costs are the P9.2 model: no commission, half of a wide spread per side,
notional capped at 2x equity. There is no F15; the number was skipped.*

### The search

| ETF | passed OOS gate | of those >= 30 OOS trades | mean IS trades | trials with IS net > 0 |
|---|---|---|---|---|
| SPY | 19 | 5 | 18.7 | 97 |
| QQQ | 7 | 1 | 11.1 | 54 |
| IWM | 0 | 0 | 11.7 | 44 |
| EFA | 12 | 0 | 16.2 | 95 |
| EEM | 2 | 0 | 10.9 | 60 |
| TLT | 2 | 0 | 23.2 | 32 |
| IEF | 16 | 1 | 32.3 | 80 |
| GLD | 25 | 1 | 20.5 | 89 |
| DBC | 5 | 0 | 12.9 | 56 |
| UUP | 7 | 0 | 17.6 | 69 |
| **all** | **95** | **8** | 17.5 | |

### Adversary verdicts

All 8 are REJECTED. A2 is deflated by every core 1d trial (N = 1,000, pooled
SR variance 0.1103 on 626 trials with >= 10 trades): E[max SR] **1.081**. "Long
days" is the ETF's mean close-to-close return on days the candidate was long,
against its mean on all days of the window, in bps.

| # | ETF | full / OOS trades | SR/trade | PSR vs 0 | DSR | shorts | hard fails | soft fails | long days vs all days |
|---|---|---|---|---|---|---|---|---|---|
| 6377 | SPY | 111 / 40 | **0.274** | 0.999 | 0.000 | off | A2 | none | 3.4 vs 4.8 |
| 6389 | SPY | 100 / 32 | 0.235 | 0.992 | 0.000 | on | A2 | none | 5.6 vs 4.8 |
| 6321 | SPY | 107 / 40 | 0.224 | 0.990 | 0.000 | on | A2 A6 | A9 | 5.6 vs 4.8 |
| 6355 | SPY | 102 / 38 | 0.213 | 0.985 | 0.000 | off | A2 A6 | A9 | 3.4 vs 4.8 |
| 6331 | SPY | 128 / 44 | 0.179 | 0.982 | 0.000 | on | A2 | A9 | 3.8 vs 4.8 |
| 6460 | QQQ | 134 / 51 | 0.174 | 0.978 | 0.000 | off | A2 A6 | none | 6.8 vs 4.7 |
| 7045 | GLD | 96 / 31 | 0.158 | 0.943 | 0.000 | on | A2 | A9 | 9.7 vs 4.6 |
| 6954 | IEF | 128 / 39 | 0.125 | 0.926 | 0.000 | on | A2 A6 | A9 | 2.7 vs 1.2 |

**What the table shows.**

- **The bar is out of reach as computed, but the ceiling is partly noise.** One
  10-trade TLT trial (#6802, SR -5.6) accounts for almost half the variance, and
  the median trial has 21 trades. The verdict does not depend on that. These
  readings are information only; the rule is unchanged:

  | variance used | N | E[max SR] | best DSR (#6377) |
  |---|---|---|---|
  | declared: all >= 10 trades | 1,000 | 1.081 | 0.000 |
  | without #6802 | 1,000 | 0.787 | 0.000 |
  | only the 46 trials with >= 50 trades | 1,000 | 0.290 | 0.433 |
  | those 46, and N = 100 (one ETF's trials) | 100 | 0.225 | 0.702 |
  | SPY's own 100 trials | 100 | 0.490 | 0.010 |

  No candidate reaches 0.95 on any row, including rows built to be generous.
- **The best SR in the project is mostly market drift.** #6377's 0.274 beats
  every crypto candidate, but SPY returned less on its long days (3.4 bps) than
  on an average day (4.8 bps). No long-days gap reaches t = 2 on any candidate:
  the largest are GLD (1.49) and IEF (1.41). All 53 of SPY's long-only trials
  made money in-sample, and TLT, which fell, had 32 of 100 positive. A trial's
  profit tracks whether the ETF rose, not the signal.
- **Shorts lose.** Of the five candidates with shorts on, four lost money on
  them and one made +71. On IS net, DBC is the exception: 45 of 48 trials with
  shorts on were positive against 11 of 52 long-only.
- **A6 failed on 4 of 8.** They earn more entering a day later (#6355 +3,682 to
  +5,260). On daily bars these breakouts tend to pull back at once.
- **A7 is not evidence of a shared edge here.** Every candidate holds on at
  least one other ETF, but these ETFs also rose, and the bar needs only one of nine.

### Trades per hypothesis, against crypto 1h

| | crypto core, 1h | ETF core, 1d | |
|---|---|---|---|
| mean IS trades per trial | 188.5 | 17.5 | **10.8x fewer** |
| trials too thin for the SR variance (< 10 trades) | 0 of 300 (BTC) | 374 of 1,000 | |
| best candidate's trades per year | ~27 (#4027) | ~3.4 (#6377) | **~8x fewer** |
| best SR/trade | 0.184 | 0.274 | |
| E[max SR] | 0.234 (N = 300) | 1.081 (N = 1,000) | **4.6x higher** |

Daily bars gave 3 to 6 times the years and still far fewer trades per
hypothesis. A daily single-ETF breakout rule fires about three times a year,
so per-trade evidence builds at about an eighth of the 1h rate.

### Conclusion

Core on daily bars across ten ETFs and up to 33 years of data produced no
validated candidate. It has the highest per-trade SR so far, but that SR comes
from being long assets that rose, not from when it enters. Nothing passes A2 on
any reading of the ceiling, and four of eight also fail A6.

### What this licenses

- **No forward test from this run.** #6377 would need about 36 forward trades
  at SR 0.274, which is about 11 years, and its entries show no timing skill.
  A forward test would mostly measure SPY's drift.
- **This tests `core` at 1d, not trend following.** Core's ranges were set for
  1h crypto (EMAs of 5-80 bars, entries within 1-4% of the fast EMA), and it
  trades one ETF at a time with fixed-risk sizing. A real CTA holds a
  diversified, volatility-scaled book. F16 does not reject that.
- **The next honest test is the deferred portfolio mode, with drift removed.**
  It adds observations per hypothesis, which is what this run lacked. Score it
  against buy-and-hold of the same assets, or the drift will pass for skill.
- **Caveats.** The ten ETFs were chosen today, so the universe has hindsight.
  One spread figure covers 1993-2026, though A5 passes on all 8 at 2x. A target
  gapped through fills at the target, which understates winners slightly.

---

## F14. TSP on official share prices: F12's verdict stands; no tactical strategy beats 100% C, and the DSRs above 0.95 are not evidence

*2026-11-01. Daily G F C S I share prices from tspfolio.com (not tsp.gov, which
still answers 403) imported to `tsp_prices` source `tsp`: 5,868 rows,
2003-06-02 to 2026-10-30. F12's six strategies, config untouched, on F12's
exact window, 2004-10-11 to 2026-10-28: `run_all` on
`load_dataset(mode, end=2026-10-28)` with `start=2004-10-11`, because the
CLI has no end date. tsp_runs `data_mode='tsp'`; full report in
`docs/TSP_BACKTEST_OFFICIAL.md`. The same script on proxies reproduces F12 to
every printed digit, so all the differences below come from the data. Macro
inputs are the same in both runs.*

| strategy | CAGR % (F12 → now) | max DD % | Sharpe over G | IFTs | IR vs C | 2004-09 | 2010-19 | 2020- | walk-forward OOS Sharpe |
|---|---|---|---|---|---|---|---|---|---|
| 100% C | 11.1 → **11.2** | 55 → 55 | 0.56 → 0.50 | 0 | 0 | 2.0 | **13.4** | **15.2** | 0.86 → **0.86** |
| 60/40 C/F | 9.2 → 9.3 | 34 → 34 | 0.61 → **0.54** | 0 | −0.39 | 3.2 | 10.2 | 12.6 | — |
| dual momentum (12 m) | 10.1 → 9.2 | 36 → 35 | 0.55 → 0.45 | 62 → 54 | −0.17 | 9.4 | 7.1 | 11.7 | 0.47 → 0.45 |
| trend filter | 9.5 → 9.8 | 34 → 34 | 0.60 → 0.53 | 24 → 24 | −0.16 | **10.9** | 9.2 | 9.7 | 0.72 → 0.74 |
| regime switch | 8.1 → 8.8 | 22 → **20** | 0.57 → 0.53 | 168 → 167 | −0.23 | 8.6 | 7.8 | 10.1 | 0.55 → 0.51 |
| shift capture | 7.5 → 9.0 | 35 → 35 | 0.44 → 0.47 | 126 → 87 | −0.26 | 5.2 | 9.7 | 10.7 | 0.58 → 0.71 |

Sub-period columns are CAGR % on official prices.

- **The verdict does not change.** Every tactical strategy again wins
  2004-09 (by 3-9 points a year), then trails 100% C by 3.7-6.3 points in
  2010-19 and 3.5-5.5 in 2020-26. Over the whole period none beats C.
  P(beats C): 0.11 to 0.22. Drawdowns of 20-35% against 55% are still what
  they buy, and 60/40 still does that with no IFTs and the best Sharpe.
- **Sharpes fall because G was understated more than F12 said.** The real G
  Fund made 3.01%/yr against the proxy's 1.79%: 1.2 points a year, about 1.5
  before 2020 and 0.4 after. F12 called this "slightly too low". That gap
  alone accounts for 100% C's drop from 0.56 to 0.50; its CAGR barely moved.
- **The DSRs above 0.95 are not evidence. Do not read them as a pass.** 100%
  C, 60/40, trend filter and regime switch now show 0.96-0.97, although all
  four Sharpes fell. The cause is the noise ceiling, which dropped from 0.29
  to 0.13 because one of the 31 trials changed. On proxies, shift capture at
  `min_confidence` 0.7 went 100% G in January 2009 and stayed there for 17
  years (Sharpe −0.13). On official prices the same config kept trading to
  2011 (Sharpe 0.53). That one path set F12's trial variance. Scored against
  F12's ceiling, the official DSRs are 0.77-0.88, all failing. So the DSR
  here moves on one config's path, and buy-and-hold passing shows that it
  measures premium over G, not tactical skill. The test that matters is
  against C, and that one is still negative.
- **Trend filter is still the only tactical candidate that holds up.** 24
  IFTs on both data sets, Sharpe 0.48-0.58 across 15 settings, 0.53 at lag 2,
  walk-forward 0.74. Its cost against C is 1.4 points a year over the
  whole period and 4-5.5 since 2010. Dual momentum falls to the worst Sharpe
  of the set: its 2004-09 CAGR drops from 12.9 to 9.4. The likely reason is
  that the I Fund made 1.7 points a year less than the proxy in that period,
  but I did not isolate it.
- **Shift capture looks better and is still not usable.** Its threshold
  range tightens from −0.13..0.57 to 0.46..0.53, and lag 2 moves CAGR by 1.2
  points instead of 2.9. But replacing the data moved its CAGR by 1.6 points
  and cut its IFTs by 30%, while C's proxy correlates 0.99 with the fund. A
  strategy that sensitive to small price differences is still following its
  path, and it still trails C.

**How closely the proxies tracked** (2004-10-11 to 2026-10-28, 5,522 common
days; I is the VEU/EFA splice):

| fund | proxy | daily correlation | tracking error %/yr | fund CAGR % | proxy CAGR % | gap | gap 2004-09 / 2010-19 / 2020- |
|---|---|---|---|---|---|---|---|
| C | SPY | 0.994 | 2.1 | 11.24 | 11.13 | +0.12 | +0.14 / +0.16 / +0.05 |
| S | VXF | 0.997 | 1.9 | 10.29 | 10.21 | +0.08 | −0.11 / +0.27 / −0.01 |
| I | VEU/EFA | 0.935 | 7.5 | 7.20 | 7.03 | +0.17 | −1.69 / +0.79 / +0.98 |
| F | AGG | 0.805 | 3.1 | 3.20 | 2.93 | +0.27 | +0.38 / +0.33 / +0.11 |
| G | 13-w bill accrual | 0.474 | 0.2 | 3.01 | 1.79 | +1.22 | +1.47 / +1.67 / +0.36 |

C and S were close to perfect. I's long-run match hides offsetting gaps of
up to 1.7 points a year. F's correlation was 0.60 before 2010 and 0.90+ after,
and AGG fell 6.5% against the F Fund's 3.8% from 2008-09-12 to 2008-10-27. G
was the proxy that mattered, because it sets every Sharpe here.

**Data checks.** Header parsed, no blanks or duplicates, largest gap 5 days
(2006-12-29 to 2007-01-03, and Sandy in 2012), last C 122.3804 on 2026-10-30.
Dates line up with the proxies at lag 0. Returns on 2008-09-12..10-27,
2020-02-19..03-23 and 2024-12-31..2025-12-31 agree with the proxies, apart
from the F gap above. Two weaknesses, neither tested for effect: prices to
2008-06-30 are at 2 decimals, so G shows about 200 flat days a year before
then. Rows on Columbus and Veterans Days through 2012 look filled in: they
carry 4 decimals among 2-decimal neighbours, and they are the only days G ever
falls.

**What this licenses.** F12 stands: use the module for regime, drawdown state
and the move budget, not as a source of return over 100% C. `live_strategy`
stays `trend_filter`; nothing was tuned. The TSP DSR should not be used as a
gate while one config can move its ceiling by half. `tsp.gov` still refuses
scripts and this CSV is a one-off, so the daily report falls back to proxies
a few days after 2026-10-30, unless newer official prices are imported.

---

## F13. #4027 registered as the pre-registered forward test

*Registered 2026-10-30 as lineage strategy #2 `core-btc-4027` (core family,
BTC-USD 1h, long only, DNA `1352d45c01b6bcd2`, status `backtest_winner`,
adversary verdict REJECTED; see F9).*

- **N = 1 forward test.** This is the one test F9 licensed.
- **Pass rule:** PSR vs 0 ≥ 0.95, on forward trades only: the paper loop
  plus `health.py`'s forward window. Re-runs of history do not count.
- **Expected:** about 76 trades at SR 0.184.
- **No re-tuning of any parameter from here on.** Any change creates a new
  candidate and restarts the clock.

`health.py` watches this one through the `forward_test` marker on the
lineage row (`lineage.py forward-test`, also set on #3214), which promotes
nothing. Paper alerts reconcile by lineage
name, so TradingView must run the `pine_export.py --strategy 2` script
(`SF_core-btc-4027.pine`), not the `--candidate 4027` one.

---

## F12. TSP module, first backtest (proxy data): no tactical strategy beats 100% C after 2009; they buy smaller drawdowns, not return

*2026-10-29. Branch `feature/tsp-tactical`: `tsp_data.py --update` on the
live DB, then `tsp_backtest.py --data proxy` (tsp_runs, tsp_ifts; full report
in `docs/TSP_BACKTEST.md`). The official TSP share prices are not imported
yet (tsp.gov returns 403 to scripts), so this run is on proxies: C=SPY,
S=VXF, I=VEU (EFA before 2007), F=AGG, G = 13-week T-bill accrual. The proxy
G understates the real G Fund, so every G-heavy line here is slightly too
low. Trading starts 2004-10-11, once every proxy has 260 days of history.
Fill lag 1 day; max 2 flexible IFTs per month, then G only. Parameters are
the config defaults, set before the first run. The two code changes made
after the first run were fixes to rule semantics, not tuning: a
de-risking fallback that fired on risk-on flags, and up and down regime
changes scored as one flag type.*

| strategy | CAGR % | max DD % | Sharpe (over G) | IFTs | 2004-09 | 2010-19 | 2020- | walk-forward OOS Sharpe |
|---|---|---|---|---|---|---|---|---|
| 100% C | **11.1** | 55 | 0.56 | 0 | 1.8 | **13.3** | **15.1** | **0.86** |
| 60/40 C/F | 9.2 | 34 | **0.61** | 0 | 3.0 | 10.0 | 12.6 | — |
| dual momentum (12 m) | 10.1 | 36 | 0.55 | 62 | **12.9** | 7.3 | 11.4 | 0.47 |
| trend filter (C vs MA200, monthly) | 9.5 | 34 | 0.60 | 24 | 10.1 | 8.8 | 9.5 | 0.72 |
| regime switch | 8.1 | **22** | 0.57 | 168 | 8.0 | 7.0 | 9.3 | 0.55 |
| shift capture | 7.5 | 35 | 0.44 | 126 | 5.0 | 8.2 | 7.9 | 0.58 |

Sub-period columns are CAGR %. Walk-forward picks each strategy's parameters
on 6 years by Sharpe and scores them on the next 3. 100% C's line is the
same windows held throughout.

- **The 2008-09 pattern is exactly what you were warned about.** Every
  tactical strategy wins 2004-09 by 3-11 points a year, because it was out of
  the 55% drawdown. It then trails 100% C by 4.5-6.3 points a year in 2010-19
  and by 3.7-7.2 in 2020-26. Over the whole period none of them beats C.
  Information ratio vs C: −0.10 to −0.39. P(beats C): 0.03 to 0.33.
- **What they do buy is smaller drawdowns:** 22-36% against 55%. Holding
  60/40 does that too, with no IFTs, and has the best Sharpe here.
- **Nothing is distinguishable from luck.** Deflated against the 31
  configurations run, every DSR is below 0.95 (0.76-0.94), including
  buy-and-hold's. The noise ceiling is low (0.29 annualised), but none of the
  strategies clears it by a margin.
- **Slower is better, as expected under 2 moves a month.** The
  monthly trend filter (24 IFTs in 22 years) has the best Sharpe of the
  tactical set, the best walk-forward line, and a flat sensitivity
  (Sharpe 0.54-0.66 across 15 settings). The fast, flag-driven strategies
  trade 5-7 times as much and do worse.
- **Shift capture is fragile; do not act on it.** Its Sharpe ranges from
  −0.13 to 0.57 across five confidence thresholds. With the fill one day
  later (lag 2) it goes from 7.5%/yr at Sharpe 0.44 to 10.3%/yr at 0.60.
  A result that moves that much with timing is noise around the
  budget-spending path, not an edge. Its flags' hit rates sit around 55%
  with mean edges of a few tenths of a percent over 21 days: too small to
  be worth a scarce move.

**What this licenses.** Use the module for what it measures well: the regime,
the drawdown state and the move budget. Do not use it as a source of
return over 100% C. If you want a tactical rule, the monthly 200-day trend
filter is the only candidate whose evidence is not contradicted by its own
robustness checks, and what it offers is drawdown control (34% vs 55%) at a
cost of about 1.7 points a year since 2004 (about 5 since 2010). Re-run on
the official TSP prices once the CSV is imported (`--data tsp`): the real G
Fund pays more than T-bills, which helps every G-heavy strategy a little,
and the I Fund's index is not the same as VEU/EFA. The daily report's
`live_strategy` was switched from `shift_capture` to `trend_filter` on
2026-10-29, after this run.

---

## F11. Squeeze family, 1h: all 14 testable candidates REJECTED on A2; per-trade SR is the same ~0.1–0.2, on fewer trades

*2026-10-29. P6.3, run from the claude-dev container on the live DB:
`optimizer.py --family squeeze --tf 1h --trials 300 --seed 6101`
(candidates #5101–#6300), then `adversary.py` on every squeeze survivor with
≥ 30 OOS trades (adversarial_reports #49–#62). The optimizer committed one
row per trial and is now restartable (§10.9). The run took about 6 minutes.*

**The hypothesis came from F6, not from a search.** Big 24h moves follow
low volatility and start near the 30-day extreme they move toward. Squeeze
enters long when all three hold:

- the 90-day percentile of Bollinger bandwidth (as `features.py` computes
  it) is ≤ `compression_pctile`;
- close breaks the previous `breakout_len` bars' high;
- close sits at ≥ `extreme_bias` of the 30-day range.

Shorts are mirrored. The stop is a fixed ATR stop with an R:R target. Six
parameters are searched.

### The search

| pair | trials | mean trades per trial (IS+OOS) | trials with IS net > 0 | median IS SR (≥ 20 trades) | passed OOS gate | ≥ 30 OOS trades | E[max SR] as A2 computes it |
|---|---|---|---|---|---|---|---|
| BTC | 300 | 60 | 44 | −0.164 | 0 | 0 | 0.530 |
| ETH | 300 | 57 | 107 | −0.030 | 19 | 5 | **3.486** (see below) |
| SOL | 300 | 69 | **185** | **+0.055** | 25 | 9 | 0.380 |
| XRP | 300 | 21 | 83 | −0.074 | 0 | 0 | **7.814** (see below) |

- **The family trades rarely.** A squeeze trial takes about 60 trades in
  5½ years. A core trial took 230–260 on BTC and ETH. The extra filtering
  costs evidence per hypothesis, which F9 named as the binding constraint.
- **On XRP the family barely trades.** The mean is 21 trades, and 158 of
  300 trials have fewer than 10 IS trades, because XRP's history starts in
  2023-07 and 90 days of it go to the percentile's warmup.
- **SOL is the first pair where the typical trial makes money.** 185 of 300
  squeeze trials are profitable IS, and the median IS SR is +0.055. Across
  every family and pair since per-pair seeds, no median was above +0.005
  (core BTC). The other medians run from −0.264 (V4.1 BTC) to −0.03, and
  V4.1's XRP median of −1.41 comes from the mis-costed pre-F4 run.
- **BTC is the opposite.** Only 44 of 300 squeeze trials are profitable,
  with a median of −0.164, and none passed the OOS gate. So the squeeze
  pattern is not a family-level edge either. See "What this licenses".

### A2's benchmark on ETH and XRP is broken by one degenerate trial each

`MIN_TRADES_FOR_SR_VARIANCE = 10` was set when V4.1's degenerate trials
were the few-trade ones (V2_PROMPT §1 finding 5). Squeeze has a new kind:

- **#5518 (ETH)** took exactly 10 IS trades, all stopped out. Its returns
  are almost identical, so SR = mean/std = **−19.4**.
- **#6166 (XRP)** did the same at **−32.2**.

Either trial alone inflates its pair's SR variance about 50×. ETH goes from
0.018 to 1.45 and XRP from 0.044 to 7.28, so the benchmark goes from about
0.4 to 3.5 and 7.8.

This only ever makes A2 stricter, so it cannot produce a false pass. But it
could hide a real one, so every ETH candidate was re-checked at a sane
variance: trials with ≥ 20 trades, E[max SR] 0.389. **No result changes.**
The best ETH DSR at the sane benchmark is 0.002. Nothing was changed in
the code. A fix would be a written change to the variance rule, for
example a ≥ 20-trade floor or excluding trials whose returns have
near-zero dispersion. Because the fix makes A2 easier to pass, it should
be decided on its own, not inside a run that would benefit from it.

**Fixed after this run (2026-10-29, the commit after P6.3).** The variance
now also excludes trials whose per-trade return std is below 0.1 risk
units (`validation.MIN_RETURN_STD_RISK_UNITS`), tested only where
|SR| ≥ 1. The std is backed out of the stored SR and IS net, so no backfill
was needed. On the live table it removes exactly #5518 and #6166:

- ETH squeeze: E[max SR] 3.486 → 0.467.
- XRP squeeze: 7.814 → 0.725.
- The other 13 family/pair/tf groups are unchanged to the third decimal.

The ≥ 20-trade floor was rejected. It lowers the bar in 14 of 15 groups
(e.g. core SOL 0.301 → 0.262, squeeze SOL 0.380 → 0.346), so it loosens A2
on trials that were never degenerate. Both trials still count in N. No
verdict above changes: every ETH squeeze candidate stays at DSR ≈ 0
against 0.467.

### Adversary verdicts

All 14 are REJECTED, and A2 alone decides it. Columns: "need" is the SR
that would give DSR 0.95 at that trade count; "DSR (sane)" is DSR at the
≥ 20-trade variance, information only.

| # | pair | full trades / pf | OOS trades / pf | SR/trade | PSR vs 0 | E[max] | DSR | DSR (sane) | need | break-even N | soft fails |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 5868 | SOL | 100 / 1.50 | 36 / 1.34 | **0.196** | 0.978 | 0.380 | 0.029 | 0.061 | 0.53 | 1 | A4 A7 A9 |
| 5750 | SOL | 97 / 1.45 | 39 / 1.27 | 0.179 | 0.968 | 0.380 | 0.019 | 0.042 | 0.52 | 1 | A4 |
| 5967 | SOL | 86 / 1.46 | 33 / 1.40 | 0.177 | 0.959 | 0.380 | 0.023 | 0.049 | | 1 | A3 |
| 5841 | SOL | 106 / 1.37 | 41 / 1.24 | 0.155 | 0.954 | 0.380 | 0.008 | 0.020 | | 1 | A4 A9 |
| **5833** | SOL | 110 / 1.35 | 42 / 1.44 | 0.145 | 0.941 | 0.380 | 0.005 | 0.015 | 0.52 | 0 | **none** |
| 5716 | SOL | 119 / 1.31 | 40 / 1.46 | 0.127 | 0.926 | 0.380 | 0.002 | 0.006 | | 0 | A4 A5 A7 A8 |
| 5843 | SOL | 164 / 1.29 | 60 / 1.28 | 0.122 | 0.950 | 0.380 | 0.000 | 0.001 | | 0 | A8 |
| 5498 | ETH | 123 / 1.22 | 43 / 1.28 | 0.098 | 0.872 | 3.486 | 0.000 | 0.000 | 0.50 (sane) | 0 | A4 A8 |
| 5610 | ETH | 92 / 1.21 | 31 / 1.31 | 0.092 | 0.821 | 3.486 | 0.000 | 0.002 | | 0 | A3 A4 A7 |
| 5982 | SOL | 145 / 1.21 | 47 / 1.37 | 0.088 | 0.863 | 0.380 | 0.000 | 0.001 | | 0 | A4 A8 |
| 5565 | ETH | 153 / 1.19 | 55 / 1.46 | 0.087 | 0.865 | 3.486 | 0.000 | 0.000 | | 0 | A3 A7 A8 A9 |
| 5883 | SOL | 218 / 1.19 | 66 / 1.36 | 0.083 | 0.898 | 0.380 | 0.000 | 0.000 | | 0 | A7 A8 |
| 5629 | ETH | 138 / 1.16 | 48 / 1.20 | 0.077 | 0.825 | 3.486 | 0.000 | 0.000 | | 0 | A4 A5 A8 |
| 5630 | ETH | 98 / 1.14 | 35 / 1.23 | 0.070 | 0.762 | 3.486 | 0.000 | 0.001 | | 0 | A4 A5 A8 A9 |

**What the table shows.**

- **The per-trade SR is the same as before.** It runs 0.07–0.20 here.
  Core showed 0.06–0.18 and V4.1 0.08–0.19. A family designed from a
  measured pattern, with 6 parameters instead of 10 or 21, lands in the
  same place.
- **The bar is higher than core's, because the trials vary more.** SOL's
  E[max] is 0.38, against core's 0.30. Fewer trades per trial mean noisier
  trial SRs. At about 100 trades, passing needs SR ≈ 0.52–0.53, which is
  2.7× the best candidate.
- **#5833 (SOL) is the second report ever with no soft fails**, after
  #4027 in F9. It has 5/5 folds, a 100% plateau (worst PF 1.02), PF 1.27
  at 2× costs, and decays when delayed. It still has SR 0.145 against a
  ceiling of 0.38: DSR 0.005, break-even N 0. PSR vs 0 is 0.941, so it
  would fail even as the only trial ever run.
- **Shorts are on in every testable candidate.** All 14 with ≥ 30 OOS
  trades have `use_shorts` on, against 38 of 44 among all survivors. That
  is a trade-count effect: long-only squeeze trials rarely reach 30 OOS
  trades. It is not evidence that the short side carries the edge.
- **A6 is clean apart from one mild flag.** #5716 nets slightly more when
  delayed (+3,266 → +3,402, +4%). That is inside the 10% margin, so it
  passes. The other 13 decay, several sharply (#5565 +2,589 → +509), as a
  breakout entry should.
- **A7 rarely holds.** No SOL candidate transfers to BTC (PF 0.61–0.90).
  ETH holds for some (1.10–1.31), and XRP holds for none of the SOL
  candidates. This repeats the family-level split above: SOL and ETH
  partly agree, BTC disagrees.

### Conclusion

Three families and 3,300 trials per the A2 count (900 V4.1 + 1,200 core +
1,200 squeeze; 4,200 distinct 1h parameter sets in all) produce per-trade
SR of about 0.1–0.2. None comes within a factor of 2 of what A2 needs
at 1h on these pairs. The squeeze family was the best-motivated of the
three, built from F6's only Bonferroni-significant result, and it shifts
nothing.

### What this licenses

- **No more 1h random searches on these four pairs.** Three families
  designed in three different ways all land at SR 0.1–0.2. F9's
  recommendation now rests on three families, not two.
- **One hypothesis is worth pre-registering: squeeze on SOL.** It is the
  only family/pair where most random trials made money IS (185/300). It
  is a property of the family on that pair, not of one parameter set,
  which is the kind of signal F10 said a book would need. To test it
  honestly:
  1. Fix one parameter set **now**, before any forward data exists: the
     median of the 25 SOL survivors, or #5833 as the one with no soft
     fails. Write it down.
  2. Evaluate it at N = 1, on SOL trades after 2026-10-29 only.
  3. At SR 0.15 that needs about 110 trades. At about 20 trades a year,
     that is **5–6 years**.

  That is too slow to be the plan, but it is the honest price of this
  hypothesis at 1h.
- **Fix the SR-variance rule before the next search.** The ≥ 10-trade
  floor no longer screens out degenerate trials. A ≥ 20-trade floor, or a
  near-zero-dispersion exclusion, needs a written reason in its commit
  (§2: never loosen without one). It would not have changed any verdict
  here.
- **More observations per hypothesis remain the only lever.** A 15m
  timeframe (P2.4.3) would multiply squeeze's trade count by up to 4×, if
  the compression pattern survives the change of scale. F6 measured it on
  24h moves. A 15m test would be a new hypothesis, with its trial budget
  declared before it is run.

---

## F10. As a four-pair book, #4027 and #3214 get worse, not better; no verdict changes

*2026-10-29. P6.1: `portfolio.py --candidate 4027` and `--candidate 3214`
on a scratch copy of forge.db. Read-only; nothing was written to either DB.*

**What was run.** Each candidate's cfg trades BTC, ETH, SOL and XRP out of
one $10,000 pool at 1% risk per trade:

- the home pair on its pinned windows;
- every other pair at its own verified tick, on its windows as they stood
  when the candidate was pinned (the A7 cut).

Execution is the engine's. The book re-sizes each trade from the pool's
realised equity at entry. The home leg reproduces the adversary report
exactly: #4027 151 trades / +5,768 / DSR 0.264; #3214 162 / +3,882.

**#4027 (core, home BTC, long only)**

| full window | trades | net | PF | max DD % | SR/trade | daily SR, annualised |
|---|---|---|---|---|---|---|
| **BTC (home)** | 151 | +5,768 | 1.49 | 10.3 | **0.184** | **1.32** |
| ETH | 155 | +719 | 1.07 | 15.3 | 0.035 | 0.27 |
| SOL | 110 | −10 | 1.00 | 18.5 | 0.007 | 0.05 |
| XRP | 72 | −512 | 0.90 | 14.6 | −0.038 | −0.22 |
| **book** | 488 | +5,228 | 1.12 | **33.5** | 0.066 | 0.69 |

On the OOS windows: BTC 43t / PF 1.64 / SR 0.243 / daily 1.90. The book
has 152t / PF 1.11 / SR 0.066 / daily 0.71, and SOL loses 1,013.

**#3214 (V4.1, home ETH)**

| full window | trades | net | PF | max DD % | SR/trade | daily SR, annualised |
|---|---|---|---|---|---|---|
| BTC | 149 | −538 | 0.95 | 20.7 | −0.011 | −0.08 |
| **ETH (home)** | 162 | +3,882 | 1.31 | 12.6 | **0.113** | **0.89** |
| SOL | 157 | −2,041 | 0.83 | 32.2 | −0.072 | −0.53 |
| XRP | 79 | +2,428 | 1.37 | 11.3 | 0.147 | 1.01 |
| **book** | 547 | +2,185 | 1.05 | **46.3** | 0.035 | 0.38 |

On the OOS windows: ETH 50t / PF 1.62 / daily 1.75. The book has 180t /
PF 1.03 / daily 0.32.

**A2 for the book.** The book is deflated against the home pair's
own-family trials, since that is where the one selection happened.

| | SR/trade | trades | PSR vs 0 | E[max SR] | DSR | break-even N | A2 |
|---|---|---|---|---|---|---|---|
| #4027 BTC alone | 0.184 | 151 | 0.990 | 0.234 (300 core) | 0.264 | 2 | FAIL |
| #4027 book | 0.066 | 488 | 0.933 | 0.234 | 0.000 | 0 | FAIL |
| #3214 ETH alone | 0.113 | 162 | 0.934 | 1.069 (900 V4.1) | 0.000 | 0 | FAIL |
| #3214 book | 0.035 | 547 | 0.795 | 1.069 | 0.000 | 0 | FAIL |

**No verdict changes.** Both stay REJECTED on A2, and the book's A2 is
further from passing than the home pair's.

### What the book does that the single pair doesn't

- **It has the room to diversify, and the other pairs don't use it.** The
  pairs' daily returns correlate weakly: mean ρ 0.18 for #4027 and 0.21
  for #3214. The pairwise range is 0.06–0.32, with BTC–ETH and ETH–XRP the
  highest. Suppose four legs each matched the home leg's daily Sharpe. At
  ρ ≈ 0.2 the book's daily Sharpe would be about √(4 / (1 + 3·0.2)) ≈ 1.6×
  the home leg's. That would be about 2.1 for #4027 instead of 1.32.
- **It adds trades, not SR per trade.** A trade's return as a fraction of
  the equity it was sized from is the same in the book as alone. So the
  book's per-trade SR is just the pooled per-trade SR of the four pairs.
  The other legs' SR is 0.01–0.04 for #4027, so pooling drags 0.184 down
  to 0.066. That is below the ceiling of 0.234, so 3× the trades push DSR
  from 0.264 to 0.000. This is F9's point in another form: more
  observations help only an SR that is already above the ceiling.
- **The daily Sharpe halves.** #4027 goes 1.32 → 0.69 and #3214 goes
  0.89 → 0.38. The legs with no edge add variance and no return.
- **The drawdown triples.** #4027 goes 10.3% → 33.5% and #3214 goes
  12.6% → 46.3%. All four positions are open at once at times, each
  risking 1% of the pool, and the zero-edge legs have long losing runs of
  their own. A real book would need `risk_pct` near 0.3% per leg to match
  one pair's drawdown. That scales net down by the same factor and leaves
  every Sharpe unchanged.
- **The XRP leg of #3214 beats its home pair.** It shows SR 0.147 and PF
  1.37 on 79 trades, against ETH's 0.113. On the OOS window alone XRP is
  only PF 1.06, so most of that comes from the 2023-07 → 2025-11 IS span.
  And BTC and SOL lose. This is the A7 picture again: a pattern that holds
  on one pair out of three is what noise looks like at these trade counts.
- **The one number that looks better is not deflated.** #4027's book has
  PSR(daily SR > 0) of 0.955 over 1,992 days. That says the book is
  probably not a loser. It does not count the 300 draws that chose its
  parameters, and there is no trial distribution of daily Sharpes to
  count them against. It licenses nothing.

### What this licenses

- **A book is not a way around A2 for these candidates.** It would help
  a parameter set that carries roughly the same per-trade SR on every
  pair. That would be a family-level edge, not a pair-level fit. Neither
  candidate has one. Their transfer legs are at or near zero, and #3214's
  best leg is not its home pair.
- **Use `portfolio.py` as a check, not a rescue.** For a future candidate,
  a book SR per trade close to the home SR, with low pairwise correlation,
  would be real evidence of a family-level edge. A book that dilutes it,
  as here, is evidence of a pair-level fit.

---

## F9. Core family, 1h: the best candidate in the project still fails A2. Per-trade SR ~0.1 cannot be validated at 1h

*2026-10-29. P5.3's run on the live DB: `optimizer.py --family core --tf 1h
--trials 300 --seed 5301`, then `adversary.py` on eight core candidates
(adversarial_reports #41–#48). Numbers below are read from those rows.*

**Note on ids.** On the live DB, candidates #3901–#5100 are this run.
F2's and F8's #3901/#3902 were children registered on scratch copies only.
On the live DB those two ids are core BTC trials.

### What was run

The search used per-pair seeds 5301000–5301003: 1,200 trials, 1,200
distinct DNAs, all `family='core'`. A2 deflates each candidate against its
own pair's 300 core trials. The V4.1 trials are not counted (P5.2).

| pair | IS window | OOS window | trials | passed OOS gate | mean IS trades | SR variance (≥ 10 trades) | E[max SR], N = 300 |
|---|---|---|---|---|---|---|---|
| BTC-USD | 2021-05-17 → 2025-03-07 | → 2026-10-29 | 300 | 15 | 258 | 0.0065 | 0.234 |
| ETH-USD | 2021-05-17 → 2025-03-07 | → 2026-10-29 | 300 | 21 | 229 | 0.0055 | 0.216 |
| SOL-USD | 2021-06-30 → 2025-03-20 | → 2026-10-29 | 300 | 1 | 147 | 0.0108 | 0.301 |
| XRP-USD | 2023-07-26 → 2025-11-02 | → 2026-10-29 | 300 | 1 | 120 | 0.0163 | 0.369 |

This is the first family run since F4. The optimizer took each pair's tick
from `main.TICK_SIZE`, so XRP is costed correctly here, unlike in F1.

**The noise ceiling is 4–5× lower than V4.1's.** V4.1's E[max SR] was
1.07–1.11 (F1), from an across-trial SR variance of about 0.11. Core's
trials vary 7–20× less (0.0055–0.016). That is what fewer, narrower
parameters buy: the best of 300 draws is not far above the typical draw.
This is the bar P2.5 and P5.3 were trying to lower, and it did come down.

### Adversary verdicts

| # | pair | full trades / pf | OOS trades / pf | SR/trade | PSR vs 0 | E[max SR] | DSR | SR needed to pass | break-even N | hard | soft | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4027 | BTC (long) | 151 / 1.49 | 43 / 1.64 | **0.184** | 0.990 | 0.234 | **0.264** | 0.359 | 2 | A2 | — | REJECTED |
| 4171 | BTC (long) | 196 / 1.33 | 65 / 1.25 | 0.141 | 0.979 | 0.234 | 0.089 | 0.342 | 1 | A2 | A4 A5 A8 | REJECTED |
| 3976 | BTC (long) | 183 / 1.28 | 65 / 1.23 | 0.130 | 0.962 | 0.234 | 0.077 | 0.351 | 1 | A2 | A4 A5 | REJECTED |
| 5027 | XRP (long) | 114 / 1.32 | 34 / 1.71 | 0.129 | 0.923 | 0.369 | 0.004 | 0.500 | 0 | **A6** A2 | A7 | REJECTED |
| 4471 | ETH | 207 / 1.21 | 66 / 1.22 | 0.097 | 0.924 | 0.216 | 0.040 | 0.320 | 0 | A2 | A5 A8 A9 | REJECTED |
| 4053 | BTC (long) | 224 / 1.22 | 69 / 1.34 | 0.095 | 0.931 | 0.234 | 0.015 | 0.329 | 0 | A2 | A5 A8 A9 | REJECTED |
| 4281 | ETH | 308 / 1.21 | 84 / 1.47 | 0.086 | 0.939 | 0.216 | 0.010 | 0.301 | 0 | A2 | A4 A8 | REJECTED |
| 4683 | SOL | 185 / 1.14 | 67 / 1.24 | 0.060 | 0.799 | 0.301 | 0.000 | 0.396 | 0 | A2 | A4 A8 | REJECTED |

"SR needed to pass" is the per-trade SR that would give DSR ≥ 0.95 at that
candidate's own trade count, skew, kurtosis and ceiling. "(long)" means
`use_shorts` is off.

**All eight are REJECTED, and A2 alone decides it.** A1 passes for every
one: each has ≥ 114 full and ≥ 34 OOS trades. Take A2 away and seven of the
eight are FRAGILE or better. The SR range is 0.06–0.18, against ceilings of
0.22–0.30 on BTC, ETH and SOL and 0.37 on XRP.

### #4027 is the strongest candidate in the project, and it still fails

#4027 is BTC, long only: EMA 8/28/52, ADX > 31.9, rel vol ≥ 1.39 on a
25-bar mean, distance ≤ 3.19%, stop 3.2 ATR, R:R 2.5.

- **It has no soft fails, and A2 is its only fail.** Only one other report
  ever had that: #2716 in F1, before F4 tightened A4 and A7. Under those
  rules #2716 fails both. #4027 passes them.
  - A3: 5/5 folds profitable.
  - A4: 100% of neighbours profitable; worst neighbour PF 1.11.
  - A5: OOS PF 1.41 at 2× costs.
  - A6: decays properly when delayed, +5,768 → +4,225.
  - A7: ETH 1.15/44t and XRP 1.18/23t hold; SOL 0.70 does not.
  - A8: p95 drawdown 22%.
  - A9: +2,055 outside its best regime (chop).
- **Its DSR is 0.264.** That is the highest in any report so far. Every
  V4.1 candidate showed 0.000 at N.
- **It still sits below the ceiling.** SR 0.184 against E[max] 0.234.
  Because its SR is *below* the ceiling and not just close to it, more
  history at the same SR would push DSR toward 0, not toward 1. To pass at
  151 trades it would need SR 0.36, about twice what it shows.
- **Break-even N is 2.** It would pass only if it had been one of at most
  two trials. PSR against zero is 0.990, so as a single pre-registered
  hypothesis it would clear the bar. It was not one: it is trial 126 of
  the 300 BTC draws.

### #5027 also fails A6

#5027 (XRP) **improves when its fills are delayed one bar**: +3,102 →
+3,794 (+22%, 114 → 110 trades). That is beyond A6's 10% margin, so it is a
second hard fail. It is the signature of #590 and #3047. It is also the
second-best core candidate by OOS PF (1.71). Like the V4.1 leaderboard in
F1, the top of the OOS ranking holds the candidates most likely to be
noise. #4683 (SOL) also improves when delayed (+1,990 → +2,060, +3.5%),
inside the margin, and it is the weakest candidate here by every measure.

### What SR a candidate would need

A2 requires DSR ≥ 0.95. That means the SR must exceed the ceiling by about
1.645 standard errors, and the standard error is roughly
√((1 − skew·SR + (kurt−1)/4·SR²)/(n−1)). With these candidates'
skew/kurtosis (about 0.5 / 1.5):

| ceiling (pair, N = 300) | 100 trades | 150 | 200 | 300 | 600 | 1,000 |
|---|---|---|---|---|---|---|
| 0.216 (ETH) | 0.37 | 0.34 | 0.32 | 0.30 | 0.28 | 0.27 |
| 0.234 (BTC) | 0.38 | 0.36 | 0.34 | 0.32 | 0.30 | 0.28 |
| 0.301 (SOL) | 0.45 | 0.42 | 0.41 | 0.39 | 0.36 | 0.35 |

At the 150–300 trades a 1h strategy gets from 5½ years, a candidate needs a
per-trade SR of **about 0.30–0.36 on BTC/ETH and 0.39–0.42 on SOL**. That
is 2× the best core candidate and 3× the typical survivor. No amount of
history brings the bar below the ceiling itself (0.22–0.30), and every
candidate in both families is below it. A bigger search raises the bar:
at BTC's variance, E[max] is 0.233 at N = 300, 0.267 at 1,200 and 0.279 at
2,100.

### Conclusion

**Two families and 2,100 trials per the A2 count (900 V4.1 trials per pair
plus 1,200 core; 3,000 distinct 1h DNAs in all) produce per-trade Sharpe of
about 0.1, at best 0.18–0.19.** Neither family has a parameter set that can
be told apart from the best of its own random draws at 1h on these pairs.

- V4.1 failed because its ceiling was very high (about 1.08).
- Core lowered the ceiling to 0.22–0.30, which is what a smaller, ablated
  family should do, and still failed: the candidates' SR did not rise with
  it.
- The edge, if it exists, is about SR 0.1–0.2 per trade. The data offers
  about 150–300 trades per candidate. At that size, any search over more
  than a handful of parameter sets makes validation impossible.

This is the "written finding" branch of Phase 2's definition of done,
for **1h**, now for two families.

**What this licenses.**

- **No more random search at 1h on these pairs**, for either family. More
  trials raise the ceiling. A third family searched the same way will hit
  the same wall unless its per-trade SR is about 2× anything seen so far.
- **A pre-registered forward test of #4027 is the one honest test left.**
  At N = 1 the bar is PSR vs 0 ≥ 0.95, and at SR 0.184 that takes about
  76 trades. #4027 trades about 28 times a year, so that is roughly
  **2.7 years** of trades after 2026-10-29. Those trades must come from
  the paper loop (P4) or `health.py`'s forward window, not from re-running
  history. If SR holds, it passes; if it halves to 0.1, it needs about 260
  trades (~9 years). This is slow, and it is still the only path that does
  not pay for the 300 draws that found it.
- **More observations per hypothesis.** Finer timeframes (P2.4.3, 15m)
  or more liquid pairs raise n per candidate. That only helps if the
  per-trade SR survives the change of timeframe. It is a new hypothesis,
  to be searched with a small, fixed trial budget declared in advance.

---

## F8. Trading V4.1 only on chop days doubles SR per trade, but the evidence stays the same

*2026-10-28. P5.4: `filters.py --filter "regime==chop" --register` on #3214
and #2716, then `adversary.py` on both children and both parents. Run on a
scratch copy of forge.db; nothing was written to the live DB.*

**What was tested.** The tag is P3.4's: chop means the last completed UTC
day had daily ADX(14) < 20. The filter is checked at the signal bar, and
only signals on chop days are let through. The threshold was not tuned:
one value, one trial per parent. The engine gets the tag from
`FeatureComputer.regime()`, with the same bounds A9 uses. `regime` is a
new categorical filter feature (`==` / `!=`).

**Caveat on independence.** F7 picked chop as the best regime per trade,
across annotated trades that include these two candidates' own IS and OOS
trades. So this is not an out-of-sample test of the hypothesis. It shows
what the filter costs and earns on the trades that suggested it.

**Parent vs child on the pinned windows**

| | IS trades / pf / net | OOS trades / pf / net | blocked IS (net) | blocked OOS (net) |
|---|---|---|---|---|
| #3214 ETH parent | 112 / 1.15 / +1,279 | 50 / 1.62 / +2,308 | | |
| #3901 = #3214 chop only | 19 / 2.06 / +1,361 | 11 / 1.58 / +474 | 93t (+74) | 39t (**+1,864**) |
| #2716 BTC parent | 99 / 1.29 / +2,081 | 40 / 1.45 / +1,266 | | |
| #3902 = #2716 chop only | 27 / 1.41 / +712 | 24 / 1.96 / +1,400 | 73t (**+1,046**) | 16t (−148) |

`filters.py`'s own test of a helpful filter is that the blocked trades net
negative in both windows. Neither child passes it:

- On #3214 the blocked trades made money in both windows. Most of the
  OOS profit (+1,864 of +2,308) was in trades the filter removed.
- On #2716 the filter helps OOS (PF 1.45 → 1.96, blocked −148). But it
  throws away +1,046 of IS profit, so the OOS gain is one-window evidence
  on 16 blocked trades.

**Adversary**

| | full trades / pf | SR/trade | PSR vs 0 | DSR (N = 901) | break-even N | hard | soft | verdict |
|---|---|---|---|---|---|---|---|---|
| #3214 parent | 162 / 1.31 | 0.113 | 0.934 | 0.000 | 0 | A2 | A7 A8 | REJECTED |
| #3901 child | 30 / 1.86 | 0.286 | 0.949 | 0.000 | 0 | **A1** A2 | A4 A7 A9 | REJECTED |
| #2716 parent | 139 / 1.34 | 0.141 | 0.957 | 0.000 | 1 | A2 | A4 A7 | REJECTED |
| #3902 child | 51 / 1.67 | 0.237 | 0.957 | 0.000 | 1 | **A1** A2 | A4 A7 A9 | REJECTED |

E[max SR] is 1.07 (ETH) and 1.09 (BTC) over 901 V4.1 trials per pair:
900 from the search plus the child. Since P5.2 that count covers V4.1
trials only.

**What this shows.**

- **The filter changes the per-trade numbers, not the evidence.** SR per
  trade roughly doubles (0.11 → 0.29, 0.14 → 0.24), and PF and drawdown
  improve (A8 p95 DD 27% → 11% on #3214). But trades drop 3–5×.
  - PSR against zero, which asks how sure we are that SR > 0 at all, does
    not move: 0.957 → 0.957 on #2716 and 0.934 → 0.949 on #3214.
  - Break-even N stays at 0–1. The filter turns many weak trades into a few
    better ones and buys no extra certainty.
- **A1 now fails on both children.** OOS has 11 and 24 trades, against a
  floor of 30. The full windows have 30 and 51 trades, so #3902 clears the
  full-window floor of 50 by one trade. That turns a single hard failure
  (A2) into two.
- **A9 fails by construction.** A chop-only strategy has no trades outside
  its one regime. A9 working as intended here is not new information.
- **A4 and A7 get worse.** A4's worst neighbours go below PF 1.0 (0.93,
  0.98), though 98% of neighbours stay profitable. A7 cannot pass: the
  other pairs' chop-day OOS windows hold only 7–17 trades.
- **A3 holds up only partly.** #3902 has 4/5 profitable folds. #3901 has
  3/5, on 4–7 trades per fold.

**What this licenses.** Nothing. `regime == chop` is not a filter for
V4.1. F7's "chop earns most per trade" is real on these trades, but trend
days are profitable too, just less so per trade. Removing them costs more
in sample size than it gains in per-trade quality. If regime is used again,
it should be as a sizing input (more risk on chop days), so no trades are
lost. That would be a new hypothesis, which needs trades the F7 sample
did not contain.

---

## F7. Regime tag: at 1h it is decided by the entry rule; on daily bars no candidate is single-regime

*2026-10-26. `features.RegimeTagger` and adversary A9 (P3.4), run on a
scratch copy of forge.db.*

- **The spec's literal tag is decided by the entry rule.** The spec says:
  slow EMA slope plus ADX at signal time, on the trade's own 1h bars. But
  V4.1 only enters when 1h ADX is above its threshold and the slow EMA
  slopes the trade's way. So across #2716, #3214, #3047 and #2764:
  - **No trade was ever tagged chop** (0 of 627).
  - The tag mostly repeats the trade's direction. Long-only #2764 is 100%
    trend_up with a 24-bar slope.

  An A9 built on that tag would fail every long-only candidate by
  construction.
- **As built,** the regime is the market state on the **last completed UTC
  day** before the signal:
  - trend_up or trend_down from the 5-day slope of the daily 50-EMA, when
    daily ADX(14) ≥ 20;
  - chop when daily ADX is below 20.

  It uses no data after the signal. The tag is stored in a new
  `trade_features.regime` column and is filled at annotation time. Existing
  rows are filled by `python features.py --backfill-regime`. On scratch,
  that tagged 3,166 of 3,206 rows; 40 fall in the first 55 days, before the
  daily EMA has warmed up.
- **A9 (soft).** It fails if the full-window trades outside the most
  profitable regime net ≤ 0. Two cases fail automatically: a strategy that
  trades only one regime, and one whose other regimes only give back money.

| | trend_up | trend_down | chop | best | net outside best | A9 |
|---|---|---|---|---|---|---|
| #2716 BTC (long-only) | +1168 / 50t | **−197 / 38t** | +2743 / 50t | chop | +972 | PASS |
| #3214 ETH | +1687 / 61t | +700 / 69t | +1706 / 30t | chop | +2388 | PASS |
| #3047, #3533, #2764 (from the prototype) | | | | | +733 to +1634 | PASS |

**What this shows.**

- **No verdict changed.** Both re-run candidates keep the soft fails from F4
  and stay REJECTED on A2.
- **A9 passes all five candidates tested.** Unlike A4 before F4, that is not
  because the bar is loose. Each of them really did make money in at least
  two daily regimes. A9 will bite on a strategy that only worked in, say,
  the 2024 bull run. None of the current leaders is one.
- **The surprise is chop.** Across all annotated trades (overlapping
  candidates, so treat this as a direction, not a size), chop days earn
  +51.7k on 936 trades, about +55 per trade. trend_up earns +14.3k on 1,126
  (+13 per trade) and trend_down +12.7k on 1,104 (+11 per trade). This is a
  1h trend-entry system, and it earns most per trade when the daily chart
  has no trend, meaning hourly bursts inside a daily range. It fits F6:
  big 24h moves follow low volatility. It is worth one P3.2-style
  evaluation of `regime == chop` once there are new trades to check it on.
  It is not a filter yet.

---

## F6. Event fingerprints: before a big day, volatility is LOW; context feeds are too young to say anything

*2026-10-26. `fingerprint.py` (P3.3), run against a scratch copy of
forge.db: 7,104 windows stored (BTC, ETH, SOL from 2021; XRP from 2023). A
rerun replaced rows instead of adding them.*

**Definition as built.**

- Windows of 24 bars are laid on one grid, so they never overlap.
- A window is a **move** if |close[i+24] − close[i]| ≥ K × ATR14[i].
- Features are read at bar i, the window's start, so nothing after i is
  used.
- My first version scanned bar by bar for moves but used the grid for
  non-moves. That made 83% of windows "moves" and skewed `hour` and
  `wick_ratio`, so it was discarded.

**K = 3, as specified, is not an event.**

- 31–34% of 24h windows on every pair clear 3 hourly ATRs.
- In hourly-ATR units, the median 24h move is 1.9 and the 95th percentile
  is about 8.
- At K = 3 the comparison is bigger days against smaller days. The report
  warns about this, and `--k` is a CLI option.
- K = 8 is about the top 5% of windows (349 moves out of 7,104) and is the
  reading that answers the question.

**Full history, OHLCV features, K = 8.** "Bonferroni" means the result still
passes p < 0.05 after correcting for the 150 AUCs tested.

| feature | AUC all | up | down | Bonferroni |
|---|---|---|---|---|
| vol_regime_pctile | 0.32 | 0.35 | 0.28 | yes |
| atr_pct | 0.33 | 0.35 | 0.32 | yes |
| bb_bw / bb_bw_pctile | 0.35 / 0.36 | 0.36 / 0.38 | 0.34 / 0.34 | yes |
| rv7_ann_pct | 0.40 | 0.40 | 0.40 | yes |
| vol_of_vol | 0.41 | 0.43 | 0.37 | yes |
| dist_30d_low_pct | 0.44 | 0.50 | **0.38** | all, down |
| dist_30d_high_pct | 0.47 | **0.42** | 0.53 | up |
| stretch_slow_ema_pct | 0.51 | **0.59** | 0.43 | up |
| dow | 0.56 | 0.52 | 0.60 | down |
| ret_24h, hour, consec_closes, rel_vol | 0.50–0.53 | | | no |

**What the table shows.**

- **Low volatility comes before big moves, and that is partly built in.**
  The threshold is K × ATR at bar i. A quiet bar i, or a weekend, which
  explains `dow` and `is_weekend`, makes a move in ATR units easier to
  reach. Volatility compression before expansion is also a real, known
  pattern. This table cannot separate the two explanations. A threshold in
  units of daily or 30-day volatility could, and would be the next step if
  this matters.
- **The directional features point to continuation, not reversal.**
  - Up-moves start closer to the 30-day high (AUC 0.42 on distance from the
    high) and further above the slow EMA (0.59).
  - Down-moves start closer to the 30-day low (0.38).
  - The pooled AUCs are about 0.5 because the up and down effects cancel.
- **These p-values are too small.** The four pairs move together on the same
  days, so 349 moves are perhaps 150 distinct market days. Even so, the
  volatility features are many standard errors from 0.5. The directional ones
  are close enough to the bar that they should be treated as hypotheses.
- **Context-feed era.** The collector has 54 days of data (2026-09-02 →
  2026-10-26), not the ~1 month the spec assumed. That gives 212 windows:
  70 moves at K = 3 and **9** at K = 8. The best context features at K = 3
  are fear_greed_chg_30d 0.61 and funding_rate_chg_30d 0.61, on 22–31 moves,
  and none pass Bonferroni. 30-day changes have existed only since
  2026-10-02. Nothing about funding, open interest, DVOL or the order book
  can be concluded yet. Re-running in about 3 months gives roughly 4× the
  data.

**What this licenses.** Nothing for trading. Two hypotheses are worth one
`feature_evals` / `filters.py` trial each, later:

1. V4.1 entries should avoid high-volatility regimes. This is already the
   opposite of what vol_of_vol suggested in P3.2, where its AUC was 0.58,
   higher in winners. That disagreement is itself a reason for caution.
2. Breakout entries near the 30-day extreme in the trade's direction.

The trap filters already approximate both.

---

## F5. vol_of_vol does not clear the P3.2 gate once duplicate trades are removed

*2026-10-26. `feature_evals.py`, run on a scratch copy of forge.db.*

- **The 0.611 was inflated by duplicates.** `trade_features` has 3,111 rows,
  but only 1,871 distinct signals (pair, tf, signal bar, direction). The 35
  annotated candidates often take the same trade. On the raw rows,
  vol_of_vol has AUC 0.598. Counting each signal once, it is **0.576**. The
  0.611 in V2_PROMPT was measured on fewer rows. Either way it is below the
  0.60 gate, so no `feature_evals` row was stored and vol_of_vol is not a
  candidate filter.
- **No other feature clears the gate.** The strongest OHLCV features are
  vol_of_vol 0.576, rv7_ann_pct 0.425 and bb_bw_pctile 0.570, all on about
  1,700–1,900 trades. The context features show larger AUCs (iv_rv_spread
  1.000, btc_dominance 0.285, fear_greed 0.288), but on only 11–26 trades,
  because the context collector starts 2026-09-01.
- **The P3.1 plumbing was exercised anyway.** `filters.py --candidate 2716
  --filter "vol_of_vol>=12"`, registered on scratch only, blocked 61 of 99
  IS trades and 30 of 40 OOS trades. The blocked trades were net
  **profitable** in both windows (+414 IS, +289 OOS). The child keeps 11 OOS
  trades, so A1 would reject it. That is consistent with the gate: an AUC of
  0.58 is not enough separation to pay for losing two-thirds of the trades.
- **Holdout trades arrive slowly.** `--annotate-new` extended the 35
  candidates to the newest candle and added 95 trades, but only 6 distinct
  signals came after the current sample's last signal (2026-10-15). At that
  rate, the 50 holdout trades a decision needs will take roughly three
  months of collector time.

---

## F4. A4 and A7 tightened: the soft attacks now discriminate

*2026-10-26. Commit "adversary: tighten A4/A7". Re-run on a scratch copy of
forge.db (reports #24 and #25 there).*

**What changed.**

- **A4 plateau.** Each numeric parameter is now nudged by ±10% **and** ±25%,
  giving 48 OOS neighbours instead of 24. A nudge that lands on a value
  already tried is skipped. To pass, ≥ 70% of neighbours must be profitable
  (unchanged), **and** the worst neighbour's OOS PF must be ≥ 1.0 (new).
- **A7 transfer.** A pair counts as holding only with PF ≥ 1.1 on ≥ 15 OOS
  trades; before, net > 0 on ≥ 5 trades was enough. Each pair is now run at
  its own tick size from the new `main.TICK_SIZE` table, which was checked
  against Coinbase `GET /products/{pair}` `quote_increment` on 2026-10-26:
  BTC/ETH/SOL 0.01, XRP 0.0001. Pairs not in the table are excluded and
  listed in the report. Before this, every transfer ran at the tuned pair's
  0.01 tick: the F1 XRP artifact.

**What changed in the verdicts.** Both candidates are still REJECTED on A2.
Only the soft attacks moved.

| | #2716 BTC before | #2716 after | #3214 ETH before | #3214 after |
|---|---|---|---|---|
| A4 | PASS, 100% of 24, worst PF 1.09 | **fail**, 94% of 48, worst PF **0.81** | PASS, 100% of 24, worst 1.29 | PASS, 100% of 48, worst 1.19 |
| A7 ETH / BTC | ETH 1.09/32t → held (net > 0) | ETH 1.09/32t → **does not hold** | BTC 0.97/42t | BTC 0.97/42t |
| A7 SOL | 0.42/41t | 0.42/41t | 0.70/59t | 0.70/59t |
| A7 XRP | 0.04/29t (tick 0.01) | **0.88/17t** (tick 0.0001) | 0.03/59t (tick 0.01) | **1.06/29t** (tick 0.0001) |
| A7 | PASS | **fail** | fail | fail |
| soft fails | none | **A4, A7** | A7, A8 | A7, A8 |
| verdict without A2 | SURVIVED | **FRAGILE** | FRAGILE | FRAGILE |

**What this shows.**

- **A4 now separates the two candidates.** #2716's worst neighbours are all
  at ±25%: `adx_threshold` 26.6 → 33.25 gives PF 0.81 on 24 trades,
  `rsi_buy` +25% gives 0.98, and `stop_atr` −25% gives 0.99. At ±10% it
  looked like a plateau; one step further it is an edge. #3214 holds PF ≥ 1.19
  on all 48 neighbours. That is the first A4 result in the project that is
  not 100%/PASS, and the first candidate to clear the stricter rule.
- **#2716's A7 pass hung on one marginal pair.** It passed only
  through ETH at PF 1.09. Under PF ≥ 1.1 it fails. Neither candidate
  transfers anywhere at a PF that would pay for an extra trial.
- **The XRP transfer numbers were a cost artifact, as F1 said.** At the real
  tick, XRP goes from PF 0.03–0.04 to 0.88–1.06: break-even, not collapse.
  XRP is now usable evidence in A7. It is still not evidence *for* either
  candidate.
- **Neither check should get looser.** If A2 were ignored, both candidates
  would be FRAGILE, not SURVIVED.
- **Not done.** The optimizer still writes `tick_size: 0.01` into every new
  XRP candidate's cfg, so XRP's own optimizer results remain mis-costed until
  `optimizer.sample_cfg` takes the tick from `main.TICK_SIZE`. That is one
  line, left for when XRP is re-run, because it changes stored results.

---

## F3. Effective number of trials: under N_eff, no verdict changes

*2026-10-26. `neff.py` + `validation.effective_trials`, run against a scratch
copy of forge.db. Information only: A2 still decides on N.*

**Method.**

- **Source.** This is from López de Prado, *Machine Learning for Asset
  Managers* (2020), ch. 8, and López de Prado & Lewis (2019). The request
  cited *Advances in Financial ML* ch. 8, but that chapter is about feature
  importance. The effective-trials clustering is in MLAM.
- **Common window.** Every trial of a pair/tf was re-run on one reference
  window: the longest pinned IS window, which is 2021-05 → 2025-03 for
  BTC/ETH/SOL. Correlations need a shared calendar, and the 600 older trials
  were pinned to a different, shorter window.
- **Series.** Each trial's trade returns became a daily series, with each
  trade spread across the days it was open.
- **Clustering.** Trials were clustered on the correlation distance
  √((1−ρ)/2). The book uses repeated k-means, which is too slow in stdlib
  Python. I used average-linkage hierarchical clustering instead. The number
  of clusters is chosen by the same ONC criterion: the t-stat of the
  silhouette scores.
- **Output.** N_eff is the number of clusters. A2 now reports it, with
  E[max SR] and DSR at N_eff, plus a **break-even N**: the largest number
  of independent trials at which the candidate would still pass.

**Result: N_eff = 2 on every 1h pair.** Daily and weekly buckets give the
same answer.

| pair 1h | N | N_eff | cluster sizes | mean \|ρ\| | participation ratio | clusters at ρ≥0.5 / 0.7 / 0.9 |
|---|---|---|---|---|---|---|
| BTC | 901 | 2 | 899 + 2 | 0.29 | 9 | 81 / 418 / 883 |
| ETH | 901 | 2 | 899 + 2 (weekly 896 + 5) | 0.29 | 9 | 86 / 482 / 893 |
| SOL | 900 | 2 | 478 + 422 | 0.25 | 12 | 99 / 500 / 890 |
| XRP | 300 | 2 | 283 + 17 | 0.49 | 4 | 9 / 31 / 159 |

At 4h, N_eff is 3 on BTC, ETH and SOL (300 trials each).

**Verdicts under N_eff.**

| # | SR/trade | trades | PSR vs 0 | DSR at N | DSR at N_eff = 2 | E[max SR] at N → N_eff | break-even N | verdict at N_eff |
|---|---|---|---|---|---|---|---|---|
| 3047 ETH | 0.080 | 252 | 0.904 | 0.000 | 0.067 | 1.07 → 0.17 | 0 | REJECTED |
| 3533 SOL | 0.085 | 231 | 0.911 | 0.000 | 0.070 | 1.11 → 0.18 | 0 | REJECTED |
| 3214 ETH | 0.113 | 162 | 0.934 | 0.000 | 0.216 | 1.07 → 0.17 | 0 | REJECTED |
| 2716 BTC | 0.141 | 139 | 0.957 | 0.000 | 0.337 | 1.09 → 0.18 | 1 | REJECTED |
| 2764 BTC | 0.188 | 74 | 0.953 | 0.000 | 0.541 | 1.09 → 0.18 | 1 | REJECTED (A1 too) |
| 3901 (2716 pruned) | 0.137 | 150 | 0.958 | 0.000 | 0.313 | 1.09 → 0.18 | 1 | REJECTED |

**None of the four passes under N_eff, and neither does any other
candidate attacked.** The break-even column is the clearest number.
#3047, #3533 and #3214 would fail **even if they were the only trial ever
run**: PSR against zero is below 0.95. #2716, #2764 and #3901 pass only at
N = 1, which means no deflation at all.

**Why N_eff = 2 should be treated with suspicion even though it changes no
verdict:**

1. **The trials have no real cluster structure.**
   - The silhouette t-stat is highest at k=2 and then falls almost steadily
     (BTC: 3.34 at k=2, 1.81 at k=4, about 1.0 at k=13–370). The trials form
     a continuum.
   - The criterion finds the cleanest single cut. On BTC and ETH that cut
     isolates 2 outlier trials. On SOL it is a near-even split, matching the
     50/50 `use_shorts` coin flip.
   - The book's ONC recursion would not fix this. It re-clusters only when
     at least two clusters fall below the mean quality, and with k=2 that
     cannot happen.
2. **Other reasonable estimators disagree by two orders of magnitude.**
   - The participation ratio of the correlation matrix gives 9–12.
   - Cutting the same dendrogram where clusters average ρ ≥ 0.5 gives 81–99.
   - At ρ ≥ 0.9, near-duplicates only, it gives 883–893, which is close to N.
   - Mean |ρ| is only 0.25–0.29. Most pairs of trials are *not* the same bet.
   - An estimate this sensitive to the method is a modelling choice, not a
     measurement.
3. **A small N_eff lowers the bar after the search has already looked.**
   - The 900 trials were each a chance to find a lucky parameter set,
     whether or not their return series correlate. Correlated trials still
     search different corners of the parameter space.
   - Selecting the best OOS PF out of 900 is still selection, and N_eff does
     not see that.
4. **The variance was kept as is.**
   - The book also replaces the across-trial SR variance with the variance
     of the cluster-level SRs. That has not been done here.
   - With two clusters, that variance would rest on two numbers, so it
     means nothing.

Even in the most favourable case, N_eff = 2 and E[max SR] ≈ 0.18, the best
per-trade Sharpe in the family (0.14 on 139 trades) is still below the
noise ceiling. The F1 conclusion does not depend on how N is counted.

**What would make N_eff useful.** It would help on a search whose trials
really do fall into distinct families, such as several strategy families
or a hypothesis-driven grid. Before it decides anything, require
agreement across estimators, for example ONC within 2× of the ρ ≥ 0.5 cut.

---

## F2. Ablation of #2716 and #3214: what earns its place

*2026-10-26. `ablation.py` (P2.5), run against a scratch copy of forge.db.*

For each candidate, ablation tried 14 single changes on its pinned IS and OOS
windows: 8 toggles flipped and 6 trap thresholds removed. A feature
**earns** its place if the strategy is worse without it on *both* windows,
with a full-window PF gap of at least 0.05. It **hurts** if the strategy is
better without it on both. **Decoration** means it changes which trades are
taken, but not in one direction. **Inactive** means it changes no trade at all.

| feature | #2716 BTC (longs only) | #3214 ETH (long+short) |
|---|---|---|
| use_shorts | off; adding it **hurts** (OOS PF 1.45 → 1.03) | **earns** (without it: OOS PF 1.62 → 0.94) |
| use_htf | **earns** (OOS −0.06) | inactive |
| use_vwap | decoration | decoration |
| use_volume / min_rel_vol | **earns** (OOS −0.26) | **earns** (OOS −0.43) |
| avoid_chop / max_compression | inactive | inactive |
| avoid_late via max_dist_ema | **earns** (OOS −0.13 / −0.08) | **earns** (OOS −0.15 / −0.20) |
| max_big_bars (late trap) | decoration | decoration |
| avoid_fake | **earns** (OOS −0.11) | off; adding it **hurts** (IS −0.15) |
| use_trailing | off; adding it **hurts** (PF 0.23) | off; adding it **hurts** (PF 0.32) |
| min_ema_sep | inactive | **earns** (OOS −0.45) |
| adx_threshold | decoration (IS +0.01, OOS −0.11) | **earns** (OOS −0.18) |

**Findings that hold on both candidates:**

- **The volume trap and the distance arm of the late trap are the only
  filters that earn their place on both.** Removing either costs
  0.08–0.43 of OOS PF.
- **`use_vwap` and the big-bar arm of the late trap are decoration on both.**
- **`avoid_chop` is inactive on both, and it is redundant by
  construction.** Its ADX arm (`adx <= adx_threshold`) is already excluded
  by `strong_long`/`strong_short`. Its compression arm
  (`sep < max_compression`) is already excluded by the hardcoded `sep > 1.0`
  in `trending` and by `strong_sep`, whenever
  `max_compression <= max(1.0, min_ema_sep)`. That holds for **1,235 of the
  2,124** 1h trials that had `avoid_chop` on. So the random search spends
  part of its trial budget, and raises the DSR bar, on a toggle that does
  nothing.
- **Trailing exits are disastrous on both** (PF 0.2–0.3). This fits
  `use_trailing` having died out among survivors.

**Pruned variants.** For each parent, every active feature that did not
earn its place was switched off, the result was registered in the scratch
DB, and the adversary attacked it:

| | toggles on | full trades / pf | OOS trades / pf | SR | adversary |
|---|---|---|---|---|---|
| #2716 parent | 6 | 139 / 1.34 | 40 / 1.45 | 0.141 | REJECTED (A2) |
| #3901 = #2716 pruned (−vwap, −chop, −big_bars, −min_ema_sep, −adx_threshold) | 4 | 150 / 1.33 | 42 / 1.34 | 0.137 | REJECTED (A2); A4 96% |
| #3214 parent | 5 | 162 / 1.31 | 50 / 1.62 | 0.113 | REJECTED (A2; soft A7 A8) |
| #3902 = #3214 pruned (−htf, −vwap, −chop, −big_bars) | 2 | 165 / 1.31 | 50 / 1.62 | 0.114 | REJECTED (A2; soft A7 A8) |

- **#3902 is #3214 with three fewer toggles and the same OOS trades.** By
  the simplicity rule it replaces #3214. Neither one survives.
- **#2716 lost 0.11 of OOS PF when pruned.** Almost all of that comes from
  removing `adx_threshold`, which the rule calls decoration because IS moved
  the other way (+0.01). Removing several decoration features at once is not
  free.
- **#3901 scored 96% on A4.** That is the first A4 result below 100% in any
  report (see F1).

**What this does not show.** These are PF differences on 40–50 OOS trades.
None of them is individually significant, and the IS half of each
comparison was selected on. This is evidence about which *parts* of the
family carry the result, to guide the next hypothesis, such as a
volume-plus-late-entry core. It is not evidence that the result is real.
Pruning cannot fix A2: it changes SR by less than 0.01, and the benchmark
is about 1.08.

---

## F1. V4.1 family, 1h, 2021-2026, 4 pairs: no validatable edge under random search

*2026-10-26. Phase 2 random search after P2.1–P2.4.2 (pinned windows, per-pair
seeds, per-trial Sharpe, history backfilled to 2021-05, XRP-USD added).*

### What was run

`optimizer.py --tf 1h --trials 300 --seed 2026`: 300 parameter sets per pair, a
different stream per pair (seeds 2026000–2026003), 1,200 trials, all new DNA.

| pair | IS window | OOS window | trials | passed OOS gate | mean IS trades |
|---|---|---|---|---|---|
| BTC-USD | 2021-05-17 → 2025-03-05 | → 2026-10-26 | 300 | 14 | 184 |
| ETH-USD | 2021-05-17 → 2025-03-05 | → 2026-10-26 | 300 | 13 | 195 |
| SOL-USD | 2021-06-30 → 2025-03-18 | → 2026-10-26 | 300 | 3 | 188 |
| XRP-USD | 2023-07-26 → 2025-10-30 | → 2026-10-26 | 300 | 0 | 188 |

The longer history did what P2.4 predicted for sample size: mean IS trades per
trial went from 55–74 (the 2024-09 → 2026-09 runs) to 184–195. On BTC, ETH and
SOL, A1 (sample size) now passes for every candidate except #2764. **The
binding constraint has moved from A1 to A2.**

### Leaderboard (OOS profit factor, `base_seed=2026`, passed=1)

| # | pair | IS pf / trades | OOS pf / trades | OOS net | IS SR | OOS SR |
|---|---|---|---|---|---|---|
| 2764 | BTC | 1.40 / 64 | 2.26 / 10 | +717 | 0.155 | 0.377 |
| 2804 | BTC | 1.13 / 88 | 2.06 / 17 | +1,233 | 0.059 | 0.318 |
| 2825 | BTC | 1.27 / 75 | 1.94 / 16 | +859 | 0.113 | 0.316 |
| 3214 | ETH | 1.15 / 112 | 1.62 / 50 | +2,308 | 0.065 | 0.213 |
| 2902 | BTC | 1.10 / 47 | 1.60 / 14 | +570 | 0.049 | 0.202 |
| 2710 | BTC | 1.13 / 86 | 1.58 / 20 | +822 | 0.063 | 0.201 |
| 2795 | BTC | 1.26 / 89 | 1.56 / 20 | +866 | 0.104 | 0.202 |
| 3533 | SOL | 1.11 / 164 | 1.50 / 67 | +2,394 | 0.047 | 0.174 |
| 3047 | ETH | 1.06 / 180 | 1.50 / 72 | +2,505 | 0.033 | 0.192 |
| 2716 | BTC | 1.29 / 99 | 1.45 / 40 | +1,266 | 0.123 | 0.183 |

Nearly every row has OOS > IS. That is what you would expect if you pick
the best OOS draw out of 300. It does not mean the edge strengthens over time.

### Adversary verdicts

| # | pair | full trades / pf | OOS trades / pf | SR/trade | DSR | E[max SR] | hard | soft | verdict |
|---|---|---|---|---|---|---|---|---|---|
| 3047 | ETH | 252 / 1.18 | 72 / 1.50 | 0.080 | 0.000 | 1.07 | A2 | A8 | REJECTED |
| 3533 | SOL | 231 / 1.23 | 67 / 1.50 | 0.085 | 0.000 | 1.11 | A2 | A8 | REJECTED |
| 3214 | ETH | 162 / 1.31 | 50 / 1.62 | 0.113 | 0.000 | 1.07 | A2 | A7 A8 | REJECTED |
| 2716 | BTC | 139 / 1.34 | 40 / 1.45 | 0.141 | 0.000 | 1.09 | A2 | — | REJECTED |
| 2764 | BTC | 74 / 1.51 | 10 / 2.26 | 0.188 | 0.000 | 1.09 | A1 A2 | — | REJECTED |

E[max SR] is computed over the 900 1h trials of that pair, with SR variance
0.110–0.119 from the ~890 trials that have ≥ 10 IS trades. Other attack
evidence:

- **A3 walk-forward:**
  - #2716: 5/5 folds profitable.
  - #2764: 5/5.
  - #3214: 4/5.
  - #3047 and #3533: 3/5.
- **A5 cost stress:**
  - At 2× costs every candidate stays above 1.10 OOS PF: #3214 is 1.45, #3047 is 1.37, #2716 is 1.22, #3533 is 1.22.
  - #2716 falls to 1.03 at 3× costs.
- **A8 drawdown:**
  - #3047, #3533 and #3214 have Monte-Carlo p95 drawdowns of 32%, 30% and 27% of capital, above the 25% budget.
  - #2716 has 22%.
- **A6 delayed fill:**
  - **#3047 improves when every fill is delayed one bar**, from +3,470 to +3,630 (+4.6%, 252 → 244 trades).
  - That is under the 10% margin, so A6 passes. But it is the same signature as #590 in §1 of V2_PROMPT.
  - The other four decay as they should: #2716 falls from +3,610 to +989, #3214 from +3,882 to +1,749.

**Read.** The best candidates in the family have a per-trade Sharpe of
0.08–0.19. The best of 900 pure-noise draws is expected to show about 1.08. The
gap is a factor of 6–13, so DSR rounds to 0.000. It is not borderline. More
trades won't fix that alone: DSR depends on
`(SR − E[max SR])·√(n−1)`, and SR is far below the benchmark. #2716 is
the most structurally clean candidate: it passes A1, A3 5/5, A4, A5, A6, A7
and A8, and fails only A2. It is also the one with the highest SR and the
fewest trades, which is what fitting noise looks like.

### XRP-USD transfer PFs 0.02–0.07 are a cost artifact, not evidence

In A7 every candidate collapses on XRP:

| # | A7 on XRP (as reported) | rerun with `tick_size=0.0001` |
|---|---|---|
| 3047 | pf 0.073 / 119 trades, −9,401 | pf 1.07 / 40 trades, +195 |
| 3533 | pf 0.023 / 78 trades, −8,878 | pf 0.87 / 37 trades, −389 |
| 3214 | pf 0.028 / 59 trades, −8,455 | pf 1.06 / 29 trades, +144 |
| 2716 | pf 0.038 / 29 trades, −5,561 | pf 0.88 / 17 trades, −165 |
| 2764 | pf 0.031 / 52 trades, −6,929 | pf 1.01 / 23 trades, +23 |

`engine.default_cfg()` fixes `tick_size=0.01` and `slippage_ticks=5` for
every pair. That is $0.05 of slippage per side. On BTC/ETH/SOL it is
negligible. On XRP (about $1–3.70 in the OOS window) it is 1.5–5% per side.
That is often more than the ATR stop distance, so a trade can be stopped
out on the bar it opens. The inflated trade counts in the reported column
come from this.

**Consequences:**

1. The XRP column of A7 is meaningless as it stands.
2. **XRP's 300 optimizer trials ran under the same costs, so "0 of 300 passed" on XRP says nothing about the strategy.** They also count toward `n_trials_all`.
3. With realistic costs, XRP transfer is roughly break-even (PF 0.87–1.07). That is consistent with no edge, but it is not a collapse.

**Fix (not made here):** make tick size per pair, from Coinbase
`quote_increment`, either in `main.PAIRS` metadata or on the candidate row.
Then re-run XRP before counting it as a fourth pair of evidence. Until
then, read this finding as **3 pairs of evidence plus one unusable run**.

### A4 (plateau) does not discriminate

Every adversarial report ever written, 20 reports on 13 candidates, scores 100%
on A4. Its worst neighbours are all still at PF ≥ 1.06. A test that every
candidate passes adds no information. It is too weak for three reasons:

1. **It runs on the OOS window, which is the window the candidates were
   selected on.** Neighbours ±10% away share most of the same trades, so
   they share the same OOS luck.
2. **±10% is small.** For integer EMAs it is often a single step, and many
   trap thresholds sit on coarse rules where a 10% nudge changes no trade at
   all.
3. **The bar is "net > 0".** A neighbour at PF 1.01 counts the same as one
   at the base PF.

**Proposed A4 v2 (not implemented; it would change verdicts):**

- Evaluate on the **IS window**, or the full window, not OOS.
- Nudge by **±25%**, plus **50 random joint perturbations**. Each draws every numeric parameter uniformly within ±25%, with a fixed seed. A joint draw is what catches a spike in several dimensions at once.
- Also **flip each toggle**, reusing `ablation.py`'s variants.
- Pass if the **median neighbour PF ≥ max(1.05, 0.75 × base PF)** and **≥ 70% of neighbours keep PF ≥ 1.0**.
- Report the lowest neighbour as well, so a cliff edge is visible.

Calibrate it before turning it on. Run it on 20 random *failed* trials. If
it does not reject most of them, it is still too weak.

### What this licenses

- Random search over V4.1 at 1h on BTC/ETH/SOL finds no parameter set
  whose Sharpe can be told apart from the best of the draws. This is the
  "written finding" branch of Phase 2's definition of done for **1h**. 4h
  has not been re-run on the long history.
- It does **not** show the family is useless. The ablation (P2.5) asks a
  narrower question with far fewer trials: which filters carry the result?
- More random trials would make this worse: E[max SR] grows with N.

### SR variance pools two different windows (caveat)

The 900 trials per pair behind E[max SR] mix 600 trials from the 2026-09
runs (IS 2024-09 → 2026-01, short windows) with 300 trials from this run
(IS 2021-05 → 2025-03). Per-trade SR does not depend on window length, but
its estimation noise does: short windows have fewer trades and noisier SR.
So the variance, about 0.11, is probably slightly too high and the benchmark
slightly too strict. It is not strict enough to matter here. Even halving the
variance cuts E[max SR] by only √2, to about 0.76, which is still 4–9× the
candidates' SR.
