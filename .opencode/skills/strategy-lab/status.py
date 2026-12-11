#!/usr/bin/env python3
"""One-screen lab state: where the thesis stands and what to do next.

Any agent, any session: run this before touching a strategy. It reads only
local artifacts (no compute) and prints the phase, trial count, tree pattern,
open gates of the best node, process checks, and the next 1-3 actions.

Usage:
  python status.py --lab user_data/strategy_lab/<name> [--json]

Exit codes: 0 = readable state, 2 = blocking problem (missing thesis, or the
thesis id already has a verdict in decisions.json — stop and say so).
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def read_json_safe(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        return load_json(path)
    except (OSError, json.JSONDecodeError):
        return None


def tree_stats(nodes_dir: Path) -> dict[str, Any]:
    nodes = []
    for path in sorted(nodes_dir.glob("*.json")):
        data = read_json_safe(path)
        if isinstance(data, dict) and data.get("id"):
            nodes.append(data)
    if not nodes:
        return {"nodes": 0}
    scored = [n for n in nodes if isinstance(n.get("score"), (int, float))]
    best = max(scored, key=lambda n: n["score"]) if scored else None
    best_score = best["score"] if best else None
    within = [
        n for n in scored if best_score is not None and n["score"] >= best_score - 5
    ]
    plateau = len(within) / len(scored) if scored else 0.0
    last = nodes[-1]
    trend = "flat"
    if scored and best_score is not None:
        if last.get("score") is not None and last["score"] >= best_score:
            trend = "improving"
        elif len(scored) >= 2 and scored[-1]["score"] > scored[0]["score"]:
            trend = "improving"
        elif scored[-1]["score"] < scored[-2]["score"] if len(scored) >= 2 else False:
            trend = "declining"
    return {
        "nodes": len(nodes),
        "scored": len(scored),
        "best_id": best.get("id") if best else None,
        "best_score": best_score,
        "best_parent": best.get("parent") if best else None,
        "plateau_width": plateau,
        "trend": trend,
        "last_id": last.get("id"),
        "best_gates": best.get("gates") if best else None,
        "best_decision": best.get("decision") if best else None,
        "best_flags": best.get("flags") if best else None,
    }


def data_coverage(config_path: Path, thesis: dict[str, Any]) -> list[str]:
    config = read_json_safe(config_path)
    if not config:
        return [f"config unreadable: {config_path}"]
    exchange = str(config.get("exchange", {}).get("name", ""))
    mode = str(config.get("trading_mode", "spot"))
    timeframe = str(config.get("timeframe", ""))
    detail = str(thesis.get("detail") or "")
    pairs = list(config.get("exchange", {}).get("pair_whitelist", []))
    datadir = Path("user_data/data") / exchange / ("futures" if mode == "futures" else "")
    missing: list[str] = []
    for pair in pairs:
        base = pair.replace("/", "_").replace(":", "_")
        if not (datadir / f"{base}-{timeframe}-futures.feather").exists() and not (
            datadir / f"{base}-{timeframe}.feather"
        ).exists():
            missing.append(f"{pair} {timeframe}")
        if detail and not (datadir / f"{base}-{detail}-futures.feather").exists() and not (
            datadir / f"{base}-{detail}.feather"
        ).exists():
            missing.append(f"{pair} {detail} (detail)")
    return missing


def git_branch() -> str | None:
    proc = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    branch = proc.stdout.strip() if proc.returncode == 0 else None
    return branch or None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab", required=True)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    lab = Path(args.lab)
    thesis_path = lab / "thesis.json"
    if not thesis_path.exists():
        raise SystemExit(f"missing {thesis_path}: run Phase 0 intake first")
    thesis = load_json(thesis_path)
    thesis_id = str(thesis.get("id") or "")

    # Strict branch policy (SKILL.md hard rule 5): report the branch and stop
    # on work parked on develop/stable or a foreign strategy branch.
    branch = git_branch()
    if branch is not None and not branch.startswith("skill/strategy-lab") and not branch.startswith(
        "strategy/strategy-"
    ):
        print(f"STOP: branch policy — run this lab on skill/strategy-lab or "
              f"strategy/strategy-<name> (forked from skill/strategy-lab); "
              f"you are on '{branch}'.")
        raise SystemExit(2)

    ledger_path = SKILL_DIR / "decisions.json"
    ledger_ids: list[str] = []
    ledger = read_json_safe(ledger_path)
    if ledger:
        ledger_ids = [d.get("thesis_id") for d in ledger.get("decisions", [])]
    if thesis_id in ledger_ids:
        print(f"STOP: thesis {thesis_id} already has a verdict in decisions.json. "
              f"A new idea needs a new thesis ID.")
        raise SystemExit(2)

    state = read_json_safe(lab / "state.json") or {}
    trials_doc = read_json_safe(lab / "trials.json") or {"trials": []}
    trials = trials_doc.get("trials", [])
    total = sum(max(1, int(t.get("count", 1))) for t in trials)
    by_kind: dict[str, int] = {}
    for t in trials:
        by_kind[t.get("kind", "backtest")] = by_kind.get(t.get("kind", "backtest"), 0) + max(
            1, int(t.get("count", 1))
        )

    stats = tree_stats(lab / "tree" / "nodes")
    discipline = read_json_safe(lab / "discipline.json")
    windows = thesis.get("windows", {})

    best_gates = stats.get("best_gates") or {}
    open_gates = {k: v for k, v in best_gates.items() if v != "pass"}
    missing_data = data_coverage(Path(thesis.get("config", "")), thesis)

    view = {
        "lab": str(lab),
        "thesis_id": thesis_id,
        "branch": branch,
        "name": thesis.get("name") or lab.name,
        "phase": state.get("phase") or thesis.get("status") or "research",
        "benchmark_family": thesis.get("benchmark_family") or state.get(
            "benchmark_family", "directional"
        ),
        "pairs": len(thesis.get("pairs", [])),
        "windows": windows,
        "trials_total": total,
        "trials_by_kind": by_kind,
        "tree": stats,
        "open_gates_best_node": open_gates,
        "flags_best_node": stats.get("best_flags") or [],
        "discipline_file": bool(discipline),
        "missing_data": missing_data,
        "last_node": state.get("last_node"),
        "updated_at": state.get("updated_at"),
    }

    if args.json:
        print(json.dumps(view, indent=2))
        return

    print(f"{view['name']}  [{view['thesis_id']}]  phase: {view['phase']}")
    print(f"  branch: {branch or 'unknown'}")
    print(f"  benchmark family: {view['benchmark_family']} | pairs: {view['pairs']}")
    for name, value in windows.items():
        print(f"  window {name}: {value}")
    print(f"  trials: {total}" + (
        " (" + ", ".join(f"{k} {v}" for k, v in sorted(by_kind.items())) + ")" if by_kind else ""
    ))
    if stats["nodes"]:
        print(f"  tree: {stats['nodes']} nodes, best {stats['best_id']} "
              f"(score {stats['best_score']}), plateau {stats['plateau_width']:.0%}, "
              f"trend {stats['trend']}")
        if open_gates:
            print("  open gates on best node: "
                  + ", ".join(f"{k}={v}" for k, v in open_gates.items()))
        if stats.get("best_flags"):
            print("  flags on best node: " + ", ".join(stats["best_flags"]))
    else:
        print("  tree: no nodes yet — run_node.py --parent root --change '<the root baseline>'")

    problems: list[str] = []
    if not discipline:
        problems.append("discipline.json missing (process gate unmeasured)")
    if missing_data:
        problems.append("data missing: " + ", ".join(missing_data[:6]))
    for problem in problems:
        print(f"  CHECK: {problem}")

    decision = stats.get("best_decision")
    print("  next:")
    if decision == "validate":
        print("    1. Pre-register the top 1-3 nodes in the journal (expected return, DD, rules)")
        print(f"    2. run_node.py --lab {lab} --parent {stats.get('best_parent') or 'root'} "
              f"--dataset validation --change '<same settings, validation window>'")
    elif decision == "grow":
        recoveries = [f for f in (stats.get("best_flags") or [])]
        print(f"    1. grow one branch: run_node.py --lab {lab} "
              f"--parent {stats.get('best_id') or 'root'} --change '<one change>'")
        if recoveries:
            print(f"    2. recovery targets from flags: {', '.join(recoveries)}")
    elif decision in ("hold",):
        print("    1. collect the unmeasured gates listed above, then re-score: "
              f"score.py or run_node.py on a repeat node is not needed — run "
              f"walkforward.py / lookahead-analysis and update discipline.json")
    elif decision in ("kill", "prune"):
        print(f"    1. record the prune in the journal; 2. grow the next branch from "
              f"{stats.get('best_id') or 'root'}")
    else:
        print("    1. run_node.py --parent root --change '<root baseline>'")


if __name__ == "__main__":
    main()