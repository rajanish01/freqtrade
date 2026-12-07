# FreqAI branch playbook

FreqAI is a **branch**, not the starting point. The rules baseline is the benchmark; the model must beat it.

## When to open it

Open a FreqAI branch only when:
- the rules baseline has a stable, measured edge, and
- the pattern suggests the remaining problem is non-linear (regime changes, feature interactions), and
- the user is okay with extra compute time.

## What to reuse from the repo

- Example config: `config_examples/config_freqai.example.json`
- Example strategy: `freqtrade/templates/FreqaiExampleStrategy.py`
- Model examples: `freqtrade/freqai/prediction_models/`
- Docs: `docs/freqai.md`, `docs/freqai-configuration.md`, `docs/freqai-running.md`

Copy the examples into our own strategy/config. Do not edit the originals.

## Branch setup

- Keep the same fixed universe as the baseline. FreqAI cannot use pairlists that add or remove pairs.
- Name the branch `strategy/<name>-freqai`.
- Give it its own `user_data/configs/<name>-freqai.dryrun.json`.
- Keep `dry_run: true` and no keys.

## Label and features

- Label: forward ATR-normalized return or a volatility/trend regime. Keep the horizon aligned with the timeframe.
- Features: the same indicators as the baseline plus funding, open interest, spread, and volatility measures.
- Use walk-forward retraining. No future data in labels or features.
- Use outlier removal and normalization from the FreqAI pipeline.

## Gate

Keep the FreqAI branch only if all are true:
- beats the rules baseline on validation data,
- beats it on the locked newest data **once**,
- improves risk-adjusted return, not just raw profit,
- does not depend on one coin or one short period.

If it loses, prune it and keep the simpler baseline. Record the failed branch in the journal.

## Cost and safety

- Ask the user before a long hyperopt, GPU run, or reinforcement-learning run.
- Check model age, retrain success and prediction drift during the dry run.
- Never deploy, restart or change cloud settings without asking.
