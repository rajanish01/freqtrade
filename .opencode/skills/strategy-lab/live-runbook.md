# Live runbook — the real-money path (Phase 6)

Live is the only place the framework touches real money. Three rules above all:
**the user says yes first, every time; one change at a time; any breach stops
and asks.** Nothing in this file may be auto-executed by an agent.

## 0. Entry conditions (all must be true before Step 1)

- Paper-stage pass recorded: `score.py --stage paper` >= 85 with all gates pass
  (see `dryrun-review.md` Step 5), from `dryrun_collect.py` numbers.
- The locked newest window was used once and passed (or the thesis was
  paper-passed under its declared plan — the journal says which).
- `decisions.json` has the thesis at `paper` or better on `skill/strategy-lab`,
  merged per hard rule 5. `develop` gets this merge only now.
- The user has explicitly approved live. Recorded: date, stake size, leverage,
  max open trades, drawdown kill-switch level.

## 1. Build the live config (dry-run first, always)

```bash
cp user_data/configs/<name>.dryrun.json user_data/configs/<name>.live.json
```

Then edit the copy:
- `"dry_run": false`, delete `dry_run_wallet`
- keep `pair_whitelist` sorted and identical to the tested config
- keep `stake_amount` bounded (never `"unlimited"`), `max_open_trades` finite
- `margin_mode`, `unfilledtimeout`, `order_types` identical to the tested config
- **no API keys in the file.** Keys live in environment variables on the host:
  `FREQTRADE__EXCHANGE__KEY` and `FREQTRADE__EXCHANGE__SECRET` (plus any
  password/uid extras your exchange needs — see `docs/configuration.md` in the
  repo).

Gate it:

```bash
.venv/bin/python .opencode/skills/strategy-lab/lint.py \
  --config user_data/configs/<name>.live.json --live --detail 5m
```

0 errors required. The `live.approval` warning stays until the journal records
the user's yes.

## 2. Start (local default; cloud only with approval)

Local:

```bash
.venv/bin/freqtrade trade -c user_data/configs/<name>.live.json --strategy <Name>
.venv/bin/freqtrade webserver -c user_data/configs/<name>.live.json   # REST/FreqUI
```

Cloud (Railway): use the read-only MCP tools first (`railway_whoami`,
`railway_list_projects`, ...). `deploy`, `create_*`, `update_*`,
`set_variables` (that is where keys go) and `scale_service` all need the user's
explicit approval. If no project is linked, say so and stop.

## 3. First week — daily checks (10 minutes)

```bash
.venv/bin/python .opencode/skills/strategy-lab/dryrun_collect.py \
  --lab user_data/strategy_lab/<name> --base-url http://127.0.0.1:8080 \
  --username $FT_USERNAME --password $FT_PASSWORD --backtest <final-backtest.json>
```

Compare with the paper run: same entry/exit tags, similar trade pace, fills
without long timeouts, no new bot errors, no data gaps. Record the summary in
the journal's dry-run table. If the live behavior diverges from paper in kind
(not degree), stop and ask — do not "wait and see".

## 4. Ongoing — weekly review

- `status.py --lab ...` — phase, trials, gates still intact.
- `dryrun_collect.py` + `score.py --stage live` on the latest backtest.
- Any absolute stop (lookahead, holdout peek) or a drawdown past the
  pre-registered kill-switch level: **stop the bot and ask the user.** Any
  force-sell, position close, or restart needs the user's yes too — agents do
  not mutate a live book on their own.
- Exchange outage or bot crash: note the gap; restart only with the user's
  yes. A restart is a change; record it.

## 5. Scaling (only after 4+ stable weeks)

- Stake changes are their own "node" in the journal: one change, one week of
  observation.
- Leverage stays 1x unless a new thesis-level justification exists; 2x needs
  strong stable evidence, above 2x needs the user first (hard rule 13).
- Profit taking out of the wallet is a user decision, never automatic.

## 6. When the edge dies

A decaying live result is evidence for a **new thesis ID**, not a reason to
reopen or re-tune this one (kill-protocol: no resurrection). Shelve, write the
verdict, merge `strategy/strategy-<name>` back into `skill/strategy-lab`, and
start Phase 0 for the next idea.