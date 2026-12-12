# Freqtrade toolbox — what to use, and when

The skill must use the right freqtrade feature for the job. Some features are **discovery** (hyperopt, FreqAI), some are **evidence** (backtesting, lookahead, recursive, analysis), and some are **sanity checks** (plots, show-trades). Never confuse discovery with evidence.

## 0. Capability check (run before promising a feature)

```bash
.venv/bin/python -c "import optuna; print(optuna.__version__)"
.venv/bin/python -c "import lightgbm, sklearn; print('freqai deps ok')"
.venv/bin/python -c "import torch; print(torch.__version__)"
.venv/bin/freqtrade list-hyperoptloss
.venv/bin/freqtrade list-freqaimodels
.venv/bin/freqtrade list-exchanges
.venv/bin/freqtrade list-timeframes -c <config>
```

If a check fails, say so and stop. Do not pretend the feature ran.

Optional extras (ask the user before installing; never edit `pyproject.toml`):

```bash
.venv/bin/pip install -e ".[hyperopt]"     # optuna, cmaes, scikit-learn
.venv/bin/pip install -e ".[freqai]"       # lightgbm, xgboost, sklearn, tensorboard
.venv/bin/pip install -e ".[freqai_rl]"    # stable-baselines3, torch, gymnasium
.venv/bin/pip install -e ".[plot]"         # plotly
```

Current project extras are defined in `pyproject.toml` under `[project.optional-dependencies]`. If `list-hyperoptloss` prints `LOAD FAILED`, optuna is missing. If `list-freqaimodels` is empty, the FreqAI extras are missing.

## 1. Data

| Task | Command |
|---|---|
| Download candles | `freqtrade download-data --exchange binance --pairs <pairs> -t 1h 5m --timerange <range> --trading-mode futures --candle-types futures funding_rate mark` |
| Download trade data | add `--dl-trades` |
| List data and coverage | `freqtrade list-data -c <config> --show-timerange` |
| Convert format | `freqtrade convert-data --format-from feather --format-to parquet` |
| Trades → OHLCV | `freqtrade trades-to-ohlcv -p <pairs> -t 1m 5m` |
| Pairs / markets / timeframes | `freqtrade list-pairs`, `list-markets`, `list-timeframes` |
| Test a pairlist | `freqtrade test-pairlist -c <config>` |
| Resolved config | `freqtrade show-config -c <config>` |
| Strategies | `freqtrade list-strategies -c <config>` |

Rules:
- Download the **detail timeframe for every pair** before claiming detailed fills. If it is missing, say so.
- Futures backtests need `funding_rate` and `mark` data. Missing funding data makes perp results optimistic.
- `--prepend` is for extending old data; do not silently mix data sources.

## 2. Backtesting

```bash
freqtrade backtesting -s <Name> -c <config> \
  --timerange <range> --timeframe-detail 5m --fee 0.001 \
  --enable-protections --cache none --export trades \
  --backtest-directory user_data/strategy_lab/<name>/backtests \
  --breakdown year month \
  --notes "<node>: <one change>"
```

Useful flags:
- `--timeframe-detail` — intrabar fills and stops. Use it; check it actually appears in `.meta.json`.
- `--enable-protections` — only works if the strategy or config defines protections.
- `--cache none` — required for evidence runs; caching can silently reuse an old result.
- `--breakdown day week month year weekday` — period diagnosis.
- `--strategy-list A B` — compare variants on the same data.
- `--enable-dynamic-pairlist` — only when the pairlist is the tested change.
- `--eps` — position stacking; **never** use for a promotion run. It cannot be reproduced live.
- `--export trades` — needed for `backtesting-analysis`, funding totals and DSR.
- `--notes` — required. It is how the node is identified later.

Inspect results:

