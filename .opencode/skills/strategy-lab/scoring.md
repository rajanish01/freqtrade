# Score and decision — exact rules

This is the only scoring definition. `score.py` implements this file. If they disagree, the file wins. The scorecard is a generated decision record, not a suggestion.

The score is a **map**, not a verdict. The **gates** are the verdict.

## Decision authority

1. **Gates come first.** A failed or unmeasured gate blocks the next stage. Unmeasured is never a pass.
2. **Score comes second.** Among nodes that pass the same gates, the higher score wins.
3. **The agent executes the decision.** The agent may explain or challenge it in writing, but may not act against it.
4. **Only a new thesis ID can reopen a killed idea.** No parameter tweak counts as new evidence.
5. **Only the user can approve real money.** That is a capital switch, not a strategy verdict.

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

A bucket with no input file is **not measured**, not bad. `score.py` reports a `measured` map, a `research_score`, and a separate `potential_score`.

- `raw_score` = weighted sum of the seven buckets.
- `measured_weight_pct` = sum of the weights of buckets that were measured.
- `research_score` = `raw_score / measured_weight_pct * 100`. It ranks nodes on what was actually measured. Use it during research; it is not a promotion score.
- `potential_score` = `raw_score` + points from unmeasured items + 5 per recoverable risk flag, capped at 100. It is a direction, not an achievement.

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
- significance: 5 points available. Take the **weaker** of the p-value points and the Deflated-Sharpe points. If the Deflated Sharpe is not measured, use the p-value alone and add the `trials_unmeasured` flag.

p-value points (only when expectancy ratio > 0 and profit factor > 1):
- <0.01 → 5, <0.05 → 3, <0.10 → 1, else 0

Deflated-Sharpe points:
- >=0.95 → 5, >=0.90 → 3, >=0.80 → 1, else 0

With fewer than 20 trades, significance points cap at 2.

The p-value is a single-test check. The Deflated Sharpe is the multiple-testing check. A result that is significant alone but not after counting trials is not proven.

### Deflated Sharpe Ratio (exact)
Use daily returns from the equity curve (trade closes grouped by day, zero days included), per-period Sharpe `SR`, `T` days, sample skewness `g3`, Pearson kurtosis `g4`, trial count `N`, and the cross-trial per-period Sharpe standard deviation `sigma`:

```
SR0 = sigma * ((1 - gamma) * Phi^-1(1 - 1/N)
             + gamma * Phi^-1(1 - 1/(N*e)))
z = (SR - SR0) * sqrt(T - 1) / sqrt(1 - g3*SR + ((g4 - 1)/4)*SR^2)
DSR = Phi(z)
```

`gamma` is the Euler–Mascheroni constant. `Phi` is the standard normal CDF. `Phi^-1` is its inverse. N counts every configuration tried, including pruned, repeated and failed runs, every hyperopt epoch, every sieve combination and every FreqAI retrain. Record them in `trials.json`; `score.py` reads that ledger and also scans `tree/nodes`. A node that is already logged in the ledger is counted once, not twice. Correlated variants overstate N; that makes the test conservative in the wrong direction, so state the count honestly and prefer the full count.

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
Read `discipline.json` (template: `templates/discipline.json`). Each item is worth 1.0:
- `lookahead_check`: true
- `recursive_check`: true
- `holdout_locked`: true
- `one_change_per_run`: true
- `preregistered`: true

The process gate additionally reads `pair_order_ok`. Every true value must
be earned: set it only after running the check, and record the proving
artifact in the matching `*_evidence` field (lookahead/recursive export or
log, thesis windows, sorted whitelist). A discipline file with trues but no
evidence paths is self-certification — treat it as unmeasured in review.

## Gates

Gates are binary or three-state. They are reported in `gates` with `status` (`pass`, `weak`, `fail`, `unmeasured`), `detail`, and `recovery`.

