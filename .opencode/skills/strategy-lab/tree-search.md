# Tree search — grow, prune, stop

The tree is how we explore without fooling ourselves. Each node is one clear attempt. The score and the pattern decide what happens next — not a fixed number of tries.

Branch policy (strict, SKILL.md hard rule 5): run all tree work on `strategy/strategy-<name>`, forked from `skill/strategy-lab`. The branch merges back into `skill/strategy-lab` when the thesis concludes; `develop` only receives a paper-stage pass. `run_node.py` refuses to run on any other branch.

## Node file format

Save every node as `user_data/strategy_lab/<name>/tree/nodes/<node-id>.json`:

```json
{
  "id": "n001",
  "parent": "root",
  "change": { "field": "leverage", "from": 1, "to": 2 },
  "dataset": "research",
  "result_file": "user_data/backtest_results/....json",
  "score": 62.4,
  "potential_score": 78.0,
  "flags": ["stability_unmeasured"],
  "pattern": { "trend": "improving", "plateau_width": 0.45 },
  "decision": "grow",
  "why": "score improved and nearby leverage values also work"
}
```

`score.py --tree <folder>` reads all `*.json` files in that folder. Use scorecard files or node files that contain a numeric `score`.

## Branch rules

Each branch changes exactly one thing:
- leverage (1x, 2x)
- stop width or stop style
- ROI style (fixed table, R-based, dynamic)
- stake sizing (fixed, volatility-targeted)
- exit style (signal, custom, model)
- pair set
- timeframe or detail timeframe
- regime filter on/off
- FreqAI on/off, model, or label

Never mix two changes in one node. If you must try a combination, make it a child of a node that already proved one of the changes.

Pair order is not free. Sort the pair whitelist and keep it stable. Reordering pairs changes results (it changes which trade gets the open slot) and must be its own node. Normalize configs before diffing and record the actual diff.

Hyperopt and FreqAI runs are branches too. A hyperopt epoch is not a free trial; log it. A FreqAI retrain is not a free trial; log it.

## Reading the pattern

After each round, look at:
- **score level** — is the best node close to the paper-trade band?
- **plateau width** — do nearby settings also work? Wide is good; a single spike is a warning.
- **trend** — are new branches improving, flat, or declining?
- **score spread** — huge spread means the result is fragile.
- **flags** — what is actually blocking the score?
- **measured coverage** — are we judging a real result or mostly zeros?

## Recheck anti-patterns before growing

Improvement is continuous, but so are the old failure modes. Before growing
any branch, recheck the node against the intake anti-pattern list (journal
"Prior runs" section) and the flags: pair concentration, funding drag,
missing detail data, benchmark blindness, single-spike results, pair-order
accidents. A node exhibiting a known anti-pattern goes to a recovery branch
addressing that pattern (per `scoring.md` flag recoveries) — it is not
grown around. When a node fails in a *new* way, record it in the journal
and propose it as a retro lesson candidate at verdict time; do not silently
normalize the failure and continue.

## Grow

Grow a branch when:
- its score is within 10% of the best score, or within 2 points when the best is under 20, and
- at least one nearby setting also works, or the trend is improving, and
- the reason for the score is understood (not a random spike).

A fixed 5-point rule is meaningless when the best score is 5.5. Use the relative rule. Grow the smallest useful change first. Prefer 1x leverage and better entry/exit logic before adding leverage.

## Budget the compute before growing

Estimate first, grow second (procedure: `references/runtime-profile.md` §4):

- Time one short backtest; extrapolate the round's cost.
- Sieve/hyperopt/walk-forward: use their dry-run/manifest modes to count
  combinations/windows before running. Start with a capped rung; expand
  only with measured timings.
- Ask the user before a run estimated over ~30 minutes.
- If other processes share the machine, leave CPU/RAM headroom (fewer
  parallel jobs, thread caps) — a swapped or starved run produces
  timing-skewed evidence and wastes trials.

## Trials and discovery

Every node is a trial. Log it in `trials.json` with `trial_log.py`.

- **Hyperopt** is a discovery tool inside a node, not a node substitute. Every epoch counts as a trial. Re-backtest the chosen parameters with detail, protections and a note. Never hyperopt on validation or the holdout.
- **FreqAI** is a branch. Every model run and retrain counts. It must beat the rules baseline on validation and the locked window, risk-adjusted.
- **Sieve** combinations count. Every full-window run counts, and every walk-forward window run counts too. A 200-combination sieve with 6 windows per survivor is up to 1,400 trials. The script writes the total to `trials.json`.
- The Deflated Sharpe uses the full count. A result that only looks good after ignoring trials is not evidence.

See `freqtrade-toolbox.md` for the command map.

## Prune

Prune a branch when:
- it is more than 10 points below the best with no clear fix, or
- it keeps getting worse as you refine it, or
- its profit depends on one coin or one short period, or
- it only works with settings that are far away from everything else (a lonely spike), or
- it is much more complex than a nearby branch with a similar score.

Record why it was pruned. Failed branches are evidence too.

## Stop

Consider stopping when:
- the best node is ready for validation, or
- no unexplored branch can plausibly close the gap, or
- the pattern is flat and every remaining change is cosmetic, or
- the next step would need the locked newest data.

Stopping is a decision, not a budget rule. Write it down with the reason.

## Validation and the locked data

- Research nodes use old data.
- Validation confirms the top 1–3 pre-registered nodes on a separate older window.
- Validation is single-use per thesis. Do not run variants on it. If the thesis fails, kill it.
- The locked newest window is used **once**, by the final survivor.
- If it fails, kill the thesis for this window. Do not tune against it. Collect a new untouched window before trying again.

## FreqAI branch

- Build the rules baseline first. It is the benchmark.
- Add a FreqAI child node: same universe, model predicts a forward return or volatility regime.
- Use walk-forward retraining and clean labels. No future data.
- Keep the model branch only if it beats the baseline on validation **and** the locked test using risk-adjusted measures.
- If the model branch loses, prune it and keep the simpler baseline.

## Leverage policy

- 1x is the default.
- 2x is allowed only when the pattern is stable across coins, time and nearby settings.
- Above 2x: ask the user first.

## Complexity penalty

If two nodes are within 3 points, keep the one with fewer rules, fewer parameters, and fewer moving parts. Simple survives live trading better.
