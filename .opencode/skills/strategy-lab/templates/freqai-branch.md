# FreqAI branch playbook

FreqAI is a **branch**, not the starting point. The rules baseline is the benchmark; the model must beat it.

## When to open it

Open a FreqAI branch only when:
- the rules baseline has a stable, measured edge, and
- the pattern suggests the remaining problem is non-linear (regime changes, feature interactions, volatility clustering), and
- the FreqAI dependencies are installed, and
- the user is okay with extra compute.

## Capability check first

```bash
.venv/bin/python -c "import lightgbm, sklearn; print('freqai deps ok')"
.venv/bin/python -c "import torch; print(torch.__version__)"
.venv/bin/freqtrade list-freqaimodels
```

If `list-freqaimodels` is empty or imports fail, stop and say so. Install extras only with user approval:

```bash
.venv/bin/pip install -e ".[freqai]"
.venv/bin/pip install -e ".[freqai_rl]"   # RL models
```

## What to reuse from the repo

- Example config: `config_examples/config_freqai.example.json`
- Example strategy: `freqtrade/templates/FreqaiExampleStrategy.py`
- Model examples: `freqtrade/freqai/prediction_models/` (LightGBM, XGBoost, PyTorch MLP/Transformer, sklearn RandomForest, ReinforcementLearner)
- Docs: `docs/freqai.md`, `docs/freqai-configuration.md`, `docs/freqai-feature-engineering.md`, `docs/freqai-running.md`, `docs/freqai-reinforcement-learning.md`

Copy the examples into our own strategy/config. Do not edit the originals.

## Branch setup

- Keep the same fixed universe as the baseline. FreqAI cannot use pairlists that add or remove pairs.
- Name the branch `strategy/<name>-freqai`.
- Give it its own `user_data/configs/<name>-freqai.dryrun.json`.
- Keep `dry_run: true` and no keys.
- Record the `identifier`, model class and training windows in the journal.

## Config fields that matter

- `freqai.enabled`, `identifier`, `purge_old_models`
- `train_period_days`, `backtest_period_days`
- `feature_parameters` (include_timeframes, include_corr_pairlist, indicator_periods, label_period_candles, weight_factor, principal_component_analysis, DI_threshold, noise)
- `data_split_parameters` (test_size, shuffle, random_state)
- `model_training_parameters`
- `fit_live_predictions_candles`, `continual_learning`, `live_retrain_hours`

## Label and features

- Label: forward ATR-normalized return, forward return, or a volatility/trend regime. Keep the horizon aligned with the timeframe.
- Features: the same indicators as the baseline plus funding, open interest, spread, and volatility measures.
- Use walk-forward retraining. Purge and embargo to stop label leakage.
- Use outlier removal and normalization from the FreqAI pipeline.
- `&`-prefixed feature names are handled by FreqAI. Do not leak the target into features.

## Run

```bash
freqtrade backtesting -s <FreqAIStrategy> -c <config> \
  --freqaimodel LightGBMRegressor \
  --timerange <research-range> --timeframe-detail 5m --fee 0.001 \
  --enable-protections --cache none --notes "freqai: <one change>"

freqtrade backtesting ... --freqai-backtest-live-models
```

## Trial accounting

- Every model run and retrain is a trial. Log it in `trials.json` with `kind: "freqai"` and a count.
- A hyperparameter search inside FreqAI counts every configuration it tries.
- The Deflated Sharpe uses the total. Do not ignore model runs because they are slow.

## Gate

Keep the FreqAI branch only if all are true:
- beats the rules baseline on validation data,
- beats it on the locked newest data **once**,
- improves risk-adjusted return, not just raw profit,
- does not depend on one coin or one short period.

If it loses, prune it and keep the simpler baseline. Record the failed branch in the journal and `trials.json`.

## Cost and safety

- Ask the user before a long hyperopt, GPU run, or reinforcement-learning run.
- Check model age, retrain success and prediction drift during the dry run.
- Never deploy, restart or change cloud settings without asking.
