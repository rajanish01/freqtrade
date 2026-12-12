#!/usr/bin/env python3
"""Run one tree node end to end: lint, backtest, lookahead, score, log.

This is the execution half of the agentic loop (SKILL.md Phase 2). One node
changes exactly one thing; the commands are fixed so the evidence record is
identical for every node and every agent. Nothing here decides grow/prune —
score.py does; this script only executes, records, and prints.

Per node it runs, in order:
  1. lint.py on the strategy + config (errors stop the node)
  2. the canonical backtest (fees, protections, detail, note, export)
  3. lookahead-analysis (absolute stop on failure)
  4. recursive-analysis when the strategy file changed since the parent
  5. score.py  -> <lab>/scorecards/<node>.json
  6. trial_log.py -> <lab>/trials.json (every backtest counts)
  7. tree/nodes/<node>.json (tree-search.md format + evidence paths)

Usage:
  python run_node.py --lab user_data/strategy_lab/<name> --parent root \
      --change "leverage 1 -> 2"
  python run_node.py --lab ... --node n007 --parent n006 --dataset validation \
      --change "wider stop" --timerange 20240701-20251231
  python run_node.py --lab ... --parent n003 --change "new entry" --dry-run

Defaults come from <lab>/thesis.json (strategy, config, detail, fee, windows,
benchmark_family). Exit codes: 0 = node recorded, 2 = refused/failed/invalid.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def git_branch() -> str | None:
    proc = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    branch = proc.stdout.strip() if proc.returncode == 0 else None
    return branch or None


def check_branch() -> None:
    """Strict branch policy (SKILL.md hard rule 5): strategy work runs on
    strategy/strategy-* forks of skill/strategy-lab, or on the skill branch
    itself. develop/stable/foreign branches stop the node."""
    branch = git_branch()
    if branch is None or branch.startswith("skill/strategy-lab") or branch.startswith(
        "strategy/strategy-"
    ):
        return
    raise SystemExit(
        f"branch policy: node work must run on skill/strategy-lab or strategy/strategy-<name> "
        f"(forked from skill/strategy-lab); you are on '{branch}'. "
        f"See SKILL.md hard rule 5."
    )


TF_MINUTES = {"1m": 1, "3m": 3, "5m": 5, "15m": 15, "30m": 30,
              "1h": 60, "2h": 120, "4h": 240, "6h": 360, "8h": 480,
              "12h": 720, "1d": 1440, "1w": 10080}


def check_detail_timeframe(config_path: Path, detail: str | None) -> None:
    """freqtrade rejects a detail timeframe that is not strictly smaller than the
    strategy timeframe. Catch it before burning a backtest."""
    if not detail:
        return
    config = load_json(config_path)
    base = str(config.get("timeframe") or "")
    if base not in TF_MINUTES or detail not in TF_MINUTES:
        return
    if TF_MINUTES[detail] >= TF_MINUTES[base]:
        raise SystemExit(
            f"detail timeframe {detail} must be smaller than the strategy timeframe {base} "
            f"({config_path}). Use 1m detail for a 5m strategy, or move the strategy to 1h "
            f"with 5m detail."
        )


def run(cmd: list[str], log_path: Path, timeout: int) -> tuple[int, str]:
    """Run a command, tee output to a log, return (exit code, full text)."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with log_path.open("w", encoding="utf-8") as log:
        log.write("$ " + " ".join(cmd) + "\n\n")
        log.flush()
        proc = subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, timeout=timeout,
        )
        log.write(proc.stdout or "")
        log.write(f"\n[exit {proc.returncode} after {time.monotonic() - started:.0f}s]\n")
    return proc.returncode, proc.stdout or ""


def next_node_id(nodes_dir: Path) -> str:
    best = 0
    for path in nodes_dir.glob("n*.json"):
        match = re.fullmatch(r"n(\d+)", path.stem)
        if match:
            best = max(best, int(match.group(1)))
    return f"n{best + 1:03d}"