```bash
freqtrade backtesting-show --backtest-filename <result.json> --show-params --show-pair-list --breakdown year
freqtrade show-trades --db-url <db> --trade-ids <ids>
freqtrade plot-profit -s <Name> -c <config> --timerange <range>
freqtrade plot-dataframe -s <Name> -c <config> -p <pair> --timerange <range> --indicators1 ema_fast ema_slow
```

Plots and `show-trades` are sanity checks. They are not evidence for the score.

### Backtesting analysis

```bash
freqtrade backtesting-analysis --backtest-filename <result.json> \
  --analysis-groups 0 1 2 3 4 5 \
  --enter-reason-list <tags> --exit-reason-list <tags> \
  --indicator-list close rsi profit_abs \
  --rejected-signals --analysis-to-csv
```

Use it to answer:
- Which exit reason loses money? (`roi`, `stop_loss`, `trailing_stop_loss`, `exit_signal`)
- Which pair carries the result? (`--analysis-groups 4`)
- Which entry tag is weak? (`--analysis-groups 1 2`)
- Which days or months are bad? (`backtesting-show --breakdown` or `backtesting --breakdown`)
- Are signals rejected by filters? (`--rejected-signals`)

## 3. Hyperopt

Hyperopt is **discovery**, not evidence. It selects parameters in-sample. The result must be re-backtested with detail, protections and a note, and scored as a new node.

When to use:
- The rules baseline exists and is stable.
- The remaining problem is parameter choice, not thesis.
- The user accepts the compute.
- Never on validation or the locked newest window.
- Never to rescue a failed thesis. One hyperopt run = one search; log it.

```bash
freqtrade hyperopt -s <Name> -c <config> \
  --timerange <research-range> --timeframe-detail 5m --fee 0.001 \
  --enable-protections --spaces buy sell \
  -e 100 --min-trades 50 --random-state 42 \
  --hyperopt-loss SharpeHyperOptLossDaily \
  --print-all --print-json -j -1
```

Key flags:
- `--spaces` — `buy`, `sell`, `enter`, `exit`, `roi`, `stoploss`, `trailing`, `protection`, `trades`, `all`.
- `--hyperopt-loss` — see the list below.
- `--min-trades` — prevents a lucky 3-trade result from winning.
- `--random-state` — reproducible.
- `--print-all` / `--print-json` — keep the trial record.
- `--analyze-per-epoch` — recompute indicators once per epoch; faster, but check it still matches the strategy.
- `--early-stop` — stop after N epochs without improvement.
- `--hyperopt-path` — folder with custom `IHyperOptLoss` classes.

Built-in losses (`freqtrade list-hyperoptloss`):
- `SharpeHyperOptLoss`, `SharpeHyperOptLossDaily` — risk-adjusted return.
- `SortinoHyperOptLoss`, `SortinoHyperOptLossDaily` — downside risk.
- `CalmarHyperOptLoss` — return / max drawdown.
- `MaxDrawDownHyperOptLoss`, `MaxDrawDownRelativeHyperOptLoss`, `MaxDrawDownPerPairHyperOptLoss` — drawdown control.
- `ProfitDrawDownHyperOptLoss` — profit with a drawdown penalty.
- `MultiMetricHyperOptLoss` — several metrics together.
- `OnlyProfitHyperOptLoss` — raw profit; **avoid**, it ignores risk.
- `ShortTradeDurHyperOptLoss` — duration only; avoid for edge discovery.

Custom loss: subclass `IHyperOptLoss` and implement `hyperopt_loss_function`; put it in a local folder and pass `--hyperopt-path`. Custom losses count as skill code: one change per version, with evidence.

Results:

```bash
freqtrade hyperopt-list --best --profitable --min-trades 50
freqtrade hyperopt-show --best --print-json --breakdown year
freqtrade hyperopt-show -n <epoch> --print-json
```

**Trial accounting:** every epoch is a trial. Log the run in `trials.json` with `kind: "hyperopt"`, `count: <epochs>`, and the best Sharpe if available. `score.py` uses the count in the Deflated Sharpe. A 100-epoch hyperopt is 100 trials, not one.

