# Lessons

General lessons for every strategy. The RegimeTrend case study is the worked example.

1. **A backtest is a candidate, not an edge.** Most simple rules do not beat buy-and-hold after costs. Compare against BTC and an equal-weight basket before calling anything good.
2. **Multiple testing is the default trap.** Thirty-five recorded runs can turn a losing validation result into a +15.9% research "winner". Count every trial, including hyperopt epochs, sieve combinations and FreqAI retrains, and use the Deflated Sharpe.
3. **Funding is real money.** On perps, funding can consume half of a thin edge. Report the total and gate it.
4. **One pair is not a portfolio.** If only one or two pairs carry the result, the edge is narrow. Check pair consistency.
5. **Detail data matters.** A 1h backtest without a 5m/1m detail timeframe can fill stops and ROI at prices that never traded. Download the detail data or say the result is coarse.
6. **Pair order is a hidden variable.** Reordering the whitelist changes which trade gets the open slot. Sort pairs and treat any reorder as its own node.
7. **Validation is single-use.** Once a thesis fails validation, kill it. Do not run variants on the validation window; that is training on the test.
8. **Low scores need relative rules.** "Within 5 points of the best" is meaningless when the best is 5.5. Use a relative threshold and measured coverage.
9. **Hyperopt and FreqAI are discovery.** They find candidates in-sample. Re-backtest the winner; the model must beat the rules baseline out of sample.
10. **Leverage does not create edge.** If expectancy is negative at 1x, it stays negative at 2x. Leverage only scales the result.
11. **Update the skill after the verdict, not during the run.** One change per version, with evidence and a test. Never change a threshold to let a specific strategy pass.
12. **The verdict is final.** A killed thesis is not reopened with a parameter tweak. A new idea gets a new thesis ID and new evidence.
13. **Templates and lint must match the installed freqtrade.** Config protections are rejected by current versions (protections live in the strategy), and Binance configs need order-book pricing blocks. When freqtrade changes, fix template + lint together — stale lint advice is an active trap for agents.
14. **Adapt to the runtime you actually have.** Measure context, RAM, cores, and speed at intake; stage reference reading by phase; budget sieve/hyperopt compute before launching. Rigour that ignores the machine produces abandoned runs, not evidence.
15. **Research before building; study prior runs before repeating them.** Deep web research (papers, docs, open-source implementations) supplies candidate patterns and their failure modes; prior lab journals supply ours. Published results are hypotheses with publication bias and optimistic costs — record sources, mechanisms, and caveats in `research.md`, then let falsification decide. Never invent citations when offline; say so.
16. **Branching is strict: one fork point, one merge-back.** Every strategy forks from `skill/strategy-lab`, merges back when its thesis concludes, and only reaches `develop` on a paper-stage pass. The first violating run cost the lab its best verdict: CrossFundingCarry's `decisions.json` entry lived only on the strategy branch while its journal claimed it was appended. `selfcheck.py` now fails on a missing ledger entry, and `run_node.py`/`status.py` refuse a wrong branch.
