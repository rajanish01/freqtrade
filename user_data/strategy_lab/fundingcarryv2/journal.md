# Strategy journal — FundingCarryV2

Plain diary. One line per idea, one section per tree node. Never delete old entries, including failed branches.

- **Thesis ID:** `thesis-20261212-funding-carry-v2`
- **Skill version at intake:** 2.4.0
- **Status:** research
- **Branch:** `strategy/strategy-funding-carry-v2` — forked from `skill/strategy-lab` (hard rule 5; merge back at the verdict; `develop` only on a paper-stage pass)

## Idea

- **What we are trying:** Hold the lowest-funding liquid perps long and the highest-funding ones short, equal notional, rebalanced weekly, collecting cross-sectional funding dispersion without betting on market direction.
- **Why we think it might work:** Funding is a persistent cross-sectional payoff in perp futures: crowded longs pay crowded shorts, and the dispersion of funding across simultaneously-listed pairs is wide enough that the top-vs-bottom spread can exceed trading costs. The direct 5-pair ancestor (thesis-20261210-cross-funding-carry) passed falsification at 2.5% stress costs and validation (+17.94% on 114 trades, Calmar 1.35 vs BTC 1.13, +15.74 USDT funding rebate), i.e. the mechanism survived contact; what killed it was correlation 0.814 on five structurally-similar majors and a directional benchmark that a dollar-neutral book cannot beat in a bull year. A wider declared universe (14 pairs) is the materially new evidence this thesis tests.
- **Coins:** ADA, APT, ARB, AVAX, BNB, BTC, DOT, ETH, FIL, LINK, LTC, NEAR, SOL, XRP (all /USDT:USDT perps)
- **Timeframe:** 1h strategy, 5m detail
- **Market:** Binance futures, isolated, 1x per leg, shorting allowed
- **Risk limit:** leverage 1, stake 200 USDT/leg, max 4 open trades (2 longs + 2 shorts), stoploss -15% per leg (carry legs are not stop-loss-driven; the stop is a tail backstop only)
- **Locked newest window:** 2027-01-01 .. 2027-04-01 (starts after intake by design — template rule + v2.4.0 lint; the data does not exist on disk yet and will be downloaded immediately before the single-use locked test, never before)
- **Declared space:** `thesis.json` — funding_lookback_days [3,7,14] x selection [1-vs-1, 2-vs-2] x stake_weighting [equal, inverse_vol] = 12 combinations; weekly rebalance Monday 00:00 UTC; 0.1% base fee, 2x stress fee, funding on, 0.05% slippage. Written before any result.
- **Benchmark family:** market_neutral (from `thesis.json`; dollar-neutral book — judged on return > cash and Calmar >= BTC Calmar, not on BTC absolute return; see scoring.md). Declared before any result.
- **Runtime profile:** 12 cores / 30 GB RAM / 6 GB GPU (RTX 2060, unused by this thesis) / 862 GB disk free (see `references/runtime-profile.md`). Compute caps for this run: one `run_node.py` node per change (no ad-hoc freqtrade flags), hyperopt epochs capped at 25 per node, and the funding-rate / mark / 5m data cached on disk so nodes run offline.

## Prior runs — anti-patterns to avoid (Phase 0)

Read `decisions.json` and each prior thesis journal/verdict/falsification before building. One row per relevant failure; evidence = file path.