**Materializing a winner:** `hyperopt_apply.py --lab <lab> --parent <node> --strategy <Name> --hyperopt-filename <pickle> --epochs 100 --space buy` bakes the winning buy/sell params into `<Name>H<node>.py` and runs the full node pipeline (lint, backtest, lookahead, score, trials). It prints the `trial_log.py` command for the epochs themselves — log them.

## 4. FreqAI

FreqAI is a **branch** beside the rules baseline, not a replacement. The baseline is the benchmark.

When to use:
- The rules baseline has a stable, measured edge.
- The remaining problem is non-linear: regime changes, feature interactions, volatility clustering.
- The user accepts the compute.
- The dependencies are installed (`.[freqai]`; add `.[freqai_rl]` for RL).

What to reuse:
- Config: `config_examples/config_freqai.example.json`
- Strategy: `freqtrade/templates/FreqaiExampleStrategy.py`
- Models: `freqtrade/freqai/prediction_models/`
- Docs: `docs/freqai.md`, `docs/freqai-configuration.md`, `docs/freqai-feature-engineering.md`, `docs/freqai-running.md`, `docs/freqai-reinforcement-learning.md`

Core config fields:
- `freqai.enabled`, `identifier`, `purge_old_models`
- `train_period_days`, `backtest_period_days`
- `feature_parameters` (include_timeframes, include_corr_pairlist, indicator_periods, label_period_candles, weight_factor, principal_component_analysis, DI_threshold, noise)
- `data_split_parameters` (test_size, shuffle, random_state)
- `model_training_parameters`
- `fit_live_predictions_candles`, `continual_learning`, `live_retrain_hours`

Strategy contract:
- `feature_engineering_expand_all`, `feature_engineering_expand_basic`, `feature_engineering_standard`
- `set_freqai_targets` (labels such as `&-s_close`, `&-s_return`, `&-s_volatility`)
- `self.freqai.start(dataframe, metadata, self)`
- Use `&`-prefixed feature names so FreqAI handles them.

Models: LightGBM, XGBoost, PyTorch MLP/Transformer, sklearn RandomForest, ReinforcementLearner. See `freqtrade list-freqaimodels` and `prediction_models/`.

Run:

```bash
freqtrade backtesting -s <FreqAIStrategy> -c <config> --freqaimodel LightGBMRegressor \
  --timerange <research-range> --timeframe-detail 5m --fee 0.001 \
  --enable-protections --cache none --notes "freqai: <one change>"

freqtrade backtesting ... --freqai-backtest-live-models   # use already-trained models
```

Rules:
- Walk-forward retraining, purge/embargo, no future data in labels or features.
- Same fixed universe as the baseline. FreqAI cannot use pairlists that add or remove pairs.
- Count every model run and retrain as a trial.
- Keep the branch only if it beats the rules baseline on validation **and** the locked newest data, risk-adjusted, without depending on one coin or one short period.
- Watch model age, retrain failures and prediction drift in dry-run.
- If the model branch loses, prune it. Record the failure.

## 5. Lookahead and recursive analysis

Lookahead (future-data leakage) is an invalidating stop:

```bash
freqtrade lookahead-analysis -s <Name> -c <config> \
  --timerange <research-range> --timeframe-detail 5m --fee 0.001 \
  --minimum-trade-amount 20 --targeted-trade-amount 100
```

- Use `--lookahead-analysis-exportfilename` to keep the report.
- `--allow-limit-orders` only when limit-order behavior is intentional; otherwise the default is safer.
- A `lookahead_bias` failure kills the run. Fix the code; do not argue with the report.

Recursive analysis (warm-up drift) is fixable:

```bash
freqtrade recursive-analysis -s <Name> -c <config> \
  --timerange <research-range> --startup-candle 199 499 999 1999
```

