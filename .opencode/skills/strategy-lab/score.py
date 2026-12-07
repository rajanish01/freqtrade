#!/usr/bin/env python3
"""Compute the strategy-lab confidence score from local artifacts.

Standard library only. See scoring.md for the rules this implements.
Usage:
  python score.py --backtest PATH [--dataset research|validation|test]
                  [--stability PATH] [--dryrun PATH] [--discipline PATH]
                  [--tree DIR] [--out PATH] [--label NAME]
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

WEIGHTS = {
    "edge": 25,
    "safety": 20,
    "stability": 20,
    "proof": 10,
    "real_life": 10,
    "health": 10,
    "discipline": 5,
}


def load(path: str | None) -> dict[str, Any]:
    if not path:
        return {}
    p = Path(path)
    if not p.exists():
        raise SystemExit(f"missing file: {p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"expected a JSON object in {p}")
    return data


def backtest_metrics(raw: dict[str, Any], dataset: str | None = None) -> dict[str, Any]:
    """Pull numbers from a Freqtrade backtest result JSON."""
    metadata = raw.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}

    if "strategy" in raw and isinstance(raw["strategy"], dict):
        strategies = raw["strategy"]
        strat = strategies.get(metadata.get("active_strategy", ""))
        if not isinstance(strat, dict):
            strat = next((v for v in strategies.values() if isinstance(v, dict)), {})
    else:
        strat = raw

    trades = strat.get("trades") or []
    wins = [t for t in trades if float(t.get("profit_abs") or 0) > 0]
    losses = [t for t in trades if float(t.get("profit_abs") or 0) < 0]
    gross_win = sum(float(t.get("profit_abs") or 0) for t in wins)
    gross_loss = abs(sum(float(t.get("profit_abs") or 0) for t in losses))

    profit_factor = strat.get("profit_factor")
    if profit_factor is None:
        profit_factor = gross_win / gross_loss if gross_loss > 0 else (99.0 if gross_win > 0 else 0.0)

    expectancy_ratio = strat.get("expectancy_ratio")
    if expectancy_ratio is None:
        n = len(trades)
        if n:
            mean = sum(float(t.get("profit_ratio") or 0) for t in trades) / n
            sd = (sum((float(t.get("profit_ratio") or 0) - mean) ** 2 for t in trades) / n) ** 0.5
            expectancy_ratio = mean / sd if sd > 0 else (99.0 if mean > 0 else 0.0)
        else:
            expectancy_ratio = 0.0

    total_return = strat.get("profit_total")
    if total_return is None:
        start = float(strat.get("starting_balance") or 0)
        end = float(strat.get("final_balance") or 0)
        total_return = (end - start) / start if start else 0.0

    max_dd = strat.get("max_drawdown")
    if max_dd is None:
        max_dd = strat.get("max_relative_drawdown") or 0.0

    calmar = strat.get("calmar")
    if calmar is None and max_dd:
        calmar = total_return / max_dd

    p_value = strat.get("p_value")
    if p_value is None and len(trades) >= 2:
        n = len(trades)
        mean = sum(float(t.get("profit_ratio") or 0) for t in trades) / n
        sd = (sum((float(t.get("profit_ratio") or 0) - mean) ** 2 for t in trades) / (n - 1)) ** 0.5
        if sd > 0:
            z = abs(mean) / (sd / math.sqrt(n))
            p_value = math.erfc(z / math.sqrt(2))
        else:
            p_value = 0.0 if mean > 0 else 1.0
    if p_value is None:
        p_value = 1.0

    chosen_dataset = dataset or raw.get("dataset") or strat.get("dataset") or "research"

    return {
        "trades": int(strat.get("total_trades") or len(trades)),
        "profit_factor": float(profit_factor),
        "expectancy_ratio": float(expectancy_ratio),
        "total_return": float(total_return),
        "max_drawdown": float(max_dd),
        "calmar": float(calmar or 0),
        "p_value": float(p_value),
        "dataset": chosen_dataset,
        "strategy_name": strat.get("strategy_name") or metadata.get("active_strategy") or "unknown",
    }


def band(value: float, steps: list[tuple[float, float]]) -> float:
    """First threshold the value reaches, highest score first."""
    for threshold, score in steps:
        if value >= threshold:
            return float(score)
    return 0.0


def score_buckets(
    bt: dict[str, Any],
    stability: dict[str, Any],
    dry: dict[str, Any],
    discipline: dict[str, Any],
    plateau_ok: bool | None,
) -> dict[str, float]:
    trades = bt["trades"]

    pf_points = band(bt["profit_factor"], [(2.0, 12), (1.5, 9), (1.3, 6), (1.1, 3)])
    exp_points = band(bt["expectancy_ratio"], [(0.30, 8), (0.10, 6), (0.000001, 3)])
    if trades < 20:
        pf_points = min(pf_points, 6.0)
        exp_points = min(exp_points, 3.0)
    if trades < 10:
        pf_points = min(pf_points, 3.0)
        exp_points = min(exp_points, 1.0)
    edge = pf_points + exp_points + band(bt["total_return"], [(0.15, 5), (0.05, 4), (0.000001, 2)])

    dd = bt["max_drawdown"]
    safety = (
        band(-dd, [(-0.05, 10), (-0.10, 8), (-0.15, 5), (-0.20, 2)])
        + band(bt["calmar"], [(2.0, 10), (1.0, 7), (0.5, 4), (0.000001, 2)])
    )

    wf = stability.get("walkforward_positive_pct")
    pp = stability.get("pairs_positive_pct")
    if plateau_ok is None:
        plateau_ok = stability.get("plateau_ok") is True
    stability_score = (
        band(wf if wf is not None else -1, [(70, 5), (50, 4), (30, 2)])
        + band(pp if pp is not None else -1, [(70, 5), (50, 4), (30, 2)])
        + (5.0 if plateau_ok else 0.0)
        + (5.0 if stability.get("fee_double_ok") is True else 0.0)
    )

    proof = band(trades, [(200, 5), (100, 4), (50, 2)])
    if bt["expectancy_ratio"] > 0 and bt["profit_factor"] > 1:
        p_points = band(-float(bt["p_value"]), [(-0.01, 5), (-0.05, 3), (-0.10, 1)])
        proof += min(p_points, 2.0) if trades < 20 else p_points

    fill = dry.get("fill_rate")
    slip = dry.get("slippage_pct")
    timeout = dry.get("timeout_rate")
    match = dry.get("profit_match_ratio")
    real_life = (
        band(fill if fill is not None else -1, [(90, 2.5), (75, 2), (60, 1)])
        + band(-(slip if slip is not None else 99), [(-0.1, 2.5), (-0.3, 2), (-0.5, 1)])
        + band(-(timeout if timeout is not None else 99), [(-2, 2.5), (-5, 2), (-10, 1)])
        + (2.5 if match is not None and 0.8 <= match <= 1.2 else
           2.0 if match is not None and 0.6 <= match <= 1.4 else
           1.0 if match is not None and 0.4 <= match <= 1.6 else 0.0)
    )

    uptime = dry.get("uptime_pct")
    errors = dry.get("error_count")
    health = (
        band(uptime if uptime is not None else -1, [(99, 2.5), (95, 2), (90, 1)])
        + (2.5 if errors == 0 else 2.0 if errors in (1, 2) else 1.0 if errors in (3, 4, 5) else 0.0)
        + (2.5 if dry.get("loop_lag_ok") is True else 0.0)
        + (2.5 if dry.get("data_gaps") is False else 0.0)
    )

    checks = ["lookahead_check", "recursive_check", "holdout_locked", "one_change_per_run"]
    discipline_score = sum(1.25 for key in checks if discipline.get(key) is True)

    return {
        "edge": edge,
        "safety": safety,
        "stability": stability_score,
        "proof": proof,
        "real_life": real_life,
        "health": health,
        "discipline": discipline_score,
    }


def analyze_tree(folder: str | None, dataset: str | None) -> dict[str, Any]:
    if not folder:
        return {}
    files = sorted(Path(folder).glob("*.json"))
    scores: list[float] = []
    for file in files:
        raw = load(str(file))
        if isinstance(raw.get("score"), (int, float)):
            scores.append(float(raw["score"]))
            continue
        bt = backtest_metrics(raw, dataset)
        buckets = score_buckets(bt, {}, {}, {}, None)
        scores.append(sum(buckets[k] * WEIGHTS[k] / 100 for k in WEIGHTS))
    if not scores:
        return {}

    best = max(scores)
    plateau_width = sum(1 for score in scores if score >= best - 5) / len(scores)
    half = len(scores) // 2
    first = sum(scores[:half]) / half if half else 0.0
    second = sum(scores[-half:]) / half if half else 0.0

    if len(scores) < 4:
        trend = "insufficient"
    elif second > first + 2:
        trend = "improving"
    elif first > second + 2:
        trend = "declining"
    else:
        trend = "flat"

    if plateau_width >= 0.6 and best >= 75:
        suggestion = "validate and consider paper trade"
    elif trend == "declining":
        suggestion = "prune weak branches"
    else:
        suggestion = "grow promising branches"

    return {
        "nodes": len(scores),
        "best_score": round(best, 1),
        "plateau_width": round(plateau_width, 2),
        "plateau_ok": plateau_width >= 0.30,
        "trend": trend,
        "score_spread": round(max(scores) - min(scores), 1),
        "suggestion": suggestion,
    }


def find_flags(
    bt: dict[str, Any],
    dry: dict[str, Any],
    measured: dict[str, bool],
) -> tuple[list[str], list[dict[str, Any]]]:
    absolute: list[str] = []
    flags: list[dict[str, Any]] = []

    if bt["max_drawdown"] > 0.25:
        flags.append({
            "name": "high_drawdown",
            "detail": f"max drawdown {bt['max_drawdown']:.0%} > 25%",
            "recoverable": True,
            "recovery": ["lower leverage", "wider ATR stop", "regime filter", "smaller stake", "drop bad pairs"],
        })
    if bt["profit_factor"] < 1.1 and bt["trades"] >= 20:
        flags.append({
            "name": "weak_edge",
            "detail": f"profit factor {bt['profit_factor']:.2f} < 1.1",
            "recoverable": True,
            "recovery": ["change entry logic", "change exit logic", "check fees and slippage"],
        })
    if bt["dataset"] == "test" and bt["expectancy_ratio"] <= 0:
        flags.append({
            "name": "test_failed",
            "detail": "expectancy <= 0 on the locked newest data",
            "recoverable": False,
            "recovery": ["shelve this strategy for this window", "collect a new untouched window"],
        })
    if bt["trades"] < 50:
        flags.append({
            "name": "low_trade_count",
            "detail": f"only {bt['trades']} trades",
            "recoverable": True,
            "recovery": ["longer timerange", "more pairs", "looser but sensible entry rule"],
        })
    timeout = dry.get("timeout_rate")
    if timeout is not None and timeout > 15:
        flags.append({
            "name": "execution_drag",
            "detail": f"unfilled order rate {timeout:.1f}% > 15%",
            "recoverable": True,
            "recovery": ["order type", "entry and exit pricing", "unfilledtimeout"],
        })
    if not measured["stability"]:
        flags.append({
            "name": "stability_unmeasured",
            "detail": "no stability checks recorded",
            "recoverable": True,
            "recovery": ["walk-forward", "pair consistency", "doubled fee", "plateau check"],
        })
    if not measured["real_life"]:
        flags.append({
            "name": "paper_unmeasured",
            "detail": "no dry-run summary recorded",
            "recoverable": True,
            "recovery": ["run a paper trade"],
        })
    if not measured["discipline"]:
        flags.append({
            "name": "discipline_unmeasured",
            "detail": "no discipline record",
            "recoverable": True,
            "recovery": ["record lookahead, recursive, holdout and one-change checks"],
        })
    return absolute, flags


def missing_points(stability: dict[str, Any], tree: dict[str, Any], measured: dict[str, bool]) -> float:
    """Estimate points available from items that have not been measured yet."""
    points = 0.0
    if not measured["stability"]:
        points += WEIGHTS["stability"] * 0.5
    else:
        if stability.get("walkforward_positive_pct") is None:
            points += 5.0
        if stability.get("pairs_positive_pct") is None:
            points += 5.0
        if not tree and stability.get("plateau_ok") is None:
            points += 5.0
        if stability.get("fee_double_ok") is None:
            points += 5.0
    if not measured["real_life"]:
        points += WEIGHTS["real_life"] * 0.5
    if not measured["health"]:
        points += WEIGHTS["health"] * 0.5
    if not measured["discipline"]:
        points += WEIGHTS["discipline"] * 0.5
    return points


def band_name(score: float, absolute: list[str]) -> str:
    if absolute:
        return "invalid — process stop"
    if score < 40:
        return "weak or unmeasured — grow a recovery branch or change the thesis"
    if score < 60:
        return "needs work — change one thing in the tree"
    if score < 75:
        return "promising — confirm on validation and grow the plateau"
    if score < 85:
        return "paper trade — dry run and review"
    if score < 93:
        return "strong — ask user before tiny live test"
    return "very strong — scale slowly"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backtest", required=True)
    ap.add_argument("--dataset", choices=["research", "validation", "test"])
    ap.add_argument("--stability")
    ap.add_argument("--dryrun")
    ap.add_argument("--discipline")
    ap.add_argument("--tree")
    ap.add_argument("--out")
    ap.add_argument("--label", default="")
    args = ap.parse_args()

    bt = backtest_metrics(load(args.backtest), args.dataset)
    stability = load(args.stability)
    dry = load(args.dryrun)
    discipline = load(args.discipline)

    tree = analyze_tree(args.tree, args.dataset)
    plateau_ok = tree.get("plateau_ok") if tree else None

    measured = {
        "edge": True,
        "safety": True,
        "proof": True,
        "stability": bool(args.stability or tree),
        "real_life": bool(args.dryrun),
        "health": bool(args.dryrun),
        "discipline": bool(args.discipline),
    }
    buckets = score_buckets(bt, stability, dry, discipline, plateau_ok)
    if not measured["discipline"]:
        buckets["discipline"] = 0.0
    raw_total = sum(buckets[k] * WEIGHTS[k] / 100 for k in WEIGHTS)

    absolute: list[str] = []
    if discipline.get("lookahead_check") is False or stability.get("lookahead_fail") is True:
        absolute.append("lookahead_failed")
    if discipline.get("holdout_locked") is False or stability.get("holdout_peeked") is True:
        absolute.append("holdout_peeked")

    _, flags = find_flags(bt, dry, measured)

    if absolute:
        total = 0.0
        potential = 0.0
    else:
        total = round(raw_total, 1)
        unmeasured = missing_points(stability, tree, measured)
        measurement_flags = {"stability_unmeasured", "paper_unmeasured", "discipline_unmeasured"}
        recoverable = sum(
            1 for flag in flags
            if flag["recoverable"] and flag["name"] not in measurement_flags
        )
        potential = round(min(100.0, raw_total + unmeasured + 5.0 * recoverable), 1)

    out = {
        "label": args.label or bt["strategy_name"],
        "score": total,
        "potential_score": potential,
        "band": band_name(total, absolute),
        "buckets": {k: round(v, 2) for k, v in buckets.items()},
        "measured": measured,
        "flags": flags,
        "absolute_stops": absolute,
        "pattern": tree,
        "raw_score": round(raw_total, 1),
        "metrics": bt,
        "inputs": {
            "backtest": args.backtest,
            "dataset": args.dataset,
            "stability": args.stability,
            "dryrun": args.dryrun,
            "discipline": args.discipline,
            "tree": args.tree,
        },
    }

    if args.out:
        p = Path(args.out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    print(f"{out['label']}: {total}/100 (potential {potential}) — {out['band']}")
    for key, value in buckets.items():
        mark = "" if measured[key] else " [not measured]"
        print(f"  {key:10s} {value:5.1f} / {WEIGHTS[key]}{mark}")
    if flags:
        print("  FLAGS: " + ", ".join(f["name"] for f in flags))
    if absolute:
        print("  ABSOLUTE STOPS: " + ", ".join(absolute))
    if tree:
        print(f"  PATTERN: {tree['trend']}, plateau {tree['plateau_width']:.0%}, {tree['suggestion']}")
    if args.out:
        print(f"  saved: {args.out}")


if __name__ == "__main__":
    main()