def newest_result(directory: Path, since: float) -> Path | None:
    candidates = [
        p for p in directory.glob("*.zip")
        if p.stat().st_mtime >= since - 5
    ]
    if not candidates:
        candidates = list(directory.glob("*.zip"))
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def record_discipline(
    path: Path,
    *,
    node: str,
    lookahead_ok: bool | None,
    recursive_ok: bool,
    timerange: str,
) -> None:
    """Upgrade discipline.json with the evidence this node just produced.

    Only False -> True; a hand-set True is never downgraded and a failed or
    skipped check records nothing so the gate stays failed/unmeasured. Called
    before scoring so the gates read the evidence instead of lagging it.
    """
    if path.exists():
        data = load_json(path)
    else:
        shutil.copy(SKILL_DIR / "templates" / "discipline.json", path)
        data = load_json(path)
    today = datetime.now().astimezone().strftime("%Y-%m-%d")
    if lookahead_ok is True and data.get("lookahead_check") is not True:
        verdict = "bias detected"
        la_log = path.parent / f"lookahead-{node}.log"
        if la_log.exists():
            for line in la_log.read_text(encoding="utf-8", errors="ignore").splitlines():
                if "no bias detected" in line:
                    verdict = "no bias detected"
                    break
                if "bias detected" in line:
                    verdict = "lookahead bias detected"
        data["lookahead_check"] = True
        data["lookahead_evidence"] = (
            f"lookahead-{node}.log (auto-recorded by run_node on {today}, node {node}, "
            f"timerange {timerange}): '{verdict}' on the analyzed signals."
        )
    if recursive_ok and data.get("recursive_check") is not True:
        data["recursive_check"] = True
        data["recursive_evidence"] = (
            f"recursive-{node}.log (auto-recorded by run_node on {today}, node {node}): "
            "recursive-analysis exit 0 at startup candles 199/499/999 (plus the strategy's "
            "declared startup_candle_count)."
        )
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"  discipline: evidence recorded for node {node} "
          f"(lookahead={data.get('lookahead_check')}, recursive={data.get('recursive_check')})")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab", required=True, help="user_data/strategy_lab/<name>")
    ap.add_argument("--node", help="node id; default = next nNNN in the tree")
    ap.add_argument("--parent", required=True, help="parent node id (root for the first)")
    ap.add_argument("--change", required=True, help="the one change this node makes")
    ap.add_argument("--dataset", choices=["research", "validation", "test"])
    ap.add_argument("--timerange", help="default: the window for --dataset in thesis.json")
    ap.add_argument("--strategy", help="default: thesis.strategy")
    ap.add_argument("--config", help="default: thesis.config")
    ap.add_argument("--detail", help="default: thesis.detail")
    ap.add_argument("--fee", type=float, help="default: thesis.costs.fee")
    ap.add_argument("--benchmark-family", choices=["directional", "market_neutral"])
    ap.add_argument("--notes", help="override the auto note '<node>: <change>'")
    ap.add_argument("--freqtrade", default=".venv/bin/freqtrade")
    ap.add_argument("--skip-lookahead", action="store_true")
    ap.add_argument("--recursive", action="store_true",
                    help="force recursive-analysis even if the strategy file is unchanged")
    ap.add_argument("--force", action="store_true", help="overwrite an existing node id")
    ap.add_argument("--timeout", type=int, default=7200)
    ap.add_argument("--dry-run", action="store_true", help="print the plan, run nothing")
    args = ap.parse_args()

    lab = Path(args.lab)
    thesis_path = lab / "thesis.json"
    if not thesis_path.exists():
        raise SystemExit(f"missing {thesis_path} (run Phase 0 intake first)")
    thesis = load_json(thesis_path)

    strategy = args.strategy or str(thesis.get("strategy") or "")
    config = args.config or str(thesis.get("config") or "")
    detail = args.detail or str(thesis.get("detail") or "")
    fee = args.fee if args.fee is not None else float(thesis.get("costs", {}).get("fee", 0.001))
    dataset = args.dataset or "research"
    bench_family = args.benchmark_family or str(thesis.get("benchmark_family") or "directional")

    windows = thesis.get("windows", {})
    window_key = {"research": "research", "validation": "validation", "test": "locked"}[dataset]
    timerange = args.timerange or str(windows.get(window_key) or "")
    if not timerange:
        raise SystemExit(f"no timerange for dataset {dataset} (thesis.json windows.{window_key})")

    nodes_dir = lab / "tree" / "nodes"
    node = args.node or next_node_id(nodes_dir)
    node_path = nodes_dir / f"{node}.json"
    if node_path.exists() and not args.force:
        raise SystemExit(f"node {node} already exists ({node_path}); use a new id or --force")

    strategy_path = Path("user_data/strategies") / f"{strategy}.py"
    if not strategy_path.exists():
        raise SystemExit(f"strategy file not found: {strategy_path}")
    if not Path(config).exists():
        raise SystemExit(f"config not found: {config}")

    note = args.notes or f"{node}: {args.change}"
    freqtrade = str(Path(args.freqtrade).resolve())
    backtest_dir = lab / "backtests"
    scorecards = lab / "scorecards"
    scorecard = scorecards / f"{node}.json"

    stability = lab / "stability.json"
    benchmark = lab / "benchmark.json"
    discipline = lab / "discipline.json"
    trials_file = lab / "trials.json"
    if not trials_file.exists():
        # Phase 0 creates this; seed it from the template so scoring never
        # crashes on a lab that skipped intake bookkeeping.
        trials_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(SKILL_DIR / "templates" / "trials.json", trials_file)

    lint_cmd = [sys.executable, str(SKILL_DIR / "lint.py"), "--config", config,
                "--strategy", str(strategy_path), "--detail", detail]
    bt_cmd = [freqtrade, "backtesting", "-s", strategy, "-c", config,
              "--timerange", timerange, "--fee", f"{fee}", "--enable-protections",
              "--cache", "none", "--export", "trades",
              "--backtest-directory", str(backtest_dir),
              "--breakdown", "year", "month", "--notes", note]
    if detail:
        bt_cmd += ["--timeframe-detail", detail]
    la_cmd = [freqtrade, "lookahead-analysis", "-s", strategy, "-c", config,
              "--timerange", timerange, "--fee", f"{fee}", "--minimum-trade-amount", "20"]
    if detail:
        la_cmd += ["--timeframe-detail", detail]
    ra_cmd = [freqtrade, "recursive-analysis", "-s", strategy, "-c", config,
              "--timerange", timerange, "--startup-candle", "199", "499", "999"]
    score_cmd = [sys.executable, str(SKILL_DIR / "score.py"),
                 "--dataset", dataset, "--tree", str(nodes_dir),
                 "--trials-file", str(trials_file),
                 "--benchmark-family", bench_family,
                 "--label", node, "--out", str(scorecard)]
    if detail:
        score_cmd += ["--detail", detail]
    if stability.exists():
        score_cmd += ["--stability", str(stability)]
    if benchmark.exists():
        score_cmd += ["--benchmark", str(benchmark)]
    if discipline.exists():
        score_cmd += ["--discipline", str(discipline)]

    print(f"node {node} on {dataset} window {timerange}: {args.change}")
    check_branch()
    check_detail_timeframe(Path(config), detail)
    print(f"  strategy {strategy} | config {config} | detail {detail or 'none'} | "
          f"fee {fee} | benchmark family {bench_family}")
    if args.dry_run:
        for name, cmd in (("lint", lint_cmd), ("backtest", bt_cmd),
                          ("lookahead", la_cmd)):
            print(f"  would run {name}: " + " ".join(cmd))
        print("  would then score, log the trial, and write " + str(node_path))
        print("dry run: nothing executed")
        return

    # 1. lint
    code, out = run(lint_cmd, lab / f"lint-{node}.log", 600)
    if code == 2:
        print(f"  LINT ERRORS (see {lab / f'lint-{node}.log'}):")
        print("\n".join(out.strip().splitlines()[-12:]))
        raise SystemExit("lint has errors; fix them before running a node")
    if code == 1:
        print("  lint warnings (recorded, not blocking)")

    # 2. canonical backtest
    # freqtrade 2026.11 does NOT create the export directory: if it is missing,
    # results are silently written as "<dirname>-<timestamp>.zip" into the parent.
    # Create it first and keep the name predictable.
    backtest_dir.mkdir(parents=True, exist_ok=True)
    print(f"  backtest {timerange} ...")
    started = time.time()
    code, out = run(bt_cmd, lab / f"backtest-{node}.log", args.timeout)
    if code != 0:
        print(f"  BACKTEST FAILED (exit {code}); see {lab / f'backtest-{node}.log'}")
        print("\n".join(out.strip().splitlines()[-15:]))
        raise SystemExit(2)
    result = newest_result(backtest_dir, started)
    if result is None:
        raise SystemExit(f"no backtest-result-*.zip found in {backtest_dir}")
    print(f"  backtest done in {time.time() - started:.0f}s -> {result.name}")

    # 3. lookahead-analysis (invalidating on failure)
    lookahead_ok: bool | None = None
    if args.skip_lookahead:
        print("  lookahead: SKIPPED (--skip-lookahead; record why in the journal)")
    else:
        la_log = lab / f"lookahead-{node}.log"
        code, out = run(la_cmd, la_log, args.timeout)
        biased = "lookahead_bias" in out or "Lookahead bias" in out or code != 0
        lookahead_ok = not biased
        print(f"  lookahead: {'FAIL' if biased else 'pass'} (log {la_log.name})")
        if biased:
            print("  ABSOLUTE STOP: future-data leak. Fix the strategy; do not score around it.")

    # 4. recursive-analysis when the strategy file changed since the parent
    recursive_ran = False
    recursive_ok = False
    parent_path = nodes_dir / f"{args.parent}.json"
    parent_hash = None
    if parent_path.exists():
        parent_hash = load_json(parent_path).get("strategy_sha256")
    current_hash = sha256(strategy_path)
    if args.recursive or (parent_hash is not None and parent_hash != current_hash):
        ra_log = lab / f"recursive-{node}.log"
        code, out = run(ra_cmd, ra_log, args.timeout)
        recursive_ran = True
        recursive_ok = code == 0
        print(f"  recursive: done (exit {code}, log {ra_log.name}); "
              f"record startup_candle_count in discipline.json")

    # 4b. auto-record the discipline evidence this node just produced, so the
    # process gate can never lag the run. v2.5.0: a passing lookahead used to
    # score as process=fail until the agent hand-edited discipline.json, which
    # produced a bogus 0.0/kill(invalid) node in the funding-carry-v2 run.
    # Only upgrades False -> True; a hand-set True is never downgraded, and a
    # fail/skip records nothing (the gate must stay unmeasured/failed).
    if lookahead_ok or recursive_ok:
        record_discipline(
            lab / "discipline.json",
            node=node,
            lookahead_ok=lookahead_ok,
            recursive_ok=recursive_ok,
            timerange=timerange,
        )

    # 5. score
    score_cmd += ["--backtest", str(result)]
    code, out = run(score_cmd, lab / f"score-{node}.log", 600)
    if code != 0 or not scorecard.exists():
        print(f"  SCORING FAILED; see {lab / f'score-{node}.log'}")
        print("\n".join(out.strip().splitlines()[-12:])
              if out.strip() else "(no output)")
        raise SystemExit(2)
    card = load_json(scorecard)

    # 6. trial ledger
    trial_cmd = [sys.executable, str(SKILL_DIR / "trial_log.py"), "add",
                 "--lab", str(lab), "--id", node, "--kind", "backtest",
                 "--result-file", os_rel(result),
                 "--sharpe", f"{card['metrics'].get('sharpe_daily', 0):.4f}",
                 "--note", note]
    run(trial_cmd, lab / f"trial-{node}.log", 120)

    # 7. node record
    node_record = {
        "id": node,
        "parent": args.parent,
        "change": {"description": args.change},
        "dataset": dataset,
        "result_file": os_rel(result),
        "score": card.get("score"),
        "research_score": card.get("research_score"),
        "potential_score": card.get("potential_score"),
        "flags": [f["name"] for f in card.get("flags", [])],
        "pattern": card.get("pattern", {}),
        "decision": card.get("decision"),
        "why": card.get("next_action"),
        "gates": {k: v["status"] for k, v in card.get("gates", {}).items()},
        "benchmark_family": bench_family,
        "timerange": timerange,
        "fee": fee,
        "detail": detail or None,
        "strategy": strategy,
        "strategy_sha256": current_hash,
        "lookahead": "pass" if lookahead_ok else ("fail" if lookahead_ok is False else "skipped"),
        "recursive_ran": recursive_ran,
        "logs": {
            "lint": f"lint-{node}.log",
            "backtest": f"backtest-{node}.log",
            "lookahead": f"lookahead-{node}.log" if lookahead_ok is not None else None,
            "recursive": f"recursive-{node}.log" if recursive_ran else None,
            "score": f"score-{node}.log",
        },
        "scorecard": os_rel(scorecard),
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "command": " ".join([str(Path(sys.argv[0]).name)] + sys.argv[1:]),
    }
    nodes_dir.mkdir(parents=True, exist_ok=True)
    node_path.write_text(json.dumps(node_record, indent=2) + "\n", encoding="utf-8")

    # lab state for session resume (status.py reads this)
    state_path = lab / "state.json"
    state = load_json(state_path) if state_path.exists() else {}
    state.update({
        "updated_at": node_record["generated_at"],
        "last_node": node,
        "last_dataset": dataset,
        "phase": state.get("phase", "research"),
        "thesis_id": thesis.get("id"),
        "benchmark_family": bench_family,
    })
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

    # one-screen summary
    print(f"  SCORE {card.get('score')}/100 "
          f"(research {card.get('research_score')}, potential {card.get('potential_score')})"
          f"  band: {card.get('band')}")
    print(f"  DECISION: {card.get('decision')} ({card.get('certainty')}) — {card.get('next_action')}")
    open_gates = [k for k, v in card.get("gates", {}).items() if v["status"] != "pass"]
    if open_gates:
        print("  GATES: " + ", ".join(f"{k}={card['gates'][k]['status']}" for k in open_gates))
    else:
        print("  GATES: all pass")
    if card.get("flags"):
        print("  FLAGS: " + ", ".join(f["name"] for f in card["flags"]))
    if card.get("absolute_stops"):
        print("  ABSOLUTE STOPS: " + ", ".join(card["absolute_stops"]))
    if lookahead_ok is False:
        print("  lookahead failed: set lookahead_check=false in discipline.json, "
              "fix the code, re-run. The verdict is kill/invalid until fixed.")
    print(f"  node: {node_path}")
    print(f"  scorecard: {scorecard}")


def os_rel(path: Path) -> str:
    """Path relative to the repo root when possible (portable artifacts)."""
    try:
        return str(Path(path).resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


if __name__ == "__main__":
    main()