| Prior thesis | Verdict | Anti-pattern (what failed and why) | Evidence | How this thesis avoids it |
|---|---|---|---|---|
| RegimeTrend | kill (failed validation) | Directional trend research result decayed out of sample: +15.9% research → -21.6% validation, and lost to BTC buy-and-hold. DSR collapsed to 0.0075 after 35 trials (snooping), funding ate ~half of net profit, only 2/4 pairs positive. | `.opencode/skills/strategy-lab/decisions.json` entry 1; `references/regimetrend-case-study.md` | Pre-register nodes, expected return/DD and the pass rule BEFORE opening validation (journal section below). Cap recorded trials per phase so DSR stays interpretable; report funding separately, never inside net profit alone; require per-pair and per-window positivity in the kill criteria (60% each). |
| FundingFade | shelve (insufficient evidence) | Falsification found 0/12 survivors on the declared universe at stress costs; the only attractive node sat OUTSIDE the declared universe on a 3-pair subset with SOL/short concentration, and the funding ablation showed the entire edge was that one concentrated funding bet. | `user_data/strategy_lab/fundingfade/falsification.json`; `decisions.json` entry 2 | The 14-pair universe is declared up front and every node runs on the full declared list; no off-universe subset node is allowed to count as evidence. The mechanism (cross-sectional funding carry) is diversified by construction, not concentrated in one pair. |
| DualMomentum | shelve (insufficient evidence) | Best branches traded only 45 times with p = 0.177 (not significant) over 42 trials; selection and stability gates stayed weak; 3/7 walk-forward windows positive; the attractive branches were all below BTC in a bull year. | `user_data/strategy_lab/dualmomentum/scorecards/n004.json`; `decisions.json` entry 3 | Kill criteria demand >= 50 trades per node and the falsification sieve covers the whole 12-combination space at stress costs before any validation. Market-neutral benchmark family means BTC's bull-year absolute return cannot bully a dollar-neutral book. |
| CrossFundingCarry (ancestor) | shelve (insufficient evidence) | Validation passed (+17.94%) but promotion was blocked on three gates: pair correlation 0.814 > 0.80 with only 5 majors, benchmark weak vs BTC +39.2%, selection weak after 47 trials. The locked 2026 window was never opened — the thesis ran out of runway. | `user_data/strategy_lab/crossfundingcarry/falsification.json`, `validation/results/`, `scorecards/s003.validation.stability.json`, `stability-s003.json`; `decisions.json` entry 4 | Wider universe (14 pairs, incl. alts with different funding regimes) directly targets the correlation blocker. Fresh windows including a locked window that WILL be opened. The 2.4.0 benchmark-family change gives dollar-neutral books the right yardstick. |

Existing lab strategies skimmed for worked patterns: `user_data/strategies/CrossFundingCarryS003.py` (base construction: 1-vs-1 pair selection, weekly rebalance, funding-sorted ranking — reused here with a wider rank universe and a declared weighting branch).

## Research (Phase 0.5)

Full record: `research.md` (sources, mechanism, reported-result caveats,
adaptation, build/adapt/shelve decision). One-line summary:

- **Pattern:** cross-sectional funding carry on Binance USD-M perps — weekly-rebalanced, dollar-neutral, long the lowest-funding pairs / short the highest-funding pairs, 1x per leg.
- **Sources:** 7 (see `research.md`): Ichikawa & Nakagawa 2026 (JSAI, peer-reviewed — PRIMARY); Vine alpha-research paper 2 (Binance 2023–2026 panel, OOS Sharpe 0.39 net — PRIMARY); Berachah pre-registered GitHub study (PRIMARY); Lau SSRN 2026 (PRIMARY); Fluxy 5-year Binance study; Clement1nes cross-venue note; arXiv 2212.06888.
- **First falsifiable prediction:** research window at base fee: ≥4/12 combinations ≥ +2%/yr net, ≥50 trades, DD ≤25%, positive funding component; 2026-H1 validation at 2x stress keeps pre-registered nodes positive. Dead if 0/12 survive base fee, or profit is directional rather than carry.

## Pre-registration (before validation)

Filled 2026-12-12, BEFORE any validation run. No edits after the runs start.

- **Nodes to validate:** n001 (3d lookback, inverse-vol stakes, 1-vs-1) and
  n002 (3d lookback, equal stakes, 1-vs-1) — the two nodes of the live corner
  the falsification found (3d positive at stress costs; 7d/14d negative).
- **Expected return:** research-window base-fee rates were +102.9% (n001) and
  +75.5% (n002) over 5 years (~+15%/yr and ~+12%/yr). Expect **+3% to +8%**
  net over the 6-month validation window (2026-H1), i.e. below the research
  rate: the research sources say funding levels compressed hard in 2025-2026
  (Binance BTC ~2.8%/yr in 2026 vs 11.9% in 2024) and Feb-Apr 2026 ran three
  straight negative-funding months, so a haircut is expected.
- **Expected max drawdown:** 8–14% (research 5-year DDs were 14.6% and 10.6%;
  a 6-month slice should be smaller).
- **Minimum trades:** 50 (declared kill criterion; expect ~50–55, 2 legs/week).
- **Pass rule:** net positive after costs (0.1% base) with funding rebate
  positive or neutral, expectancy > 0 and PF >= 1, and the benchmark gate pass
  under the market_neutral family (return > 0 and Calmar >= BTC Calmar on the
  same window). Correlation was already shown < 0.80 on research data.