| Gate | Pass | Weak | Fail | Unmeasured |
|---|---|---|---|---|
| lookahead | `lookahead_check` true | — | false or `lookahead_fail` true | no record |
| recursive | `recursive_check` true | — | false (fixable) | no record |
| holdout | `holdout_locked` true | — | false or `holdout_peeked` true | no record |
| selection | DSR >= 0.95 | DSR 0.05–0.95 | DSR < 0.05 | no trials or no DSR |
| benchmark | `directional`: return >= BTC and Calmar >= BTC. `market_neutral`: return > 0 (beats cash) and Calmar >= BTC | one of the two | both below the bar | no `benchmark.json` |
| stability | wf >= 60, pairs >= 60, fee_double true, correlation_ok true, plateau true | any measured item below pass but not fail | wf < 30 or pairs < 30 or fee_double false or correlation_ok false or plateau false | no stability file and no tree |
| funding | drag <= 25% | drag 25–50% | drag > 50% | funding absent or strategy not profitable |
| execution | detail timeframe used and notes present | one of the two | neither | no result meta |
| process | one-change, preregistration and pair-order all true | some measured, some missing | any false | all missing |

Funding drag = `abs(sum(funding_fees)) / net profit` when funding is a cost and net profit is positive. Funding rebates pass. If the strategy is not profitable, funding is unmeasured because it is not the cause.

### Benchmark family (`benchmark_family`, scoring 2.1.0)

A dollar-neutral book (for example funding carry, long one leg short another)
cannot beat BTC's absolute return in a bull year, so the directional legs are
the wrong bar and follow the thesis everywhere as a false "weak". Declared in
`thesis.json` before any result; passed to `score.py` with
`--benchmark-family` (run_node.py does it automatically):

- `directional` (default): pass = return >= BTC **and** Calmar >= BTC. Every
  archived replay uses this; the default keeps them byte-identical.
- `market_neutral`: pass = return > 0 (beats cash) **and** Calmar >= BTC. It
  keeps the risk-adjusted bar and drops the absolute-return leg that a neutral
  book can never satisfy.

Evidence for the change: thesis-20261210-cross-funding-carry (shelved 2026-12-11)
made +17.9% with Calmar 1.35 vs BTC Calmar 1.13 and was marked benchmark-weak
only on absolute return. The same scorecard now passes the benchmark gate under
`market_neutral` while its real blockers (correlation 0.814 > 0.80 with 5 pairs,
selection weak, paper unmeasured) still hold it.

A `recursive` failure is fixable: raise `startup_candle_count`, re-run, and record the fix. It does not invalidate the run.

The correlation check inside the stability gate is fixed at 0.80. Five liquid
majors are structurally ~0.8 correlated, so a small universe can fail the gate
through universe size alone — `walkforward.py` reports `correlation_pairs` and
`score.py` shows it as context. The honest fix is a wider declared pair set (a
declared axis), not a lower threshold.

## Absolute stops

Only two conditions make a run invalid, regardless of score. `score.py` reports `absolute_stops`, sets the score to 0, and the verdict is `kill` with certainty `invalid`.

| Condition | Meaning |
|---|---|
| `lookahead_check` false / `lookahead_fail` true | The strategy saw future data. Fix the code. |
| `holdout_locked` false / `holdout_peeked` true | The locked newest data was used too early. The result cannot be trusted. |

## Risk flags (not kills)

Every other problem lowers its bucket and opens a recovery branch. `score.py` lists each flag with a `recoverable` state and suggested fixes.

