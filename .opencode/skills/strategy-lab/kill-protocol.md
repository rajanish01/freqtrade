# Kill protocol — when a thesis is dead

A kill is final. The agent cannot reopen it. The user cannot override it; a new idea needs a new thesis ID and new evidence.

Absolute proof over every imaginable combination is impossible. The skill proves the strongest honest claim: **within the declared search space, data and cost model, no combination survives.** The verdict always states that space.

## The seven requirements

A `kill` requires all seven. If any is missing, the verdict is `hold` or `shelve`, not `kill`.

1. **Declared space, written before the test.** Pairs, timeframes, regimes, sides, entry/exit families, stop and ROI families, leverage, costs. Record it in `thesis.json`. Do not expand it after seeing results.
2. **Coverage.** Every axis is tested at its declared levels. A coarse grid is allowed if documented and refined around any survivor. State the number of combinations and the coverage gaps.
3. **No survivor.** No combination has positive expectancy after stress costs (double fees, funding, slippage) on the full research window, on the declared pair coverage threshold, and across the walk-forward sub-windows that cover the research regimes. A single positive pair or a single regime is concentration, not a survivor.
4. **Statistical bound.** The best combination's 95% upper confidence bound on expectancy is <= 0, and its Deflated Sharpe is below 0.05 with all trials counted. UCB here is `sieve.py`'s one-sided bound: mean per-trade profit ratio + 1.645 × sd/√n (definition in `scoring.md` References). If a separate zero-fee run already shows gross expectancy <= 0, that is a structural kill; record the run.
5. **No single spike.** The best region is not one lonely parameter point. A single spike is a warning, not a survivor.
6. **Recorded evidence.** Search space, combination count, survivor count, best combination, UCB, DSR, cost stress, windows, pairs, regimes, structural cause.
7. **Holdout untouched.** A kill never consumes the locked newest data. If the holdout was opened, the run is invalid, not a kill.

If any combination survives, the verdict is **not** a kill. It becomes a branch and goes to validation.

## Useful implications

- **Leverage cannot rescue a kill.** If expectancy is <= 0 at 1x, leverage only scales the loss. A 1x kill is robust to leverage.
- **Costs are part of the thesis.** If the edge only exists at zero fees, it does not exist.
- **Timeframes are part of the thesis.** A 1h result that dies at 4h and 1d is a narrow artifact, not a robust edge.
- **Pairs are part of the thesis.** One positive pair out of five is concentration, not diversification.

## Certainty labels

| Label | Meaning |
|---|---|
| `no_survivor_in_space` | The test covered the declared space and found no survivor. Strongest kill. |
| `failed_validation` | The single-use validation window failed. Final for this thesis and window. |
| `invalid` | Lookahead leak or holdout peek. The run cannot be trusted. |
| `insufficient_evidence` | A hold. Not a kill. Collect the missing evidence. |

`failed_validation` is a final action but a weaker claim than `no_survivor_in_space`. Say which one you have.

## How to run the falsification test

1. Fill `thesis.json` from `templates/thesis.json`. Freeze the space.
2. Estimate the compute: combinations x average backtest time. Ask the user before a long run.
3. Run `sieve.py --thesis ... --out ...`. Use `--dry-run` first to print the manifest.
4. The script screens every combination on the full research window at stress costs, then runs the walk-forward windows only for stage-1 survivors. It records the survivor map, pair coverage, regimes, UCB and DSR.
5. If `survivors` is empty, `coverage_complete` is true, `best_ucb` <= 0 and `best_dsr` < 0.05, write `verdict.json` with `verdict: kill`, `certainty: no_survivor_in_space`. Copy the `reason` from the script.
6. If a survivor exists, continue to validation. Do not kill.
7. If coverage is incomplete, the run was capped, or the statistical bound is missing, `certainty: insufficient_evidence`. Hold.

## Verdict record

Write `verdict.json` from `templates/verdict.json` and append it to `decisions.json` **on `skill/strategy-lab`** (every strategy forks from there and merges back there — hard rule 5). Then merge `strategy/strategy-<name>` back into `skill/strategy-lab` with user approval. `develop` is only touched after a paper-stage pass.

- `thesis_id`: the ID from `thesis.json`.
- `verdict`: `kill`, `shelve`, `promote`, `paper` or `live`.
- `certainty`: one of the labels above.
- `scope`: space, windows, pairs.
- `evidence`: paths and numbers.
- `reason`: one short paragraph with numbers.
- `next_action`: new thesis, or stop.
- `skill_version`, `scoring_version`, `date`.

## No resurrection

- A parameter tweak is not a new thesis.
- Reusing the same validation window is not new evidence.
- A new pair on the same signal is a new thesis only if the pair set is a declared axis and the test is fresh.
- The intake step checks `decisions.json`. If the idea matches a killed thesis, stop and say so.