- If indicators drift, raise `startup_candle_count` and re-run.
- Cumulative indicators (OBV, ADX with long lookbacks, custom cumulative sums) are common offenders.
- Record the startup value used in the journal and discipline file.

Run lookahead on every **new entry/exit logic** and every finalist. Run recursive on every node with a new indicator or window. Expensive? Ask before a long batch; never skip the finalist.

## 6. Dry-run and live

```bash
freqtrade trade -c user_data/configs/<name>.dryrun.json --strategy <Name>
freqtrade webserver -c <config>          # FreqUI / REST
freqtrade show-config -c <config>
freqtrade test-pairlist -c <config>
```

- Dry-run is `dry_run: true`; no keys; config name ends `.dryrun.json`.
- Live is a separate `<name>.live.json` config (`dry_run: false`, keys via env
  vars only), gated by `lint.py --live` and `live-runbook.md`. Live needs a
  fresh, explicit yes from the user, recorded in the journal. Never auto-start.
- Paper/live measurement is automated by `dryrun_collect.py` (REST →
  `summary.json`); REST endpoints it reads: `/ping`, `/health`, `/status`,
  `/profit`, `/trades`, `/logs`, `/balance`.

## 7. Legacy and traps

- **Bare `freqtrade` may not be on PATH.** Always use `.venv/bin/freqtrade` and `.venv/bin/python` in this repo.
- **freqtrade 2026.11 does not create `--backtest-directory`.** If the directory does not exist, the result is silently written as `<dirname>-<timestamp>.zip` into the *parent* directory. `run_node.py` creates it first; if you run the raw command, `mkdir -p` the directory yourself.
- **`--timeframe-detail` must be strictly smaller than the strategy timeframe.** A 5m strategy needs 1m detail (and 1m data for every pair). `run_node.py` checks this before running.
- **`sieve.py` injects the declared space VALUES into the strategy parameters.** Declare the axes in the parameters' own domains (`selection: [1, 2]`, `inverse_vol: [false, true]`), never prose labels (`"1-vs-1"`, `"equal"`): a label lands in the generated file as `IntParameter(1, 2, default='1-vs-1')` and every combination crashes. Keep the labels as prose in `space_labels`.
- **Informative-pair merge byproducts make the column set non-deterministic.** `merge_informative_pair` adds `fund_<base>`/`date_<base>` columns only for pairs whose funding data covers the loaded range; on a universe with mid-history listings (APT 2022-10, ARB 2023-03) the truncated lookahead run lacks those columns and `DataFrame.compare` raises "Can only compare identically-labeled DataFrames". Drop the byproducts at the end of `populate_indicators` — a tooling crash, not a leak.
- **Wide universes need NaN-safe cross-sectional ranking.** A pair with no funding history in the range must not enter the rank as a fake zero (it would occupy a long slot); rank only among peers with a valid value and treat a thin cross-section (< 2x the selection) as no signal.
- **Config `protections` block is rejected by current freqtrade** (`deprecated_settings`). Protections belong in the strategy `protections` property. If lint ever suggests adding them to the config, that lint is stale — trust this trap list and the template.
- **Binance ticker pricing.** Without `entry_pricing`/`exit_pricing` (`price_side: same`, order book top 1, as in `templates/config.example.json`), Binance runs fail with "Ticker pricing not available for Binance." Keep those blocks in every config derived from the template.
- `freqtrade edge` is legacy. Do not build a new thesis on it.
- `--eps` (position stacking) cannot be reproduced live.
- `--cache` other than `none` can hide a changed strategy. Evidence runs use `none`.
- Plots and `show-trades` are sanity checks, not proof.
- A hyperopt score is not a strategy score. Re-backtest the chosen parameters.
- A FreqAI prediction is not a trade signal until the strategy's entry/exit rules use it, and the branch beats the baseline.

## 8. Trial ledger

Every discovery or evidence run is logged in `user_data/strategy_lab/<name>/trials.json`:

