# Confidence score — exact rules

This is the only scoring definition. Any agent using the strategy-lab skill must produce the same numbers from the same files. `score.py` implements this file. If they disagree, the file wins.

The score is a **map**, not a verdict. A low number means "work needed here", not "throw it away".

## What is scored

Seven buckets add up to 100 points. Each bucket is 0–100, then multiplied by its weight.

| Bucket | Weight | Main question | Measured from |
|---|---:|---|---|
| edge | 25% | Does the idea make money after fees? | backtest |
| safety | 20% | How bad is the worst ride? | backtest |
| stability | 20% | Does it work across time, coins and small changes? | `stability.json` / tree |
| proof | 10% | Do we have enough trades and evidence? | backtest |
| real_life | 10% | Does the paper trade match the backtest? | dry-run summary |
| health | 10% | Is the bot running cleanly? | dry-run summary |
| discipline | 5% | Did we follow the process? | `discipline.json` |

A bucket with no input file is **not measured**, not bad. `score.py` reports a `measured` map and a separate `potential_score`.

## Bucket details

### edge (25 points)
- profit factor: >=2.0 → 12, >=1.5 → 9, >=1.3 → 6, >=1.1 → 3, else 0
- expectancy ratio: >=0.30 → 8, >=0.10 → 6, >0 → 3, else 0
- total return: >=15% → 5, >=5% → 4, >0 → 2, else 0

Small-sample guard: with fewer than 20 trades, profit-factor points cap at 6 and expectancy points cap at 3. With fewer than 10 trades, both cap at 3 and 1.

Profit factor = total winning money / total losing money. Expectancy ratio = average profit per trade compared with its typical size.

### safety (20 points)
- max drawdown: <=5% → 10, <=10% → 8, <=15% → 5, <=20% → 2, >20% → 0
- Calmar (or return / max drawdown if Calmar is missing): >=2 → 10, >=1 → 7, >=0.5 → 4, >0 → 2, else 0

Max drawdown = the biggest fall from a high point in the simulated account.

### stability (20 points)
Read `stability.json`. Missing items score 0 and are also reported as unmeasured.
- walkforward_positive_pct: >=70 → 5, >=50 → 4, >=30 → 2, else 0
- pairs_positive_pct: >=70 → 5, >=50 → 4, >=30 → 2, else 0
- plateau_ok: true → 5, false → 0. With `--tree`, set true when at least 30% of nodes are within 5 points of the best node.
- fee_double_ok: true → 5, false → 0

### proof (10 points)
- trade count: >=200 → 5, >=100 → 4, >=50 → 2, else 0
- p-value: <0.01 → 5, <0.05 → 3, <0.10 → 1, else 0 — **only when expectancy ratio > 0 and profit factor > 1**. Otherwise 0. With fewer than 20 trades, p-value points cap at 2. If missing, estimate from trade profits with a normal approximation.

p-value is a rough check that the result is not just luck. Lower is better, but only for a positive edge.

### real_life (10 points)
Read the dry-run summary JSON. Missing items score 0.
- fill rate >=90% → 2.5, >=75% → 2, >=60% → 1, else 0
- slippage <=0.1% → 2.5, <=0.3% → 2, <=0.5% → 1, else 0
- timeout rate <=2% → 2.5, <=5% → 2, <=10% → 1, else 0
- profit match (paper profit / backtest profit): 0.8–1.2 → 2.5, 0.6–1.4 → 2, 0.4–1.6 → 1, else 0

### health (10 points)
Read the dry-run summary JSON. Missing items score 0.
- uptime >=99% → 2.5, >=95% → 2, >=90% → 1, else 0
- bot errors: 0 → 2.5, 1–2 → 2, 3–5 → 1, else 0
- loop lag acceptable (true) → 2.5, false → 0
- data gaps (false = none) → 2.5, true → 0

### discipline (5 points)
Read `discipline.json`. Each item is worth 1.25.
- `lookahead_check`: true
- `recursive_check`: true
- `holdout_locked`: true
- `one_change_per_run`: true

## Absolute stops

Only two conditions make a run invalid, regardless of score. `score.py` reports `absolute_stops` and sets the score to 0.

| Condition | Meaning |
|---|---|
| `lookahead_check` false / `lookahead_fail` true | The strategy saw future data. Fix the code. |
| `holdout_locked` false / `holdout_peeked` true | The locked newest data was used too early. The result cannot be trusted. |

A failed `recursive-analysis` is **not** absolute. Raise `startup_candle_count` and re-run.

## Risk flags (not kills)

Every other problem lowers its bucket and opens recovery branches. `score.py` lists each flag with a `recoverable` state and suggested fixes.

| Flag | Trigger | Recovery branches |
|---|---|---|
| `high_drawdown` | drawdown >25% | lower leverage, wider ATR stop, regime filter, smaller stake, drop bad pairs |
| `weak_edge` | profit factor <1.1 with >=20 trades | change entry logic, change exit logic, check fees |
| `test_failed` | expectancy <=0 on locked newest data | **not recoverable on this window** — shelve and collect a new untouched window |
| `execution_drag` | paper timeout rate >15% | order type, entry/exit pricing, `unfilledtimeout` |
| `stability_unmeasured` | no `stability.json` | walk-forward, pair consistency, doubled fee, plateau check |
| `paper_unmeasured` | no dry-run summary | run a dry run |
| `discipline_unmeasured` | no `discipline.json` | record the four checks |

## Potential score

`potential_score = measured_score + points from unmeasured items + 5 points per recoverable risk flag`, capped at 100.

Unmeasured items: half of an entirely unmeasured bucket, or the item's own value when only part of a bucket is missing. The "unmeasured" flags themselves do not add 5 points — that would count the same gap twice.

It is a direction, not an achievement. Always show both numbers.

## Pattern analysis

With `--tree <folder>`, `score.py` reads the node files and reports:
- `nodes`: how many branches were tried
- `best_score`
- `plateau_width`: share of nodes within 5 points of the best
- `trend`: improving / flat / declining
- `score_spread`

Use these with the score to decide grow / prune / stop. See `tree-search.md`.

## Decision bands (guidance only)

| Score | Meaning | Likely action |
|---:|---|---|
| 0–39 | weak or unmeasured | grow a recovery branch or change the thesis |
| 40–59 | needs work | change one thing in the tree |
| 60–74 | promising | confirm on validation, keep growing the plateau |
| 75–84 | paper trade | dry run and review |
| 85–92 | strong | ask user before tiny live test |
| 93–100 | very strong | scale slowly, keep monitoring |

Bands do not override flags, pattern, or the user's decision. A high score with an open flag is not ready.

## Locked data rule

The newest data is used once. If `test_failed` fires, the strategy is shelved for this window. Do not tune against that same data again.

## Reporting rules

Always report: measured score, potential score, band, bucket scores, `measured` map, flags, absolute stops, pattern (if tree), files used, and one next step. Say which buckets are unmeasured. Never call a strategy "profitable" because of a backtest alone.