- **Shelve rule (dead):** negative net return on validation (kill per
  scoring.md, certainty failed_validation), OR the funding component strongly
  negative (the carry mechanism absent in the 2026 regime — the thesis's core
  claim would be falsified out of sample), OR max drawdown > 25%.
- **Date:** 2026-12-12.
- **Usage:** each node runs exactly once on 2026-01-01..2026-06-30. No tuning,
  no extra variants. After validation, the single-use locked window
  (2027-Q1, data to be downloaded immediately before the run) is opened only
  by the final survivor.

## Tree nodes

### Intake smoke test (2026-12-12, not a tree node)

Sanity check before the root node, on 1h data only, Q1 2024, base fee 0.1%:
26 trades in the quarter, +5.6% (56.0 USDT), 61.5% win rate, exact 6d5h average
duration (weekly cycle), max DD 8.1%. Entry tags confirm both sides fire
(9 `low_funding_long` / 9 `high_funding_short` in Jan-Feb; exits almost all
`weekly_rebalance`). This validates the construction (both legs, weekly cycle,
NaN-safe ranking among live peers) — it is not evidence for or against the
thesis and is not scored.

### n001 — first attempt (INVALID — tooling crash, superseded)

- **One change:** root baseline (14-pair universe, 3d lookback, 1-vs-1, inverse-vol, weekly, 1x).
- **Result:** backtest ran (132s, Sharpe 0.039) but `run_node.py` stopped on an
  ABSOLUTE STOP: lookahead-analysis exited non-zero.
- **Root cause — NOT a data leak.** freqtrade's lookahead comparison crashed
  with `ValueError: Can only compare identically-labeled (both index and
  columns) DataFrame objects`. The funding merge byproducts (`fund_<base>`,
  `date_<base>`) only exist for pairs whose funding data covers the loaded
  range. In the full 2021-2025 run all 14 pairs have funding (APT from
  2022-10, ARB from 2023-03); in the truncated per-trade run for an early-2021
  trade, APT/ARB contribute nothing, so their byproduct columns never appear.
  The 5-pair ancestor never hit this because all five shared one era.
  Debug output confirmed the exact mismatch (only in full: date_apt, date_arb,
  fund_apt, fund_arb).
- **Fix (construction, not a signal change):** drop the byproducts at the end
  of `populate_indicators`, so the compared dataframe has a deterministic
  column set in every run. Verified: the 2021 window that crashed before now
  runs to completion (exit 0, no crash); full-window re-run in progress.
- **What failed / what worked:** the failure was a tooling trap the wider
  universe exposed, not the thesis. Nothing about the signals changed.
- **Skill note:** to be added to `freqtrade-toolbox.md` in the retro (skill is
  frozen during a run — rule 2).

### n001/n002 bookkeeping episode (same baseline, three backtests)

- **n002 (auto-id):** after the fix, `run_node --force` (without `--node`) advanced
  the auto id to n002 instead of overwriting n001, and re-ran the baseline:
  backtest 133s, lookahead PASS. But the scorecard still came out
  0.0/kill(invalid) because the process gates read `discipline.json`, where
  `lookahead_check`/`recursive_check` were still false — my bookkeeping lagged
  the run, not a tooling defect. n002's node/scorecard were removed from the
  tree (duplicate root); the logs and result zip remain as evidence.
- **Evidence collected properly:** recursive-analysis on the full research
  window (`recursive-n002.log`, startup 199/499/999): no lookahead bias on
  indicators. Full-window lookahead (`lookahead-n001.log`): no bias detected,
  20 signals, 0 biased.
- **`discipline.json` updated** (lookahead + recursive now true with evidence
  paths) before the final root-node re-run, so the gates reflect the collected
  evidence.
- **Final state:** the root baseline is recorded once as n001 (re-run as
  `--node n001 --force --recursive` below). The trials ledger keeps the honest
  count of backtests (the two invalid attempts are annotated).

### n001 — parent: root — 2026-12-12 (ROOT BASELINE)

- **One change:** the declared root construction (not a branch): 14-pair
  universe, 3d funding lookback, 1-vs-1 selection, inverse-vol stakes, weekly
  Monday rebalance, 1x isolated, 0.1% base fee, 5m detail.
- **Why this branch:** it is the configuration of the only prior positive run
  of this idea (ancestor s003), so the root starts from evidence.
