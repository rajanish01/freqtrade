# Runtime profile — adapt the work to the machine and the agent

This skill runs under different agents and machines: hosted models, local
models, fast or slow hardware. Nothing here names a specific model or
vendor. At Phase 0, measure what you actually have, write it into the
journal ("Runtime" section), and scale the work to fit. Re-measure when
the environment changes.

## 1. Measure first (read-only commands)

```bash
free -h            # total/available RAM (available = usable without swap)
nproc              # logical cores the compute can use
df -h .            # disk space for data, results, model artifacts
nvidia-smi --query-gpu=name,memory.total --format=csv 2>/dev/null || true  # GPU, if any
(env | grep -iE 'proxy|display' || true)  # optional: know the shell context
```

Also record, from your own harness: context budget in tokens (how much
text you can hold at once), whether you can run shell commands, whether
you can use tools in parallel, and any per-response length limits.

GPU: record it if present (`nvidia-smi`). FreqAI's tree models (LightGBM,
XGBoost, sklearn) run on CPU and need no GPU. The torch models (PyTorch MLP /
Transformer, ReinforcementLearner) need the `.[freqai_rl]` extras, installed
only with user approval — a small GPU (6 GB) is not a reason to install them.

## 2. Context discipline (any context size)

- Read by phase (see the reading map in `SKILL.md`). Do not load every
  reference file at intake.
- Search before loading: `grep -n` a term, then read the surrounding lines.
- Large JSON/logs: slice with `python3 -c`/`jq` to the fields you need
  (score, gates, flags, totals). Never paste a whole backtest result into
  context to find one number.
- Scripts in this skill: read the header docstring + `--help` first; open
  full source only to debug a failure.

## 3. Speed discipline

- Estimate generation/compute speed from the first few exchanges; record
  it. A slow runtime changes optimal batch sizes (fewer, larger tool
  calls; less verbose thinking on routine steps).
- If your harness supports reasoning effort levels, use low effort for
  routine steps (write file, run command, read output) and higher effort
  only for judgment steps (thesis design, falsification readout, score
  explanation). If it does not, keep prompts short and structural.
- Long outputs are a cost center: prefer summaries and file references
  over quoting whole logs back.

## 4. Compute budgeting (backtests, hyperopt, sieve)

Skipping measurement here is how a weekend job starts by accident.

1. Time one short backtest on a small timerange; extrapolate linearly.
2. Sieve: run `sieve.py --dry-run` first — it prints the combination count
   without running. Multiply by your per-backtest estimate. Start with a
   capped rung (`--max-combos`) and expand only after seeing the time.
3. Walk-forward: count windows (`--dry-run` plans windows + benchmark).
   Cap with `--max-windows` on the first pass.
4. Hyperopt: fix epochs deliberately (`-e`), log every epoch as trials.
5. **Ask the user before any run estimated over ~30 minutes** (skill
   rule 18). State the estimate and the cap you propose.
6. Co-residency: if something else is using CPU/RAM (another server, a
   previous backtest), leave it headroom — fewer parallel jobs (`-j`),
   lower thread counts via standard env vars (`OMP_NUM_THREADS`), and
   re-check `free -h` before launching. Never let the machine swap to
   finish a screening run; reduce the rung instead.

## 5. Shell and tool recovery

- Prefer `.venv/bin/freqtrade` and `.venv/bin/python` in this repo; bare
  `freqtrade` may not be on PATH.
- On any flag/argument error: run `<cmd> --help`, fix the command, retry
  once. Never invent flags or guess subcommand names.
- Run `lint.py` before the first backtest of every new config/strategy
  pair, and again after any config change. Lint errors stop the run;
  warnings are read, not blindly "fixed" (see toolbox traps).
- If a capability check fails (toolbox §0), stop and say so.

## 6. Memory/disk etiquette

- Keep downloads and generated results inside the lab layout
  (`user_data/strategy_lab/<name>/`, `user_data/backtest_results/` via
  `--backtest-directory`). Do not scatter large files in the repo root.
- Before any large download, check `df -h` and state the expected size.
- Re-running a completed download/setup should resume, not restart;
  if it does not, say so before deleting anything.
