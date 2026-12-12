# Changelog — strategy-lab

The skill version is frozen during a strategy run and recorded in every scorecard and verdict. Changes happen only after a verdict, one change per version, tested against archived artifacts.

## 2.5.0 — 2026-12-12

Trigger: the funding-carry-v2 run (thesis-20261212, kill/failed_validation).
Its retro found that `run_node.py` ran lookahead-analysis and recursive-analysis
but did not record their outcomes in `discipline.json`, so a passing node still
scored `process=fail` until the agent hand-edited the file — that lag produced
a bogus 0.0/kill(invalid) node mid-run. One change: `run_node.py` now
auto-records its own discipline evidence (lookahead/recursive pass, with the
log verdict and node/timerange) before scoring, only upgrading False -> True.
The same run exposed two intake traps for wider universes, documented in
`freqtrade-toolbox.md`: sieve.py injects declared space values into the strategy
parameters (declare `[1, 2]` / `[false, true]`, not prose labels), and
informative-pair merge byproducts (`fund_*`/`date_*`) make the compared column
set non-deterministic and crash lookahead when a pair's data does not cover the
loaded range (drop the byproducts in `populate_indicators`).

## 2.4.0 — 2026-12-12

Trigger: user-directed review after three shelved/killed theses (2026-12-12).
The skill filters false positives well but has never produced a paper-stage
run, and the closest survivor (CrossFundingCarry s003: +17.94% validation,
114 trades, PF 1.17, funding *rebate* +15.74) was blocked by framework-vs-
reality mismatches. The user approved an operability bundle (precedent: the
2.2.0 bundle) plus the benchmark-family scoring change and a strict branch
policy.

### Changed — scoring (SCORING_VERSION 2.0.0 -> 2.1.0)
- `thesis.json` gains `benchmark_family` (`directional` default /
  `market_neutral`), passed to `score.py` via `--benchmark-family` (also read
  from `benchmark.json`). `market_neutral` theses (dollar-neutral books) pass
  the benchmark gate on return > 0 (beats cash) **and** Calmar >= BTC Calmar;
  the absolute-return leg is dropped because a neutral book cannot beat BTC in
  a bull year. `directional` is unchanged; every archived replay is
  byte-identical (selfcheck proves it). Evidence: crossfundingcarry s003 was
  benchmark-weak on 17.9% vs BTC 39.2% while its Calmar 1.35 beat BTC 1.13.
- Correlation gate threshold stays 0.80. `walkforward.py` writes
  `correlation_pairs` + `correlation_threshold` and `score.py` shows pair-count
  context: 5 liquid majors are structurally ~0.8, so the honest fix is a wider
  declared pair set, not a lower bar.

### Changed — strict branch policy (SKILL.md hard rule 5)
- Every strategy forks from `skill/strategy-lab` onto `strategy/strategy-<name>`
  (never from `develop`, never from another strategy branch), merges back into
  `skill/strategy-lab` when the thesis concludes, and only reaches `develop`
  after a paper-stage pass. `run_node.py` and `status.py` refuse to run on a
  wrong branch. Phase 5/Phase 7 and kill-protocol/dryrun-review/tree-search
  carry the same rule; the journal template records the fork.

### Added — executable loop (the agentic loop in scripts)
- `run_node.py`: one command per node — lint, canonical backtest (fees,
  protections, detail, note, export trades), lookahead-analysis (absolute stop
  on failure), recursive-analysis when the strategy file changed, score.py,
  trial_log.py, `tree/nodes/<id>.json`, `state.json`. Defaults (strategy,
  config, detail, fee, windows, benchmark family) come from `thesis.json`.
- `status.py`: one-screen lab state for any session — phase, branch, trials,
  tree pattern, open gates, missing data, next 1-3 actions.
- `selfcheck.py`: the acceptance suite — compile, CLI smoke, template lint,
  archived replays (FundingFade n003 = 11.6; crossfundingcarry s003 = 9.0 with
  benchmark weak->pass under market_neutral), sieve dry-run, ledger
  consistency (a lab verdict missing from `decisions.json` fails), reference
  and version checks.
- `dryrun_collect.py`: reads the bot's REST API, saves raw dumps, generates
  `summary.json` (fill rate, unfilled rate, profit-match, errors, loop lag).
  Unmeasurable fields stay `null` — never guessed. Detects the
  `{"status": "not_running"}` response as unreachable.