- **Data used:** research (2021-01-01..2025-12-31), never-opened window.
- **Result:** `backtests/backtest-result-2026-12-11_23-19-14.zip`
- **Score:** 8.2/100 (research 10.2, potential 38.2) — band "weak or unmeasured".
- **Headline numbers (5 years, 420 trades):** +102.9% total return on the
  1,000 USDT wallet, max DD 14.6%, profit factor 1.21, **funding rebate
  +184.53 USDT** (the carry collection is real and positive), daily Sharpe
  0.039, Calmar 7.38.
- **Gates:** lookahead pass, recursive pass, holdout pass, funding pass,
  execution pass; selection weak (DSR 0.916 vs 0.95 bar), benchmark
  unmeasured (no benchmark.json yet), stability weak (windows/pairs/fee2x/corr
  unmeasured), process fail → preregistration is legitimately not filled yet
  (it is filled only before validation) — my discipline.json records explain
  each.
- **Pattern:** insufficient (single node).
- **Decision:** grow (recovery) — but the protocol puts the falsification
  sieve BEFORE growing: the declared space must be screened at stress costs
  first (kill-protocol). Sieve running.
- **What worked:** both legs trade every week; the funding component is a
  large positive rebate, exactly the thesis mechanism.
- **What failed:** almost nothing yet — the score is low because half the
  gates are unmeasured, not because the return is bad.
- **Next single change:** none until falsification; the sieve decides kill vs
  branch.

### n002 — parent: n001 — 2026-12-12 (PLATEAU NODE)

- **One change:** stake weighting inverse_vol -> equal.
- **Why this branch:** the falsification found both weightings positive at the
  3d lookback; equal stakes halved the stressed drawdown (16.3% vs 21.8%).
- **Data used:** research (2021-01-01..2025-12-31).
- **Result:** `backtests/backtest-result-2026-12-12_00-28-27.zip`
- **Score:** 11.0/100 (research 13.8, potential 31.0) — same as n001: a
  two-node plateau at the same score, identical gate set.
- **Numbers:** +75.5% over 5 years, DD 10.6%, 420 trades, PF 1.220, funding
  rebate +135.4 USDT.
- **Gates:** lookahead/recursive/holdout/benchmark/funding/execution pass;
  selection weak (DSR), stability weak (pairs 50%), process fail (pre-registration
  not yet filled at that time — now filled).
- **Flags:** selection_weak, pair_concentration, paper_unmeasured.
- **Pattern:** plateau, 2 nodes, best 11.0.
- **Decision:** the tree-search engine says "grow"; the protocol's phase order
  says the declared space is exhausted (12/12 screened) and the missing
  evidence is out-of-sample — so pre-register and validate.
- **What worked:** equal stakes trade the same machinery with less risk.
- **Next single change:** none — pre-registration, then the single-use
  validation window.

### v001 — parent: n001 — 2026-12-12 (VALIDATION, single use) — FAILED

- **One change:** none — pre-registered confirmation of n001's parameters on
  the validation window 2026-01-01..2026-06-30.
- **Result:** `backtests/backtest-result-2026-12-12_00-39-58.zip`
- **Numbers:** **-30.96% return, 32.44% max drawdown, 43 trades, PF 0.461,
  funding rebate +17.41 USDT** (6 months). Benchmark same window: BTC -33.2%
  (Calmar -0.82); all 14 pairs -37% to -66%.
- **Score:** 4.0/100. Gates: selection=fail, benchmark=fail, stability=weak.
- **Decision:** kill (failed_validation) per scoring.md.
- **What failed:** the leg selection. Funding inverted for months in 2026-H1;
  "lowest funding = long" bought crowded-short falling knives, "highest funding
  = short" shorted resilient pairs. The book was short strength / long weakness.

### v002 — parent: n002 — 2026-12-12 (VALIDATION, single use) — FAILED

- **One change:** none — pre-registered confirmation of n002's parameters on
  the same validation window.
- **Result:** `backtests/backtest-result-2026-12-12_00-48-51.zip`
- **Numbers:** **-20.73% return, 21.86% max drawdown, 43 trades, PF 0.461,
  funding rebate +11.65 USDT.**
- **Score:** 4.0/100. Gates: selection=fail, benchmark=fail, stability=weak.
- **Decision:** kill (failed_validation). Both pre-registered nodes failed the
  same way: expectancy <= 0, PF < 1, below the 50-trade floor, return below
  cash. The thesis is dead in the 2026 regime.

