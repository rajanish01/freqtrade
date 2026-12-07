# Confidence score — exact rules

This is the only scoring definition. Any agent using the strategy-lab skill must produce the same number from the same files. `score.py` implements this file. If they disagree, the file wins.

## What is scored

Seven buckets add up to 100 points. Each bucket is 0–100, then multiplied by its weight.

| Bucket | Weight | Main question |
|---|---:|---|
| edge | 25% | Does the idea make money after fees? |
| safety | 20% | How bad is the worst ride? |
| stability | 20% | Does it work across time, coins and small changes? |
| proof | 10% | Do we have enough trades and evidence? |
| real_life | 10% | Does the paper trade match the backtest? |
| health | 10% | Is the bot running cleanly? |
| discipline | 5% | Did we follow the process? |

## Bucket details

### edge (25 points)
- profit factor: >=2.0 → 12, >=1.5 → 9, >=1.3 → 6, >=1.1 → 3, else 0
- expectancy ratio: >=0.30 → 8, >=0.10 → 6, >0 → 3, <=0 → 0
- total return: >=15% → 5, >=5% → 4, >0 → 2, else 0

Profit factor = total winning money / total losing money. Expectancy ratio = average profit per trade compared with the risk per trade.

### safety (20 points)
- max drawdown: <=5% → 10, <=10% → 8, <=15% → 5, <=20% → 2, >20% → 0
- Calmar (or return / max drawdown if Calmar is missing): >=2 → 10, >=1 → 7, >=0.5 → 4, >0 → 2, else 0

Max drawdown = the biggest fall from a high point in the simulated account.

### stability (20 points)
Read `stability.json` in the strategy folder. Each missing item scores 0 — that is deliberate.
- walkforward_positive_pct: >=70 → 5, >=50 → 4, >=30 → 2, else 0
- pairs_positive_pct: >=70 → 5, >=50 → 4, >=30 → 2, else 0
- plateau_ok (true when nearby parameter values also work): true → 5, false → 0
- fee_double_ok (true when doubling fees still leaves profit): true → 5, false → 0

### proof (10 points)
- trade count: >=200 → 5, >=100 → 4, >=50 → 2, else 0
- p-value: <0.01 → 5, <0.05 → 3, <0.10 → 1, else 0. If missing, estimate from the trade profits using a normal approximation.

p-value is a rough check that the result is not just luck. Lower is better.

### real_life (10 points)
Read the dry-run summary JSON. Each missing item scores 0.
- fill rate >=90% → 2.5, >=75% → 2, >=60% → 1, else 0
- slippage <=0.1% → 2.5, <=0.3% → 2, <=0.5% → 1, else 0
- timeout rate <=2% → 2.5, <=5% → 2, <=10% → 1, else 0
- profit match (paper profit / backtest profit): 0.8–1.2 → 2.5, 0.6–1.4 → 2, 0.4–1.6 → 1, else 0

### health (10 points)
Read the dry-run summary JSON. Each missing item scores 0.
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

## Hard caps (vetoes)

These override the total score. Apply the lowest cap that matches.

| Condition | Cap |
|---|---:|
| lookahead check failed | 35 |
| expectancy <= 0 on locked newest data | 30 |
| max drawdown > 25% | 55 |
| holdout data was peeked at early | 60 |
| paper-trade unfilled order rate > 15% | 70 |

## Decision bands

| Score | Meaning | Action |
|---:|---|---|
| 0–39 | weak idea | drop it or change the thesis |
| 40–59 | needs work | change one rule, backtest again |
| 60–74 | promising | narrow hyperopt, then re-score |
| 75–84 | paper trade | dry run; review daily when asked |
| 85–92 | strong | ask user before tiny live test |
| 93–100 | very strong | scale slowly, keep monitoring |

## Reporting rules

Always report: total score, band, bucket scores, which caps fired, the files used, and one next step. Say which buckets are zero only because they have not been measured yet. Never call a strategy "profitable" because of a backtest alone.