- `hyperopt_apply.py`: bakes a hyperopt winner (`--params` JSON or
  `--hyperopt-filename`) into `<Name>H<node>.py` (sieve's parameter injection),
  then runs the full node pipeline and prints the epochs trial-log command.

### Added — paper/live path
- `live-runbook.md`: the Phase 6 runbook that SKILL.md referenced but never
  had — `.live.json` config, `lint.py --live`, env-var keys only, recorded user
  approval, first-week checks, weekly review, drawdown kill-switch, scaling
  rules, kill protocol on decay.
- `lint.py --live`: live-config mode (`.live.json` naming, `dry_run: false`,
  no `dry_run_wallet`, no secrets, bounded stake/leverage, approval reminder).
- `lint.py --thesis` window checks: locked window starts at/after intake and
  spans >= 60 days; declared windows must be covered by the data on disk
  (feather range check, pandas optional) — the check that would have caught the
  5m-detail gap (2025-12-30) under fundingfade's 2025-12-31 validation window.
- `dryrun-review.md`: Railway is the configured host (user decision); local is
  the documented fallback; Step 2 is `dryrun_collect.py`; a paper-stage pass is
  the event that merges into `develop`.
- `runtime-profile.md`: GPU measurement; FreqAI tree models need no GPU.
- lessons.md: +lesson 16 (strict branching: one fork point, merge back,
  develop only on a paper pass).

### Fixed
- `decisions.json` on this branch was missing the CrossFundingCarry verdict
  (it lived only on `strategy/strategy-crossfundingcarry` while its journal
  claimed "appended"). Repaired from the byte-identical branch copy, with a
  `ledger_note`; `selfcheck.py` now fails if this recurs.
- `sieve.py --dry-run` no longer requires `--out` (manifest printing works
  without writing falsification.json).
- `run_node.py` hardening, from the end-to-end scratch run: it creates the
  `--backtest-directory` before running (freqtrade 2026.11 silently writes
  `<dirname>-<ts>.zip` into the parent otherwise), refuses a detail timeframe
  that is not smaller than the strategy timeframe, and seeds `trials.json` from
  the template when a lab skipped intake bookkeeping. `score.py` treats a
  missing trials file as an empty ledger instead of crashing.

### Acceptance test
- `selfcheck.py` exits 0: compile, CLI smoke, template lint (0 errors),
  FundingFade n003 replay = 11.6, crossfundingcarry s003 replay = 9.0 with
  benchmark gate `weak` (directional) and `pass` (market_neutral), sieve
  dry-run prints a manifest, ledger consistent, references resolve, VERSION has
  a CHANGELOG entry.
- Replay of the archived directional scorecards is unchanged, proving the
  scoring change is opt-in per thesis and does not rewrite history.

## 2.3.0 — 2026-12-12

Trigger: user request (2026-12-12) — before building a new strategy, agents
must research successful algo-trading patterns deeply over the internet,
study existing strategies and their run history for anti-patterns, and keep
improving against those anti-patterns while building. No scoring changes;
`SCORING_VERSION` stays 2.0.0.

### Changed
- `SKILL.md`: new **Phase 0.5 — Research the pattern deeply** (web research
  with ≥3 independent sources incl. ≥1 primary, mechanism/costs/failure
  modes extraction, adaptation map, build/adapt/shelve decision, ban on
  invented citations; offline runtimes must declare offline-limited
  research). Phase 0 now requires studying prior runs
  (`decisions.json` + each lab journal/verdict/falsification + existing
  strategies) and recording anti-patterns in the journal before building;
  thesis freeze deferred until after research. Reading map gains the
  Phase 0.5 row; artifacts layout gains `research.md`.
- `templates/research.md` (new): source table with type hierarchy, pattern
  mechanism, reported-results caveats, prior-run anti-pattern table,
  adaptation mapping, first falsifiable prediction, build decision.
- `templates/journal.md`: Prior runs (anti-patterns) and Research summary
  sections before pre-registration.
- `tree-search.md`: anti-pattern recheck before growing a branch; new
  failure modes recorded for retro instead of normalized.
- `freqtrade-toolbox.md`: new §11 online-research source hierarchy and
  anti-fabrication rule.
- `lessons.md`: +lesson 15 (research before building; study prior runs).

### Acceptance test
- Skill scripts compile; template lint still 0 errors; `score.py` replay of
  archived FundingFade n003 still 11.6 under skill version 2.3.0 (scoring
  unchanged); all new cross-references (`templates/research.md`, Phase 0.5,
  toolbox §11) resolve to files/sections that exist.
- Every prior lab directory inventoried at intake (`crossfundingcarry`,
  `crossfundingcarry_v2`, `dualmomentum`, `fundingfade`, each with
  journal/falsification/verdict) — the Phase 0 study step names real,
  existing artifacts.

## 2.2.0 — 2026-12-12

Trigger: user-requested thorough skill review (2026-12-12) for autonomous
agent use across agent types and machines (local or hosted). The user
approved bundling this reference/operability pass into one version instead
of the usual one-change sequence. **No scoring thresholds, weights, gates,
or decision logic changed** — `score.py`/`sieve.py` scoring behavior is
untouched; `SCORING_VERSION` stays 2.0.0.

### Changed
- `lint.py`: config protections are now an **error with correct fix** (move to strategy `protections` property) instead of the stale "add protections block to config" warning that broke backtests on current freqtrade; MaxDrawdown check moved to the strategy property; `can_short` warning now tells agents to set it only when the thesis declares a short side.
- Templates: pair whitelist sorted (template previously violated its own pair-order rule); config `stoploss`/`minimal_roi` now equal the strategy values; example strategy is long+short futures with mirrored tagged signals; new `templates/discipline.json` (all keys `score.py` reads, plus `*_evidence` fields); new `templates/patterns.md` (short side, funding-rate merge, higher-timeframe regime filter, dynamic callbacks, pair order); thesis template gains `windows_note` (declare fresh windows; locked must start at/after intake); journal gains a Runtime profile line.
- `SKILL.md`: phase reading map (load references by phase, context discipline); Phase 0 records a runtime profile; Phase 1 protections wording corrected; Phase 2 and cheat-sheet commands canonicalized to `.venv/bin/freqtrade` with `--export trades`, `--backtest-directory`, `--breakdown` (and `--detail`/`--fee` for walkforward) matching the toolbox; Phase 4 outcome mapping now matches `scoring.md` exactly (benchmark-fail on validation = hold/blocked, not kill); Phase 5 allows local paper trading; committed-knowledge list updated.
- `freqtrade-toolbox.md`: §7 traps gain PATH, config-protections rejection, and Binance ticker-pricing entries (promoted from the 2.1.0 changelog lesson); new §9 in-repo reference index; new §10 compute budgeting.
- `dryrun-review.md`: local dry-run path is now Step 0 (preferred when the bot runs on this machine); Railway demoted to optional-if-linked.
- `scoring.md`: discipline section requires evidence artifacts per true value; new References section (Deflated Sharpe citation, expectancy UCB definition, Calmar/profit-factor definitions). No rule changes.
- `kill-protocol.md`: UCB defined inline with pointer to `scoring.md`.
- `tree-search.md`: compute budgeting before growing (estimate, cap first rung, ask before long runs, co-residency headroom).
- `lessons.md`: +2 lessons (template/lint must track installed freqtrade; adapt to measured runtime).
- New `references/runtime-profile.md`: agent- and model-agnostic adaptation — measure RAM/cores/disk/context, staged reading, speed/effort discipline in generic terms, compute estimation and caps, shell recovery, disk etiquette. No vendor or model specifics.

### Evidence
- Review of v2.1.0 on 2026-12-12: `lint.py` run against the shipped templates produced 1 error + 6 warnings including the harmful config-protections fix text and the template's own unsorted pair list; `grep` confirmed no script writes `discipline.json` and no discipline template existed; `which freqtrade` fails in this repo (bare commands in SKILL.md Phase 2 would not run); no Railway config exists in the repo while `dryrun-review.md` Step 1 required it.

### Acceptance test
- `lint.py` on a template-derived copy (`<name>.dryrun.json` + template strategy): 0 errors; protections reported strategy-owned with MaxDrawdown present; pair order passes; remaining warnings are data-availability only.
- All skill python compiles (`py_compile`); template strategy syntax-checks.
- `score.py` replay of the archived FundingFade n003 result reproduces score 11.6 (scoring unchanged).
- `sieve.py --dry-run` on an archived thesis prints its manifest without running backtests.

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
