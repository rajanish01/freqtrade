#!/usr/bin/env python3
"""Append runs to the strategy-lab trial ledger.

Every backtest, hyperopt epoch, sieve combination and FreqAI run counts as a
trial. score.py reads this file to compute the Deflated Sharpe Ratio.

Usage:
  trial_log.py add --lab user_data/strategy_lab/<name> --id n001 \
      --kind backtest --result-file backtests/result.json --sharpe 0.25 \
      --note "drop BTC"
  trial_log.py add --lab ... --id h001 --kind hyperopt --count 100 \
      --sharpe 0.91 --note "SharpeDaily, 100 epochs"
  trial_log.py list --lab ...
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

KINDS = {"backtest", "hyperopt", "freqai", "sieve", "manual"}


def ledger_path(lab: str) -> Path:
    return Path(lab) / "trials.json"


def read_ledger(path: Path) -> dict:
    if not path.exists():
        return {"trials": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        data = {"trials": data}
    if not isinstance(data, dict) or not isinstance(data.get("trials"), list):
        raise SystemExit(f"bad trial ledger: {path}")
    return data


def write_ledger(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def cmd_add(args: argparse.Namespace) -> None:
    path = ledger_path(args.lab)
    data = read_ledger(path)
    trials = data["trials"]

    if any(str(t.get("id")) == args.id for t in trials) and not args.force:
        raise SystemExit(f"trial id already exists: {args.id} (use --force to add anyway)")

    entry = {
        "id": args.id,
        "kind": args.kind,
        "count": max(1, int(args.count)),
        "note": args.note or "",
        "added_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    if args.result_file:
        entry["result_file"] = args.result_file
    if args.sharpe is not None:
        entry["sharpe"] = float(args.sharpe)
    if args.sharpes:
        entry["sharpes"] = [float(x) for x in args.sharpes]
    trials.append(entry)
    write_ledger(path, data)

    total = sum(max(1, int(t.get("count", 1))) for t in trials)
    print(f"logged {args.id} ({args.kind}, count {entry['count']}); ledger now {total} trials")
    print(f"saved: {path}")


def cmd_list(args: argparse.Namespace) -> None:
    path = ledger_path(args.lab)
    data = read_ledger(path)
    trials = data["trials"]
    total = sum(max(1, int(t.get("count", 1))) for t in trials)
    print(f"{path}: {len(trials)} entries, {total} trials")
    for trial in trials:
        print(
            f"  {trial.get('id'):>8}  {trial.get('kind', 'backtest'):>9}  "
            f"count={trial.get('count', 1):>4}  sharpe={trial.get('sharpe', '-')}"
        )


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add")
    add.add_argument("--lab", required=True)
    add.add_argument("--id", required=True)
    add.add_argument("--kind", choices=sorted(KINDS), default="backtest")
    add.add_argument("--count", type=int, default=1, help="epochs or combinations")
    add.add_argument("--sharpe", type=float)
    add.add_argument("--sharpes", nargs="*", type=float)
    add.add_argument("--result-file")
    add.add_argument("--note")
    add.add_argument("--force", action="store_true")
    add.set_defaults(func=cmd_add)

    ls = sub.add_parser("list")
    ls.add_argument("--lab", required=True)
    ls.set_defaults(func=cmd_list)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