### Falsification attempt 1 (2026-12-12, INVALID — tooling bug, re-run)

- **What happened:** the first sieve launch crashed all 12 combinations in
  ~2 minutes: `selection = IntParameter(1, 2, default='1-vs-1')` — the sieve
  injects the declared level values into the strategy parameters, and the
  thesis declared `selection`/`stake_weighting` as prose labels
  ("1-vs-1", "equal") instead of the parameters' own domains. The generated
  strategy files were unrunnable; 0/12 "survivors" was a tooling artifact,
  NOT evidence.
- **Cleanup:** the bogus falsification.json deleted; the 12 phantom trial
  entries pruned from trials.json (they produced no valid results); the
  journal keeps the record.
- **Fix:** the thesis space now declares the injectable domains
  (`selection: [1, 2]`, `inverse_vol: [false, true]`) with the labels kept in
  prose — identical 12-combination space, same intent as intake. This is a
  representation fix, not a change to the declared search space.
- **Skill note:** the label/domain mismatch is a real trap for wide-universe
  theses — retro item for `freqtrade-toolbox.md`.

## Falsification

- **Thesis space:** `thesis.json` (12 combinations; `can_short` pinned to true —
  a dollar-neutral book needs both sides)
- **Combinations tested:** 12/12, coverage complete, stress costs 0.25%/side +
  funding, full research window 2021-2025, 5 x 12-month windows planned for
  stage 2 (not reached — see below)
- **Survivors:** 0 — every combination failed at least one declared kill
  criterion
- **Best combination:** s003 (root params: 3d lookback, inverse-vol, 1-vs-1):
  +63.9% at stress costs, 420 trades, PF 1.124, max DD 21.8%, annual Sharpe
  0.46, **funding rebate +186.67 USDT**, pairs positive 50%
- **Best UCB / DSR:** UCB +0.01535, DSR 0.850
- **The space splits cleanly:** the 3-day lookback corner is positive at stress
  costs (+48.2% equal / +63.9% inverse-vol, PF 1.12-1.14) while every 7d and
  14d combination is deeply negative (-6.8% to -77.6%). The blocker for all
  twelve is the declared pairs-positive criterion (50-57% vs 60%) — a
  dollar-neutral book where 7 of 14 legs are individually negative is
  structurally normal, and the 2-vs-2 variants additionally breach the 25%
  drawdown limit (32-35%).
- **Verdict:** insufficient evidence (hold) — the best combination's UCB is
  > 0 and DSR >= 0.05, so the edge cannot be called absent. NOT a kill.
- **Certainty:** insufficient_evidence
- **Result file:** `falsification.json`

**Walk-forward / benchmark on the root node (base fee, evidence collection):**
4/5 windows positive (80%), fee2x ok, **BTC correlation 0.798 < 0.80 — the
gate that blocked the 5-pair ancestor (0.814) now passes**, pairs 50%, BTC
+201.9% over the research window. This is the thesis's materially-new-evidence
claim delivered: the wider universe fixed the correlation blocker.

**Reconciliation note (honest record):** stage 2 (per-window survival of the
stage-1 survivors) never ran because stage 1 rejected all twelve on the
pairs-positive gate; the window-side evidence above comes from the separate
walkforward run on the root node. The falsification therefore proves nothing
about per-window survival of the 3d corner — it is a hold precisely because
that evidence is missing.

## Validation (single use)

- **Window:** 2026-01-01 .. 2026-06-30 (single use; both pre-registered nodes run
  exactly once each on 2026-12-12, no tuning, no extra variants)
- **Node(s):** v001 (n001 params: 3d, inverse-vol, 1-vs-1) and v002 (n002 params:
  3d, equal, 1-vs-1)
- **Result:** **v001: -30.96% return, 32.44% max drawdown, 43 trades, PF 0.461,
  funding rebate +17.41 USDT.** **v002: -20.73% return, 21.86% max drawdown,
  43 trades, PF 0.461, funding rebate +11.65 USDT.** Benchmark on the same
  window: BTC -33.2% (Calmar -0.82); every one of the 14 pairs fell -37% to
  -66%. Both nodes scored 4.0/100 with gates selection=fail, benchmark=fail
  (market-neutral rule: return > cash — both are far below cash), stability=weak.
