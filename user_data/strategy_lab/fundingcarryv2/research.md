# Research — FundingCarryV2 (thesis-20261212-funding-carry-v2)

Phase 0.5 record. Written before any backtest. Sources gathered 2026-12-12.

## Pattern under test

Cross-sectional funding carry on Binance USD-M perpetuals: rank pairs by trailing
funding, hold the lowest-funding pairs long and the highest-funding pairs short,
dollar-neutral, rebalanced weekly, 1x per leg. Collect the funding-rate dispersion
(plus any crowded-long mean reversion) without betting on market direction.

## Sources (≥3 independent, ≥1 primary)

| # | Source | Type | Data / venue | Period | Key numbers |
|---|---|---|---|---|---|
| 1 | Ichikawa & Nakagawa (2026), "Funding Rate Carry Strategy for Crypto Perpetual Futures on the Hyperliquid Market", JSAI SIG-Two (jstage) | **Primary — peer-reviewed conference paper** | Hyperliquid hourly funding, 28-contract fixed panel | to 2024 | FR mean annualized 11.5% across 28 symbols; 20% of observations negative; interest component 0.00125%/h (0.01%/8h); hourly FR AR(1) median 0.883 (half-life ~6h); **30-day-average FR rank correlation 0.993 after 1 day, 0.922 after 7 days, 0.595 after 30 days**; cross-sectional std of 30d FR = 11.3% annualized; closed-form dollar-neutral solution removes the common FR component; **adverse relative price movement can dominate funding income; with taker execution the full-period net return is negative** |
| 2 | B. Vine, "Crypto Carry: The Funding-Rate Cross-Section", alpha-research paper 2 | Primary data analysis (independent, non-peer-reviewed) | 30 Binance USD-M perps, 112,853 funding observations, 6 bp/side cost | 2023–2026 (spans the 2024 carry boom) | Level carry Sharpe 8.5 is an artifact; honest net +5.6%/yr, decaying to negative by 2026. **Cross-sectional factor (long low-funding / short high-funding perps, dollar-neutral, weekly rebalance on trailing-7d funding, tercile selection): in-sample net Sharpe 0.71, purged walk-forward OOS Sharpe 0.39; positive in all 36 configurations (0.58–1.5); robust to dropping any single coin; deflated Sharpe 0.63. Caveats: PBO 0.81 (configurations statistically indistinguishable — expect ~0.4, not 1.5), −35% max drawdown, edge from relative-value dispersion and crowded-long mean reversion, not the funding level; survived the Oct-2025 cascade (+1.7%) because dollar-neutral** |
| 3 | JosephBerachah, `crypto-fundingrate-alpha` (GitHub, pre-registered, sealed holdout) | **Primary — pre-registered study with code** | Binance USDT-M perps, point-in-time universe incl. delisted pairs, costs from aggTrades | 2021-05 → 2024-12 | Market-neutral Sharpe +0.37 ann., α +0.000424/day with 95% CI spanning zero, DSR 0.762 (< 0.95 bar) → **hypothesis not supported on a DAILY-rebalanced decile long/short**: gross funding premium real (+0.001525/day) but turnover 1.85x/day and costs consumed ~74% of gross; breakeven at ~1.34x measured cost. "The strategy died on execution cost, not on a false premise." |
| 4 | Lau (2026), "The Funding Carry and a Cross-Venue Spread…", SSRN 6993978 | Primary — academic | Binance + Bybit + Hyperliquid funding, 3-year sample, HAC/bootstrap/5-fold walk-forward/DSR | to 2026 | Cross-venue carry significant and walk-forward consistent (~7%/yr, 4-5 of 5 folds); single-venue carry a time-varying risk premium (~2-3%/yr on Binance/Bybit). **All "smart" refinements — cost-recovery exits, cross-sectional allocation, ML return-tilts, tail-risk leverage, options hedging — failed to beat the naive baseline, several significantly** |
| 5 | Fluxy, "Perp Funding Rates 2020–2026: A Five-Year Data Study" | Descriptive measurement (secondary) | Binance settlement sums | 2020–2026-08 | BTC short-perp funding by year: 2021 +30.6%, 2022 +4.2%, 2023 +7.9%, 2024 +12.0%, 2025 +5.1%, 2026 YTD +1.7%; ~86% of settlements positive; worst single day 2020-03-13: a short **paid** 0.38% of notional in one day |
| 6 | Clement1nes, `funding-arb-2026` (GitHub) | Descriptive measurement (secondary) | 11 venues, Aug 2025 – Nov 2026 | 2025–2026 | Funding differentials: sign persistent (unchanged in 79% of cases after 1 week, 59% after 8 weeks) but level decays (>50% of value lost within 1 week); Binance BTC 3.4%/yr in 2026 vs 11.9% in 2024 |
| 7 | arXiv:2212.06888 "Fundamentals of Perpetual Futures" | Primary — academic | Binance vs Bybit | 2019–2023 | Binance/Bybit funding rates correlated 0.74 (cross-venue arbitrage compresses venue gaps); funding = premium + interest, clamped, exchanged while the perp is held |

## Mechanism, in plain words

