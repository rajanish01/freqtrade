# Tree search — grow, prune, stop

The tree is how we explore without fooling ourselves. Each node is one clear attempt. The score and the pattern decide what happens next — not a fixed number of tries.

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

## Reading the pattern

After each round, look at:
- **score level** — is the best node close to the paper-trade band?
- **plateau width** — do nearby settings also work? Wide is good; a single spike is a warning.
- **trend** — are new branches improving, flat, or declining?
- **score spread** — huge spread means the result is fragile.
- **flags** — what is actually blocking the score?
- **measured coverage** — are we judging a real result or mostly zeros?

## Grow

Grow a branch when:
- its score is within 5 points of the best, and
- at least one nearby setting also works, or the trend is improving, and
- the reason for the score is understood (not a random spike).

Grow the smallest useful change first. Prefer 1x leverage and better entry/exit logic before adding leverage.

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
- Validation confirms the top 2–3 nodes on a separate older window.
- The locked newest window is used **once**, by the final survivor.
- If it fails, shelve the strategy for this window. Do not tune against it. Collect a new untouched window before trying again.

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
