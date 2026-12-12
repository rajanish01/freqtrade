# Retro — after the verdict

Write this once the thesis verdict is final. One page. Evidence, not feelings.

## Thesis

- ID: thesis-20261212-funding-carry-v2 (FundingCarryV2)
- Verdict: kill
- Certainty: failed_validation
- Skill version: 2.4.0
- Scoring version: 2.1.0

## Prediction vs outcome

- What the research score predicted: 11.0/100 (research 13.8) on a strong
  research story — +102.9% (n001) / +75.5% (n002) over 2021-2025, DD
  14.6%/10.6%, funding rebate +184.5/+135.4 USDT, benchmark pass under the
  market-neutral family (Calmar 7.38 vs BTC 2.61). Pre-registered expectation
  for 2026-H1: +3% to +8%, DD 8-14%, >=50 trades.
- What validation or the holdout did: validation failed outright — v001
  -30.96% (DD 32.4%) and v002 -20.73% (DD 21.9%), 43 trades each, PF 0.461,
  against BTC -33.2% on the same window. The holdout was never opened (a kill
  never consumes it).
- What the benchmark did: the market-neutral rule (return > cash) was the
  first gate to reject both validation nodes; on the research window the same
  rule passed comfortably. The benchmark family change (v2.4.0) worked as
  designed: it let the research-window book be judged fairly instead of against
  BTC's +201.9%, and it correctly rejected the validation-window book.
- What funding did: funding stayed a REBATE in validation (+17.41 / +11.65),
  so the carry collection mechanism still worked in 2026. The thesis died on
  the price legs, not on funding income — a genuinely useful separation that
  only the funding-component reporting made visible.
- Which pairs carried or lost the result: per-pair positivity was the declared
  criterion every combination failed (50-57% vs 60%). In validation, the
  lowest-funding legs (crowded shorts in an inverted-funding crash) were the
  losers: the book was structurally long weakness and short strength in a
  trending bear market.

## Gates

- Which gate caught the failure first: the validation benchmark gate (return
  below cash) and the selection gate (DSR 0.009 after 16 trials) — both hard
  fails on the first validation node. The trade-count kill criterion (43 < 50)
  also tripped.
- Which gate missed it: the research-window gates could not catch this. The
  3d corner looked strong at stress costs (+48%/+64%) and the pairs-positive
  criterion's failure was read as a structural property of spread books rather
  than a warning — in hindsight the 50% pairs-positive on research data was the
  same leg-selection weakness that killed validation, visible before the run.
- Which gate was unmeasured: none at decision time — lookahead, recursive,
  holdout, benchmark, funding and execution gates were all measured by
  validation; only the 2027-Q1 locked window stayed unopened.
- Was the verdict early enough? Yes — the kill came on the first validation
  node, with the second pre-registered node confirming. 2 of 2 validation
  backtests were spent; nothing was tuned.

## Cost

- Backtests run: 4 scored (n001, n002, v001, v002) + walkforward/benchmark runs
  + 1 crashed launch (12 quick failures) — 16 ledger trials in total.
- Hyperopt epochs: 0.
- Sieve combinations: 12 (all at 0.25% stress, ~34 min for the valid run).
- FreqAI runs: 0.
- Wall-clock time: about 5.5 hours of pipeline time (data download ~1h, root
  node iterations, sieve 34 min, walkforward 7 min, validation 2 x 3 min),
  spread across the session.
- Compute that told us nothing: the first root node (lookahead crash), the n002
  duplicate-root re-score with stale discipline, and the crashed sieve launch —
  three tooling false starts, all documented, none scored.

## Skill change

- Is a change needed? yes
- One change only: **`run_node.py` should auto-record discipline evidence when
  its own sub-checks pass** (lookahead pass / recursive pass), so the process
  gate cannot lag the run. Today a passing lookahead still scores as
  `process=fail` until the agent hand-edits discipline.json — that produced a
  bogus 0.0/kill(invalid) node in this run.
- Evidence from this run: root-node4.log scored 8.2 with process=fail while
  lookahead and recursive had just passed; the fix was a manual discipline.json
  edit before re-scoring. Two additional traps found and worth the same
  toolbox entry: (1) sieve.py injects declared space VALUES into strategy
  parameters, so prose labels ("1-vs-1") in thesis.json crash the generated
  strategies — declare the parameters' own domains; (2) informative-pair merge
  byproducts (fund_/date_ columns) appear only for pairs whose data covers the
  loaded range, which crashes lookahead's dataframe comparison on universes
  with mid-history listings — drop the byproducts for a deterministic column
  set.
- Expected effect: no more bookkeeping-lag false kills, and wider-universe
  theses stop hitting the label-injection and column-set traps at intake.
- Files changed: (to be applied after the verdict, skill frozen during the run)
  run_node.py, freqtrade-toolbox.md, CHANGELOG.md.
- Version bumped to: 2.5.0 (proposed; only after user approval).
- Acceptance test (archived artifacts): selfcheck.py must stay green (8 pass),
  and the replay scores must not move (FundingFade n003 = 11.6,
  crossfundingcarry s003 = 9.0).
- User approval: pending — the user approves the skill change after reading
  this retro.

## Next

- Next thesis ID (if any): a continuation of the funding-carry idea would need
  a NEW thesis ID and materially new evidence. The honest continuation is not
  "funding carry with different parameters" — it is the failure mode found
  here: leg selection that is regime/momentum-aware (or explicitly avoids
  crowded-short falling knives), or a thesis where the book is allowed to be
  directional (the carry rebate was positive; the relative-value selection was
  the broken part). Fresh windows, new ID.
- What not to repeat: (1) don't declare a pairs-positive criterion for a
  dollar-neutral book without checking what a spread book's per-pair
  distribution actually looks like — or record it as an informational stat, not
  a gate; (2) don't trust a research-window edge whose live corner is a single
  fast parameter (3d) while slower variants all fail — that is a
  regime-dependent signal, not a stable one; (3) the label-vs-domain trap and
  the merge-byproduct trap are now documented and must not recur.