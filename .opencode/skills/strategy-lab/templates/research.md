# Research — <pattern name> (thesis <thesis-id>)

Written in Phase 0.5, before building or backtesting anything. Sources are
evidence about what others claim; our own phases still decide whether the
pattern works here. Published backtests are hypotheses, not proof.

- **Date:**
- **Agent/runtime:** (tools available; web access yes/no — if no, say so
  plainly and mark this file offline-limited)
- **Pattern in one sentence:**

## Sources

| # | Source (title, author/org, year) | URL / path | Type | Key claim used |
|---|---|---|---|---|
| 1 | | | paper / docs / repo / article | |
| 2 | | | paper / docs / repo / article | |
| 3 | | | paper / docs / repo / article | |

Type guide: paper = peer-reviewed or working paper (SSRN/arXiv);
docs = exchange/freqtrade/library documentation; repo = open-source
implementation; article = blog/post (weakest — marketing-grade until
reproduced). Minimum bar: ≥3 independent sources, ≥1 primary
(paper/docs/repo). Record negative evidence too (failure modes, costs,
"this stopped working" reports), not only successes.

## The pattern

- **Mechanism:** why should this make money? (risk premium, microstructure,
  behavioral effect...). One paragraph, plain words.
- **Entry/exit logic:** signals, tags, sides.
- **Universe/timeframe:** pairs, timeframe, detail timeframe.
- **Costs assumed by sources:** fees, slippage, funding, borrow. (Compare
  with `thesis.json` costs — gaps are a finding, not a detail.)
- **Reported results:** sample period, markets, metrics — with caveats:
  survivorship/publication bias, tuned-on-test risk, zero-fee or
  lookahead-contaminated claims, capacity limits.
- **Known failure modes:** regimes where it dies, crowding, funding drag,
  liquidity, pair concentration.

## Prior runs in this lab (anti-patterns)

From `decisions.json` + each `user_data/strategy_lab/*/journal.md`,
`falsification.json`, `verdict.json` (read before building):

| Prior thesis | Verdict | What failed (evidence path) | How this thesis avoids it |
|---|---|---|---|
| | | | |

Reuse of a killed idea under a new thesis ID requires materially new
evidence/mechanism — state it here or stop (see `kill-protocol.md`).

## Adaptation to our thesis

- **Declared space changes made because of research:** (pairs, timeframe,
  sides, entry/exit families, stop/ROI families → `thesis.json` `space`)
- **What we deliberately do NOT copy:** (e.g. source's universe, leverage,
  fee assumptions, any code whose license forbids reuse — implement the
  pattern fresh; summarise, don't transplant non-permissive code)
- **First falsifiable prediction:** what result in Phase 2/2.5 would kill
  this pattern quickly, and at what cost/stress?

## Decision

- **Build / adapt / shelve before building:** (with one-paragraph reason)
- Links: thesis.json, journal.md