```json
{
  "trials": [
    {"id": "n001", "kind": "backtest", "result_file": "backtests/backtest-result-....json", "sharpe": 0.25, "note": "drop BTC"},
    {"id": "h001", "kind": "hyperopt", "count": 100, "best_sharpe": 0.91, "note": "SharpeDaily, buy+sell"},
    {"id": "f001", "kind": "freqai", "count": 1, "sharpe": 0.4, "note": "LightGBM, 30d train"}
  ]
}
```

Use `trial_log.py add --lab <lab> ...` to append. `score.py` reads it automatically when `--tree` points at the lab's `tree/nodes` folder. If the file is missing, state the trial count manually with `--trials N`. Never undercount: every pruned node, every hyperopt epoch, every sieve combination and every model retrain counts.

## 9. In-repo reference index (read these, in this order, when building)

The repo itself is the primary documentation — prefer it over memory or
web results, and it works offline on any machine.

| Need | Reference in this repo |
|---|---|
| Strategy callbacks (all signatures) | `docs/strategy-callbacks.md` |
| Strategy customization patterns | `docs/strategy-customization.md`, `docs/strategy-advanced.md`, `docs/strategy-101.md` |
| Exits comparison | `docs/includes/strategy-exit-comparisons.md` |
| Protections catalog | `docs/includes/protections.md` |
| Pairlists | `docs/includes/pairlists.md` |
| Pricing / order types | `docs/includes/pricing.md` |
| Configuration reference | `docs/configuration.md` |
| Data download (candle types, formats) | `docs/data-download.md` |
| Hyperopt | `docs/hyperopt.md`, `docs/advanced-hyperopt.md` |
| FreqAI | `docs/freqai.md`, `docs/freqai-configuration.md`, `docs/freqai-feature-engineering.md`, `docs/freqai-running.md`, `docs/freqai-reinforcement-learning.md` |
| Skill patterns (short side, funding, regime) | `templates/patterns.md` in this skill |
| Worked strategy example | `templates/strategy.example.py` in this skill |

Skill-internal references: `scoring.md` (exact score/gate rules and
statistical definitions), `tree-search.md`, `kill-protocol.md`,
`dryrun-review.md`, `lessons.md`, `references/runtime-profile.md`
(agent/machine adaptation).

## 10. Compute budgeting (any machine)

Before hyperopt, sieve, or walk-forward runs: estimate from one timed
backtest, cap the first rung, and ask the user before long runs. Full
procedure: `references/runtime-profile.md` §4. Defaults in scripts
(e.g. sieve `--max-combos 200`) are ceilings, not recommendations — a
200-combination sieve is a multi-hour job on modest hardware.
Co-resident processes (a local model server, a previous backtest) share
CPU and RAM: check `free -h`, keep headroom, reduce parallelism
(`-j`, `OMP_NUM_THREADS`) instead of swapping.

## 11. Researching patterns online (Phase 0.5)

Procedure and artifact: `SKILL.md` Phase 0.5 + `templates/research.md`.
Source hierarchy, strongest first:

1. Peer-reviewed / working papers with sample period, universe, and costs
   stated (SSRN, arXiv, journal versions). Check for lookahead in labels
   and realistic fee/slippage/funding assumptions.
2. Official docs (exchange, ccxt, freqtrade in-repo `docs/`).
3. Open-source implementations with licence stated (freqtrade strategy
   repos, GitHub). Read the code, not just the README claims; check the
   licence before reusing anything beyond the idea.
4. Reputable quant engineering blogs — useful for mechanisms and failure
   reports, weakest for reported performance.

Rules: ≥3 independent sources with ≥1 primary; log URL + access date +
key claim per source; record negative evidence (regimes where the pattern
fails, crowding, capacity); recompute reported edges under *our* costs
before believing them; never cite a source you did not actually open.
No web access → record `research.md` as offline-limited and proceed from
in-repo docs + prior lab runs. Fabricated citations are a hard failure.
