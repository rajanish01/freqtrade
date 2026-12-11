# Strategy journal — <strategy name>

Plain diary. One line per idea, one section per tree node. Never delete old entries, including failed branches.

- **Thesis ID:** `thesis-YYYYMMDD-slug`
- **Skill version at intake:** (from `VERSION`)
- **Status:** research / validation / paper / live / killed
- **Branch:** `strategy/strategy-<name>` — forked from `skill/strategy-lab` (hard rule 5; merge back at the verdict; `develop` only on a paper-stage pass)

## Idea

- **What we are trying:** one sentence.
- **Why we think it might work:** one paragraph, in plain words.
- **Coins:**
- **Timeframe:**
- **Market:** futures / spot
- **Risk limit:** leverage, stake, max open trades, stop range.
- **Locked newest window:** from ____ to ____
- **Declared space:** link to `thesis.json` (pairs, timeframes, sides, entries, stops, ROI, costs). Written before results.
- **Benchmark family:** directional / market_neutral (from `thesis.json`; market_neutral for dollar-neutral books — see scoring.md).
- **Runtime profile:** RAM/cores/disk measured, agent context budget, compute caps for this run (see `references/runtime-profile.md`).

## Prior runs — anti-patterns to avoid (Phase 0)

Read `decisions.json` and each prior thesis journal/verdict/falsification
before building. One row per relevant failure; evidence = file path.

| Prior thesis | Verdict | Anti-pattern (what failed and why) | Evidence | How this thesis avoids it |
|---|---|---|---|---|
| | | | | |

Existing lab strategies skimmed for worked patterns: ____

## Research (Phase 0.5)

Full record: `research.md` (sources, mechanism, reported-result caveats,
adaptation, build/adapt/shelve decision). One-line summary:

- **Pattern:**
- **Sources:** (≥3 independent, ≥1 primary; or offline-limited note)
- **First falsifiable prediction:**

## Pre-registration (before validation)

Fill this **before** opening validation. No edits after the run starts.

- **Nodes to validate:** (top 1–3)
- **Expected return:** ____
- **Expected max drawdown:** ____
- **Minimum trades:** ____
- **Pass rule:** (e.g. positive after costs, above BTC, all gates pass)
- **Shelve rule:** (what result makes this thesis dead)
- **Date:**

## Tree nodes

### <node-id> — parent: <parent-id> — <date>

- **One change:**
- **Why this branch:**
- **Data used:** research / validation / locked test
- **Result file:**
- **Score file:**
- **Measured score / research score / potential score:**
- **Gates:** (pass / weak / fail / unmeasured)
- **Flags:**
- **Pattern:** trend ____, plateau ____
- **Decision:** grow / prune / keep / stop
- **What worked:**
- **What failed:**
- **Next single change:**

## Falsification

- **Thesis space:** link to `thesis.json`
- **Combinations tested:** ____
- **Survivors:** ____
- **Best combination:** ____
- **Best UCB / DSR:** ____
- **Verdict:** kill / continue / insufficient evidence
- **Certainty:** no_survivor_in_space / survivor_found / insufficient_evidence
- **Result file:** `falsification.json`

## Validation (single use)

- **Window:**
- **Node(s):**
- **Result:**
- **Decision:** paper / kill
- **Note:** this window is now closed for this thesis.

## Locked test (single use)

- **Window:**
- **Result:**
- **Decision:** paper / kill
- **Note:** this window is now closed for this thesis.

## Trials

- **Ledger:** `trials.json`
- **Total trials:** ____
- **Breakdown:** backtests ____, hyperopt epochs ____, sieve ____, FreqAI ____

## Safety checks

| Date | lookahead | recursive | holdout still locked | one change only | pair order stable | preregistered |
|---|---|---|---|---|---|---|
|  |  |  |  |  |  |  |

## Verdict

- **File:** `verdict.json`
- **Verdict:** kill / shelve / promote / paper / live
- **Certainty:**
- **Reason (with numbers):**
- **Appended to `decisions.json`:** yes / no

## Dry-run reviews

| Date | days | trades | measured score | potential | main issue | next step |
|---|---:|---:|---:|---:|---|---|
|  |  |  |  |  |  |  |

## Retro

- **File:** `retro.md`
- **Prediction vs outcome:**
- **Gate that caught or missed it:**
- **Skill change:** yes / no
- **Version bumped to:**

## Final decision

- **Status:** research / paper / live / killed
- **Score at promotion:**
- **Gates open at promotion:**
- **Who approved live:**
- **Do not reopen:** thesis ID is final.
