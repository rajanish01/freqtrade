# Dry-run review — what to do when the user asks

The user calls the skill. We do not run in the background. We give a short, honest summary.

## Step 0 — Local bot (use first when the bot runs on this machine)

If the dry-run bot runs locally (the usual case for this lab), skip the
cloud entirely:

```bash
.venv/bin/freqtrade trade -c user_data/configs/<name>.dryrun.json --strategy <Name>
.venv/bin/freqtrade webserver -c user_data/configs/<name>.dryrun.json   # REST/FreqUI if enabled
```

Then read the same REST endpoints from Step 2 on localhost (default
`http://127.0.0.1:8080` when `api_server` is enabled in the config;
template config ships it disabled — enable with a non-placeholder
username/password/token first, never commit real credentials).
Continue at Step 2. Only use Step 1 (Railway) when the user actually
runs the bot on Railway and has linked the project.

## Step 1 — Check the cloud connection (read-only, Railway only if linked)

Use Railway MCP through `execute` with `tools["railway"]`. Start with:
- `railway_whoami`
- `railway_list_projects`
- `railway_list_services` (needs a project; if none is linked, say so and stop)
- `railway_environment_status`
- `railway_service_metrics`
- `railway_get_logs`

If there is no project yet, say: "No Railway project is linked. We will link it when the dry run is ready." Do not call `railway_link_*`, `deploy`, `create_*`, `update_*`, `remove_*`, `set_variables` or `scale_service` without asking.

## Step 2 — Get the bot's own numbers

If the bot's REST API is enabled, read these endpoints (via `freqtrade-client` or HTTP):
- `/ping` — is it alive?
- `/health` — did the last loop run?
- `/status` — open trades
- `/profit` — closed profit
- `/trades` — trade history
- `/entries`, `/exits`, `/mix_tags` — which signals win or lose
- `/daily`, `/weekly`, `/monthly`
- `/logs` — errors
- `/whitelist`, `/blacklist`
- `/balance`

Save raw JSON into `user_data/strategy_lab/<name>/dryrun/<date>/`. Never print secrets.

## Step 3 — Compare with the backtest

Check these questions:
1. Are we getting the expected number of trades? Too few means signals or data are wrong.
2. Are entry and exit reasons the same as in the backtest?
3. Did orders fill? Count cancelled and timed-out orders.
4. Did prices match the signal candle? Big gaps mean slippage or slow processing.
5. Are there bot errors, data gaps, or loop delays?
6. Is profit near the backtest expectation? A gap is normal at first, but a huge gap is a red flag.
7. If FreqAI is on: did retraining succeed, how old is the model, and are predictions drifting?

## Step 4 — Write the summary

Create `user_data/strategy_lab/<name>/dryrun/<date>/summary.md` with:
- **What happened** — trades, profit, open positions (plain words)
- **What is working** — short list
- **Issues** — tag each as DATA, EXEC, LOGIC, RISK, HEALTH, FREQAI or OPS
- **Backtest vs paper** — one short comparison
- **Next step** — exactly one action

Then build `summary.json` with these keys so `score.py` can read it:

```json
{
  "days_running": 0,
  "closed_trades": 0,
  "fill_rate": null,
  "slippage_pct": null,
  "timeout_rate": null,
  "profit_match_ratio": null,
  "uptime_pct": null,
  "error_count": null,
  "loop_lag_ok": null,
  "data_gaps": null,
  "issues": []
}
```

Use `null` when not measured. Never guess a number.

## Step 5 — Apply the promotion gate

Do not call the strategy ready until **both** are true:
- at least 7–14 days running, and
- at least 30–50 closed trades.

If the strategy trades rarely, wait longer. Calendar days alone do not prove anything.

Then re-run:

```bash
.venv/bin/python .opencode/skills/strategy-lab/score.py \
  --backtest <latest-backtest.json> \
  --dataset validation \
  --stage paper \
  --dryrun user_data/strategy_lab/<name>/dryrun/<date>/summary.json \
  --stability user_data/strategy_lab/<name>/stability.json \
  --benchmark user_data/strategy_lab/<name>/benchmark.json \
  --trials-file user_data/strategy_lab/<name>/trials.json \
  --discipline user_data/strategy_lab/<name>/discipline.json \
  --tree user_data/strategy_lab/<name>/tree/nodes \
  --out user_data/strategy_lab/<name>/scorecards/paper-review.json
```

Report measured score, potential score, flags, and pattern. If it is 85+ and the flags are clean, ask the user before any live step. The user always decides.

If the locked newest data was already used and failed, do not use it again. Shelve the strategy for this window.