| Flag | Trigger | Recovery branches |
|---|---|---|
| `high_drawdown` | drawdown >25% | lower leverage, wider ATR stop, regime filter, smaller stake, drop bad pairs |
| `weak_edge` | profit factor <1.1 with >=20 trades | change entry logic, change exit logic, check fees |
| `test_failed` | expectancy <=0 on locked newest data | **not recoverable on this window** — kill and require a new untouched window |
| `execution_drag` | paper timeout rate >15% | order type, entry/exit pricing, `unfilledtimeout` |
| `stability_unmeasured` | no `stability.json` | walk-forward, pair consistency, doubled fee, plateau check |
| `paper_unmeasured` | no dry-run summary | run a dry run |
| `discipline_unmeasured` | no `discipline.json` | record the checks |
| `trials_unmeasured` | no trial count / no DSR | score the tree, or state the trial count |
| `funding_drag` | funding >25% of gross profit | funding-aware entries, shorter holds, spot instead of perp |
| `below_benchmark` | strategy below BTC buy-and-hold | change thesis, or explain why risk-adjusted exposure is better |
| `pair_concentration` | fewer than 60% of pairs positive | drop bad pairs, or accept a narrower thesis |
| `detail_missing` | no detail timeframe | download it, or report that the backtest is coarser than claimed |

## Decision matrix

`score.py` emits `decision`, `certainty`, and `next_action`.

### Research dataset
- Absolute stop → `kill`, certainty `invalid`.
- Selection fail → `prune`, certainty `failed_selection`. Do not validate.
- Benchmark fail → `prune`, certainty `below_benchmark`. Do not validate.
- Selection or stability unmeasured → `hold`, certainty `insufficient_evidence`.
- Research score >= 60 and stability pass and benchmark pass/weak → `validate`, certainty `survivor`.
- Research score < 40 → `grow`, certainty `recovery`.
- Otherwise → `grow`, certainty `recovery`.

### Validation dataset (single use)
- Absolute stop → `kill`, certainty `invalid`.
- Expectancy <=0 or profit factor <1 → `kill`, certainty `failed_validation`.
- Selection fail → `kill`, certainty `failed_validation`.
- Benchmark fail → `hold`, certainty `blocked`. Do not paper.
- Any gate unmeasured → `hold`, certainty `insufficient_evidence`.
- Raw score >= 75 and all gates pass → `paper`, certainty `validated`.
- Otherwise → `hold`, certainty `needs_work`.

### Locked test dataset
- Expectancy <=0 → `kill`, certainty `failed_validation`.
- Otherwise → `paper`, certainty `validated`.

### Paper stage
- Raw score >= 85 and all gates pass → `ask_user_live`, certainty `paper_passed`.
- Otherwise → `continue_paper`, certainty `paper_running`.

### Live stage
- Monitor. Any absolute stop or drawdown breach → stop and ask.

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

Bands do not override gates, pattern, or the user's live-money decision. A high score with an open gate is not ready.

## Versioning

`score.py` writes `scoring_version` and `skill_version` into every scorecard. The version is frozen for the run. Changing a threshold or a bucket requires:
1. a `CHANGELOG.md` entry with evidence from a completed run,
2. a version bump,
3. an acceptance test against archived artifacts.

Never change the rules to make a specific strategy pass.

## References and definitions

- **Deflated Sharpe Ratio**: Bailey, D. H. & López de Prado, M. (2014),
  *The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest
  Overfitting and Non-Normality*, Journal of Portfolio Management 40(5).
  Builds on the Probabilistic Sharpe Ratio (Bailey & López de Prado, 2012):
  the probability that a strategy's true Sharpe exceeds a benchmark (here
  the selection-adjusted threshold SR0) given observed skew/kurtosis and
  trial count N. `score.py` implements the formula in §"Deflated Sharpe
  Ratio (exact)" above; if this file and the paper ever disagree, this file
  wins for this skill (see Versioning).
- **Expectancy UCB** (used by `sieve.py`/`kill-protocol.md`): one-sided 95%
  upper confidence bound on mean per-trade profit ratio,
  `mean + 1.645 * sd / sqrt(n)` over closed trades. `best_ucb <= 0` means
  even the optimistic bound is non-positive.
- **Calmar**: total return divided by max drawdown over the same window.
- **Profit factor**: gross winning money / gross losing money (absolute).

## Reporting rules

Always report: measured score, research score, potential score, band, bucket scores, `measured` map, gates, flags, absolute stops, pattern (if tree), files used, and one next step. Say which gates are unmeasured. Never call a strategy "profitable" because of a backtest alone.