- **Decision:** KILL, certainty failed_validation (scoring.md: expectancy <= 0,
  PF < 1, selection-gate fail). No resurrection.
- **Note:** this window is now closed for this thesis.
- **What the failure means:** the carry collection survived (funding rebate
  positive in validation) but the leg selection did not. In a half-year where
  funding was inverted for months and crowded shorts kept falling, the
  "lowest funding = long" rule bought falling knives and the "highest funding =
  short" rule shorted resilient pairs. The book was not market-neutral when it
  mattered — it was short strength and long weakness.

## Locked test (single use)

- **Window:** 2027-01-01 .. 2027-04-01 (declared, data never downloaded)
- **Result:** not run — the thesis was killed on validation, and a kill never
  consumes the locked data.
- **Decision:** none (left unopened for a future thesis)
- **Note:** the window remains available; it was never touched by any run.

## Trials

- **Ledger:** `trials.json`
- **Total trials:** 16
- **Breakdown:** backtests 2 (n001, n002; the invalid bookkeeping attempts are
  annotated, not duplicated), sieve 12 (all twelve declared combinations, two
  crashed runs pruned as invalid), validation 2 (v001, v002)

## Safety checks

| Date | lookahead | recursive | holdout still locked | one change only | pair order stable | preregistered |
|---|---|---|---|---|---|---|
| 2026-12-12 (n001 final) | pass | pass | yes | yes (root baseline) | yes (alphabetical, frozen) | yes (filled before validation) |
| 2026-12-12 (n002) | pass | pass | yes | yes (one axis: inverse_vol false) | yes | yes |
| 2026-12-12 (v001/v002) | pass | pass | yes (never opened; kill never consumes it) | yes (no tuning) | yes | yes |

## Verdict

- **File:** `verdict.json`
- **Verdict:** **kill**
- **Certainty:** **failed_validation**
- **Reason (with numbers):** research-window story was strong (+102.9%/+75.5%,
  DD 14.6%/10.6%, funding rebate +184.5/+135.4, 4/5 windows positive,
  correlation 0.798 < 0.80 — the wider universe fixed the ancestor's blocker),
  and falsification at stress costs was a hold (3d corner +48.2%/+63.9% but no
  combination passed the declared 60% pairs-positive criterion, UCB > 0).
  The single-use 2026-H1 validation failed for BOTH pre-registered nodes:
  v001 -30.96% / DD 32.4% / PF 0.461 / 43 trades, v002 -20.73% / DD 21.9% /
  PF 0.461 / 43 trades, against BTC -33.2% on the same window. Expectancy <= 0,
  PF < 1, selection gate fail, return below cash → kill per scoring.md, no
  resurrection. Funding rebate stayed positive (+17.41/+11.65): the carry
  collection worked, the leg selection did not — in an inverted-funding,
  trending-bear half-year the lowest-funding legs were falling knives.
- **Appended to `decisions.json`:** pending — the ledger lives on
  `skill/strategy-lab`; append (and the branch merge) needs user approval per
  hard rule 5.

## Dry-run reviews

| Date | days | trades | measured score | potential | main issue | next step |
|---|---|---:|---:|---:|---|---|
|  |  |  |  |  |  |  |

## Retro

- **File:** `retro.md`
- **Prediction vs outcome:** predicted +3-8% on 2026-H1; actual -20.7% to
  -31.0%. Funding rebate predicted positive-or-neutral: actual positive
  (+17.41/+11.65). The carry mechanism survived validation; the leg selection
  did not.
- **Gate that caught or missed it:** caught by the validation benchmark gate
  (return below cash) and the selection gate (DSR 0.009), plus the 50-trade
  floor. Missed earlier: the research-window pairs-positive failure (50%) was
  the same leg-selection weakness, visible before validation.
- **Skill change:** yes — proposed in `retro.md`: run_node should auto-record
  discipline evidence so the process gate cannot lag the run; plus two
  documented traps (sieve label-vs-domain injection; merge-byproduct column
  sets). One change, version 2.5.0, after user approval.
- **Version bumped to:** (pending approval)

## Final decision

- **Status:** killed (kill, certainty failed_validation)
- **Score at promotion:** n/a — never promoted. Best research score 11.0;
  validation scores 4.0 / 4.0.
- **Gates open at promotion:** n/a
- **Who approved live:** n/a — no live step; dry-run only per hard rule 3.
- **Do not reopen:** thesis ID is final.