A perpetual has no expiry, so it is pinned to spot by a periodic payment: when the
perp trades rich (crowded longs), longs pay shorts. The payment has two parts — an
interest component (near-constant, ~0.01%/8h) and a premium component that swings
with crowding. What this strategy harvests is not the *level* of funding (that has
decayed from ~30%/yr in 2021 to ~2-3%/yr in 2026 and no longer beats cash) but the
*cross-section*: at any time some pairs are crowded long (high positive funding)
and others are not, and the spread between them, collected on a dollar-neutral
book, is a relative-value payoff that is largely orthogonal to spot direction.

Two empirical facts make the construction workable:

1. **The signal is slow.** Funding ranks are extremely persistent: a 30-day-average
   funding rank survives a week (rank corr 0.922 at 7 days, source 1) and funding
   differential signs persist 79% after one week (source 6). A weekly rebalance
   matches the signal's half-life; a daily one does not.
2. **The costs are fast.** A daily-rebalanced version of exactly this idea burned
   ~74% of the gross premium in turnover and failed its registered significance
   bar (source 3). An active threshold rule on a related (cross-venue) spread
   earned the most gross income and finished at −9% to −15% annualized net
   (source: DavidAyusoPita `funding-carry-analysis`, 2024–2026, 4 venues — the
   rule that revisited only *which* leg on a 30-day clock made +2.7–5.4%/yr net
   with <2% max DD). Low turnover is the design, not an afterthought.

## Failure modes to respect (each becomes a gate or a kill criterion)

1. **Cost death.** Gross premium real, net zero (source 3). Mitigation: weekly
   cadence, 0.1%/side base fee + 0.05% slippage, falsification at 2x stress.
2. **Relative price movement swamps funding income.** Source 1 shows periods where
   the funding spread is fully offset by the price leg even though funding
   differentials persist. Mitigation: dollar-neutral (no directional bet), 1x,
   weekly rebalance, and the scorecard's funding-component reporting so we can see
   *where* the profit comes from.
3. **Regime death.** Funding level has decayed every year since 2021 (sources 5, 6);
   the cross-section may compress too. Mitigation: the validation and locked
   windows are 2026 — the current regime is what gets tested, not the 2021 boom.
4. **Concentration.** The edge may be one or two coins. Mitigation: 14-pair declared
   universe, per-pair positivity (≥60%) and pair-correlation (<0.80) gates.
5. **Selection overfitting.** In the closest independent study all 36
   configurations were statistically indistinguishable (PBO 0.81, source 2), and
   every "refinement" failed the naive baseline (source 4). Mitigation: treat the
   space average as the expectation, never the max; DSR gate; pre-registration of
   validation nodes before opening validation.
6. **Crowded-long crash tails.** When funding inverts, a short-perp book pays out
   (source 5: one day −0.38% of notional). Mitigation: 1x leverage, isolated
   margin, −15% tail-backstop stop, max DD kill criterion 25%.

## What we adapt and why (design ↔ evidence)

| Design choice | Evidence |
|---|---|
| Weekly Monday rebalance, not daily | rank corr 0.922 at 7d (1); sign persistence 79% at 1 week (6); daily turnover destroyed the same edge (3) |
| Trailing funding mean over 3/7/14 days (declared) | past-30d FR is the stable estimator (1); the closest study used trailing-7d (2) |
| Dollar-neutral, 1x per leg, shorting allowed | removes the common FR component (1); hedged the Oct-2025 cascade (2) |
| 0.1%/side base fee, 0.05% slippage, 2x stress | costs ate 74% of gross at 6bp/side on daily turnover (3); alpha note swept 0–15bp/side (2) |
| 14-pair declared universe | correlation blocker in the 5-pair ancestor (decisions.json entry 4); robustness to dropping any single coin (2) |
| Weights: equal vs inverse_vol (declared branch) | covariance-based construction helps (1) but "smart" refinements failed naive baselines (4) — this branch is pre-declared so it cannot be cherry-picked after the fact |
| market_neutral benchmark family | a dollar-neutral book cannot beat BTC absolute return in a bull year (2.4.0 scoring change) |

## Decision: BUILD

The cross-sectional construction is the one funding-harvest variant that survived
out-of-sample net of costs in an independent study on the **same venue and the same
weekly cadence** (source 2), and its direct ancestor on Binance passed falsification
at 2.5% stress and validation (+17.94%, funding rebate +15.74, decisions.json entry
4). What is materially new and untested here: a wider 14-pair universe (correlation
blocker), the weighting branch, and the 2026 regime windows.

## First falsifiable prediction (pre-registered; checked at falsification and validation)

**On the research window 2021-01-01..2025-12-31 at base fee (0.1%/side):** at least
4 of the 12 declared combinations finish with net return ≥ +2%/yr, ≥50 trades, max
DD ≤ 25%, and a **positive funding component**; the expected magnitude is the
*average* of the space (~+2–8%/yr, Sharpe ~0.4 net), not the max.

**On the validation window 2026-H1 at 2x stress costs:** the pre-registered top
nodes stay net-positive with the funding component positive.

**Dead if:** 0/12 survive the research window at base fee; or survivors' profit
comes from directional price beta (funding component ≤ 0) rather than carry; or the
2026 windows are negative for all survivors after stress. PBO/DSR discipline: with
12 combinations, expect near-indistinguishable scores (source 2) — the thesis will
be judged on whether a *broad* set of the space survives, not on one winner.