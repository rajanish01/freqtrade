# Changelog — strategy-lab

The skill version is frozen during a strategy run and recorded in every scorecard and verdict. Changes happen only after a verdict, one change per version, tested against archived artifacts.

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
