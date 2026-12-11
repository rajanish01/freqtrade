#!/usr/bin/env python3
"""Materialize a hyperopt winner as one tree node (discovery -> evidence).

Hyperopt is discovery (freqtrade-toolbox.md §3): the winning parameters must be
baked into a strategy file and re-backtested with detail, protections and a note
before they count as anything. This script does the mechanical part:

  1. read the winning epoch (`--params` JSON file, or `hyperopt-show
     --print-json --best` on a `--hyperopt-filename` pickle),
  2. copy the strategy to user_data/strategies/<Name>H<node>.py with those
     parameters baked in (same class-attribute injection the sieve uses),
  3. hand the copy to run_node.py, which lints, backtests, checks lookahead,
     scores, logs the trial and writes the node file.

The hyperopt epochs themselves are trials too and are NOT logged here — this
script prints the trial_log.py command for them (every epoch counts).

One node, one change: by default only buy/sell params are applied. Use
--space roi|stoploss|trailing|all to bake other hyperopt spaces as separate
nodes.

Usage:
  python hyperopt_apply.py --lab user_data/strategy_lab/<name> \
      --parent n004 --strategy FundingFade \
      --hyperopt-filename user_data/hyperopt_results/hyperopt_results_....pickle \
      --epochs 100 --space buy
  python hyperopt_apply.py --lab ... --parent n004 --strategy X \
      --params best-params.json --dry-run

Exit codes: 0 = node recorded, 2 = refused or a step failed.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SKILL_DIR))

import sieve  # noqa: E402  (local skill module: parameter injection)

SPACE_PARAM_KEYS = {
    "buy": ("params",),
    "sell": ("params",),
    "buy+sell": ("params",),
    "roi": ("minimal_roi",),
    "stoploss": ("stoploss",),
    "trailing": ("trailing", "trailing_stop", "trailing_stop_positive",
                 "trailing_stop_positive_offset", "trailing_only_offset_is_reached"),
    "all": ("params", "minimal_roi", "stoploss", "trailing"),
}


def read_params_exports(text: str) -> dict[str, Any]:
    """Parse the JSON object hyperopt-show --print-json prints."""
    data = json.loads(text)
    if not isinstance(data, dict):
        raise SystemExit(f"expected a JSON object with 'params', got {type(data).__name__}")
    return data


def select_params(exported: dict[str, Any], space: str) -> dict[str, Any]:
    keys = SPACE_PARAM_KEYS.get(space)
    if keys is None:
        raise SystemExit(f"unknown space {space!r}; choose from {sorted(SPACE_PARAM_KEYS)}")
    chosen: dict[str, Any] = {}
    for key in keys:
        value = exported.get(key)
        if value is None:
            continue
        if key == "params":
            if isinstance(value, dict):
                chosen.update(value)
        else:
            chosen[key] = value
    if not chosen:
        raise SystemExit(f"no parameters found for space {space!r} in the export")
    return chosen


def rename_class(source: str, old: str, new: str) -> str:
    pattern = re.compile(rf"^class\s+{re.escape(old)}\s*\(", re.MULTILINE)
    if not pattern.search(source):
        raise SystemExit(f"class {old} not found in the strategy source")
    return pattern.sub(f"class {new}(", source, count=1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab", required=True)
    ap.add_argument("--parent", required=True)
    ap.add_argument("--strategy", required=True, help="source strategy class name")
    ap.add_argument("--node", help="node id; default: next nNNN in the tree")
    ap.add_argument("--params", help="JSON file with the exported hyperopt parameters")
    ap.add_argument("--hyperopt-filename", help="pickle to read via hyperopt-show --print-json")
    ap.add_argument("--space", default="buy", choices=sorted(SPACE_PARAM_KEYS))
    ap.add_argument("--epochs", type=int, default=0,
                    help="hyperopt epochs behind this winner (for the trial-log reminder)")
    ap.add_argument("--freqtrade", default=".venv/bin/freqtrade")
    ap.add_argument("--dataset", choices=["research", "validation", "test"])
    ap.add_argument("--timerange")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--timeout", type=int, default=7200)
    args = ap.parse_args()

    source_path = Path("user_data/strategies") / f"{args.strategy}.py"
    if not source_path.exists():
        raise SystemExit(f"strategy file not found: {source_path}")

    if args.params:
        exported = read_params_exports(Path(args.params).read_text(encoding="utf-8"))
        provenance = f"params file {args.params}"
    elif args.hyperopt_filename:
        cmd = [str(Path(args.freqtrade).resolve()), "hyperopt-show",
               "--hyperopt-filename", args.hyperopt_filename,
               "--best", "--print-json", "--no-color"]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, timeout=600)
        if proc.returncode != 0:
            raise SystemExit(f"hyperopt-show failed: {proc.stderr.strip()[-400:]}")
        exported = read_params_exports(proc.stdout)
        provenance = f"hyperopt {args.hyperopt_filename} (--best)"
    else:
        raise SystemExit("give --params <json> or --hyperopt-filename <pickle>")

    params = select_params(exported, args.space)

    # node id: same numbering as run_node (nNNN in the lab tree)
    lab = Path(args.lab)
    nodes_dir = lab / "tree" / "nodes"
    node = args.node
    if not node:
        best = 0
        for path in nodes_dir.glob("n*.json"):
            match = re.fullmatch(r"n(\d+)", path.stem)
            if match:
                best = max(best, int(match.group(1)))
        node = f"n{best + 1:03d}"
    variant = f"{args.strategy}H{node.lstrip('n')}"
    variant_path = Path("user_data/strategies") / f"{variant}.py"

    change = (f"apply hyperopt {args.space} params ({len(params)} values) "
              f"from {provenance}")
    print(f"node {node}: {change}")
    print(f"  variant strategy: {variant_path}")
    for key, value in sorted(params.items()):
        print(f"    {key} = {value}")

    if args.dry_run:
        print(f"  would then run run_node.py --lab {lab} --node {node} "
              f"--parent {args.parent} --strategy {variant} --change '<the change above>'")
        print("dry run: nothing executed")
        return

    if variant_path.exists() and not args.force:
        raise SystemExit(f"{variant_path} exists; use --node <free id> or --force")

    source = source_path.read_text(encoding="utf-8")
    source = rename_class(source, args.strategy, variant)
    patched, applied, warnings = sieve.patch_strategy(source, variant, params)
    for warning in warnings:
        print(f"  WARNING: {warning}")
    variant_path.parent.mkdir(parents=True, exist_ok=True)
    variant_path.write_text(patched, encoding="utf-8")

    # keep an export of what was applied next to the node record
    nodes_dir.mkdir(parents=True, exist_ok=True)
    (nodes_dir / f"{node}.hyperopt-params.json").write_text(
        json.dumps({"node": node, "space": args.space, "provenance": provenance,
                    "params": params, "applied_as": applied,
                    "variant": variant, "source": args.strategy}, indent=2) + "\n",
        encoding="utf-8",
    )

    cmd = [sys.executable, str(SKILL_DIR / "run_node.py"),
           "--lab", str(lab), "--node", node, "--parent", args.parent,
           "--strategy", variant, "--change", change, "--force",
           "--timeout", str(args.timeout)]
    if args.dataset:
        cmd += ["--dataset", args.dataset]
    if args.timerange:
        cmd += ["--timerange", args.timerange]
    print("  running the node (lint, backtest, lookahead, score, trials) ...")
    proc = subprocess.run(cmd, timeout=args.timeout)
    if proc.returncode != 0:
        print(f"run_node.py exited {proc.returncode}; the variant stays at {variant_path}")
        raise SystemExit(2)

    print()
    print("REMINDER — the hyperopt search itself counts as trials. Log the epochs "
          "(if not already logged):")
    sharpe_note = " --sharpe <best-sharpe>" if args.epochs else ""
    print(f"  .venv/bin/python .opencode/skills/strategy-lab/trial_log.py add "
          f"--lab {lab} --id h-{node.lstrip('n')} --kind hyperopt "
          f"--count {max(1, args.epochs)}{sharpe_note} --note \"hyperopt {args.space} for node {node}\"")
    print(f"  variant strategy kept at {variant_path} (it is the node's evidence, "
          f"not a new thesis)")


if __name__ == "__main__":
    main()