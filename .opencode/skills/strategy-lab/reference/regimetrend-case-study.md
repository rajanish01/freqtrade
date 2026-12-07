# Case study — RegimeTrend (first strategy-lab run)

**Status:** killed. Do not reopen under the same thesis ID.
**Thesis ID:** `thesis-20261208-trend-adx`
**Date:** 2026-12-08
**Skill version at run:** 1.x (before the verdict/gates update)
**Verdict:** kill
**Certainty:** failed_validation

This is the worked example for the skill. The full journal and 34 node files remain in `user_data/strategy_lab/regimetrend/` (hidden from git). This page is the committed summary.

## What was tested

- Idea: trade only when the market is trending (ADX), in the direction of an EMA trend, confirmed by OBV. Long and short on Binance USDT futures.
- Pairs: BTC, ETH, SOL, XRP, BNB. Timeframe: 1h. Leverage: 1x. Max 3 open trades.
- Research: 2021-01-01 → 2024-06-30.
- Validation: 2024-07-01 → 2025-12-31.
- Locked: 2026-01-01 → 2026-12-01 (never opened).

## What the tree found

- 35 recorded runs: the root baseline plus 34 tree nodes. Each node changed one thing: OBV on/off, ADX threshold, stop width, ROI multiplier, exit signals, shorting, EMA periods, stake sizing, max open trades, pair set, entry trigger, trailing stop, timeframe, higher-timeframe filter, stop floor.
- Best research node: **n018** (drop BTC).
  - +15.9% total return, 887 trades, 17.25% max drawdown.
  - Per pair: ETH +18.0%, BNB +3.0%, XRP -1.8%, SOL -3.4%. Only 2 of 4 pairs positive.
  - Profit factor 1.048, p-value 0.577.
- The tree did not have a robust plateau. Several branches lost 20–80%.

## What validation did

- n018, unchanged, on 2024-07-01 → 2025-12-31: **-21.62%**, 26.86% drawdown, 367 trades, win rate 33.2%.
- Score 1.8/100. Flags: high drawdown, weak edge.
- The research edge did not survive a different market window.
- The validation window was then closed. No tuning on it.

## The numbers that should have stopped it earlier

| Check | Result |
|---|---|
| Deflated Sharpe (v2 scorer, 35 recorded runs) | **0.0075** — fail |
| Deflated Sharpe at N=1 (for scale) | 0.73 |
| Annualised daily Sharpe | 0.33 |
| BTC buy-and-hold, research window | **+116.9%** |
| Equal-weight buy-and-hold (rough) | +2312.7% |
| Strategy, research window | +15.9% |
| Funding fees | **-79.14 USDT** |
| Net profit | +158.97 USDT |
| Funding drag | **~50% of net profit** |
| Detail timeframe used | none (`timeframe_detail: null`) |
| 1m data available | BTC only |

The strategy did not beat holding BTC, and half of its thin profit went to funding. It should never have reached validation.

## Process failures found

1. **No multiple-testing correction.** 34 variants, no trial count in the old score. The best result was a selection artifact.
2. **No benchmark.** A +15.9% result looked positive in isolation and terrible against BTC.
3. **No funding line.** Funding was invisible in the scorecard.
4. **Stability was never measured.** All 35 runs had `stability_unmeasured`.
5. **Detail timeframe was silently absent.** The command claimed detailed candles; the meta says `timeframe_detail: null`.
6. **Pair order was a hidden variable.** n025 changed pair order accidentally; n028 reproduced n018 exactly after restoring the order. The result was attributed to trailing stop until the re-run.
7. **Grow rule was too loose.** "Within 5 points of the best" qualified almost every node when the best was 5.5.
8. **Potential score was misleading.** n018 measured 5.5 but potential 35.5, which reads as progress when it is not.

## What the skill changed because of this run

- Deflated Sharpe and trial ledger (`trials.json`).
- BTC benchmark gate.
- Funding drag gate.
- Pair concentration and correlation checks.
- Detail-timeframe execution gate.
- Pair-order rule and config diffing.
- Relative grow rule.
- Research score (measured coverage) alongside potential score.
- Final verdict, kill protocol, thesis IDs, decisions ledger.
- Hyperopt/FreqAI trial accounting and feature map.

## How to use this case study

- Read `lessons.md` before intake.
- If a new idea resembles this thesis (ADX/EMA trend following on majors), it is a **new thesis ID** only if it differs materially: different market, different signal family, different timeframe logic, or different execution. A parameter tweak is not new.
- Do not reuse the validation window 2024-07-01 → 2025-12-31 for this thesis. It has been used.
- The 2026 locked window is still untouched for a genuinely new thesis.

## Where the evidence lives

```
user_data/strategy_lab/regimetrend/
  journal.md
  tree/nodes/n001.json ... n034.json
  backtests/backtest-result-*.json
  scorecards/root.json, validation-n018.json
  discipline.json
```

These are local, not committed. The committed knowledge is this case study, `lessons.md`, and the skill rules.
