# Changelog — strategy-lab

The skill version is frozen during a strategy run and recorded in every scorecard and verdict. Changes happen only after a verdict, one change per version, tested against archived artifacts.

## 2.1.0 — 2026-12-10

Trigger: FundingFade verdict (`shelve`, certainty `insufficient_evidence`). Full run record in `user_data/strategy_lab/fundingfade/` (journal, falsification, retro).

### Changed
- Template pair made loadable by current freqtrade (2026.11): `templates/config.example.json` no longer carries a `protections` block (rejected with ConfigurationError by `deprecated_settings.py`); protections moved to a `protections` property in `templates/strategy.example.py` (same CooldownPeriod / MaxDrawdown / StoplossGuard settings). Template config also gains `entry_pricing`/`exit_pricing` (`price_side: same`, order book top 1) — without them, Binance runs fail with "Ticker pricing not available for Binance."

### Evidence
- FundingFade run hit both errors before its first backtest: lint `config.protections` warning on the corrected config, and `lookahead-analysis` exit 2 on ticker pricing with the template-derived config.
- Falsification (0/12 survivors at stress fees on the declared universe, best UCB +0.0047) proved the sieve universe freeze catches pair-set narrowing that stability gates miss — no scoring change was needed.

### Acceptance test
- Template strategy compiles; template config loads via `freqtrade list-strategies` with no deprecated-settings or ticker-pricing error; `lint.py` on a template-derived config reports 0 errors (the `config.protections` warning is now a known false positive when protections live in the strategy — documented here rather than changed, to keep this to one change).
- `score.py` replay of the archived FundingFade n003 result (tree snapshot n000–n002, trials 41) reproduces score **11.6** exactly — scoring unchanged.

## 2.0.0 — 2026-12-08

Trigger: RegimeTrend verdict (`kill`, certainty `failed_validation`). Full case study in `reference/regimetrend-case-study.md`.

### Added
- Final-verdict rule: thesis IDs, agent verdict is final, no resurrection, decisions ledger.
- Falsification phase and `kill-protocol.md`: declared search space, stress costs, survivor map, certainty labels.
- Deflated Sharpe Ratio in `score.py`, with trial counting from `tree/nodes` and `trials.json`.
- `trials.json` ledger and `trial_log.py`; hyperopt epochs, sieve combinations, FreqAI runs and repeat backtests count as trials.
- BTC benchmark gate and funding-drag gate.
- Stability gate: walk-forward windows, pair consistency, doubled fee, correlation, plateau.
- Execution gate: detail timeframe used, notes present.
- Process gate: one change, preregistration, pair order.
- Research score and measured coverage so unmeasured buckets do not make a weak node look promising.
- `freqtrade-toolbox.md`: backtesting, hyperopt (loss functions, spaces, custom losses), FreqAI, lookahead, recursive, analysis, plots, dry-run, data.
- `lint.py`, `walkforward.py`, `sieve.py` (grid falsification), `trial_log.py`.
- Case study, lessons, retro and verdict templates.

### Changed
- Grow rule is relative (10% of best, or 2 points when the best is under 20), not a fixed 5 points.
- Validation is single-use per thesis.
- Proof bucket uses the weaker of p-value and Deflated Sharpe.
- `potential_score` is no longer used to rank nodes; `research_score` is.
- Config example includes a protections block.
- Journal includes thesis ID, preregistration, trials, gates, verdict and skill version.
- FreqAI branch template includes the capability check and trial accounting.

### Evidence
- RegimeTrend: root + 34 nodes (35 recorded runs), best research +15.9%, validation -21.6%, BTC +116.9%, DSR 0.0075 at 35 runs, funding -79.14 on +158.97 net, 2/4 pairs positive, detail timeframe absent.
- Replay with the new scorer produces `prune (failed_selection)` for n018, matching the validation kill.

### Acceptance test
- `score.py` on the n018 result reproduces selection fail, funding weak, execution weak and `decision: prune`; 35 unique recorded runs, DSR 0.0075.
- `lint.py` flags the missing detail timeframe for the same config.
- `sieve.py --dry-run` prints the manifest; a 4-combination RegimeTrend grid returns `continue` with 4/4 survivors, and a 1-combination no-edge grid returns `kill`/`no_survivor_in_space` with UCB <= 0 and DSR < 0.05.
- `walkforward.py` completes a short two-window run, fills pairs/windows/fee-stress fields and writes benchmark + stability files.
- A detail-timeframe run with missing data returns `insufficient_evidence`, not a kill.
