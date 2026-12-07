#!/usr/bin/env python3
"""Compute the strategy-lab confidence score from local artifacts.

Standard library only. See scoring.md for the rules this implements.
Usage:
  python score.py --backtest PATH [--stability PATH] [--dryrun PATH]
                  [--discipline PATH] [--out PATH] [--label NAME]
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any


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


def backtest_metrics(raw: dict[str, Any]) -> dict[str, Any]:
    """Pull numbers from a Freqtrade backtest result JSON."""
    if "strategy" in raw and isinstance(raw["strategy"], dict):
        strategies = raw["strategy"]
        strat = strategies.get(raw.get("metadata", {}).get("active_strategy") or "")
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

    return {
        "trades": int(strat.get("total_trades") or len(trades)),
        "profit_factor": float(profit_factor),
        "expectancy_ratio": float(expectancy_ratio),
        "total_return": float(total_return),
        "max_drawdown": float(max_dd),
        "calmar": float(calmar or 0),
        "p_value": float(p_value),
        "dataset": raw.get("dataset") or strat.get("dataset") or "research",
        "strategy_name": strat.get("strategy_name") or raw.get("metadata", {}).get("active_strategy") or "unknown",
    }


def band(value: float, steps: list[tuple[float, float]]) -> float:
    """First threshold the value reaches, highest score first."""
    for threshold, score in steps:
        if value >= threshold:
            return float(score)
    return 0.0


def score_bucket(bt: dict[str, Any], stability: dict[str, Any], dry: dict[str, Any], discipline: dict[str, Any]) -> dict[str, float]:
    edge = (
        band(bt["profit_factor"], [(2.0, 12), (1.5, 9), (1.3, 6), (1.1, 3)])
        + band(bt["expectancy_ratio"], [(0.30, 8), (0.10, 6), (0.000001, 3)])
        + band(bt["total_return"], [(0.15, 5), (0.05, 4), (0.000001, 2)])
    )

    dd = bt["max_drawdown"]
    safety = (
        band(-dd, [(-0.05, 10), (-0.10, 8), (-0.15, 5), (-0.20, 2)])
        + band(bt["calmar"], [(2.0, 10), (1.0, 7), (0.5, 4), (0.000001, 2)])
    )

    wf = stability.get("walkforward_positive_pct")
    pp = stability.get("pairs_positive_pct")
    stab = (
        band(wf if wf is not None else -1, [(70, 5), (50, 4), (30, 2)])
        + band(pp if pp is not None else -1, [(70, 5), (50, 4), (30, 2)])
        + (5.0 if stability.get("plateau_ok") is True else 0.0)
        + (5.0 if stability.get("fee_double_ok") is True else 0.0)
    )

    proof = (
        band(bt["trades"], [(200, 5), (100, 4), (50, 2)])
        + band(-float(bt["p_value"]), [(-0.01, 5), (-0.05, 3), (-0.10, 1)])
    )

    fill = dry.get("fill_rate")
    slip = dry.get("slippage_pct")
    timeout = dry.get("timeout_rate")
    match = dry.get("profit_match_ratio")
    real = (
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
    disc = sum(1.25 for key in checks if discipline.get(key) is True)

    return {
        "edge": edge,
        "safety": safety,
        "stability": stab,
        "proof": proof,
        "real_life": real,
        "health": health,
        "discipline": disc,
    }


def apply_caps(total: float, bt: dict[str, Any], stability: dict[str, Any], dry: dict[str, Any], discipline: dict[str, Any]) -> tuple[float, list[str]]:
    caps: list[str] = []
    if discipline.get("lookahead_check") is False or stability.get("lookahead_fail") is True:
        total, _ = min(total, 35.0), caps.append("lookahead check failed")
    if bt["dataset"] == "test" and bt["expectancy_ratio"] <= 0:
        total, _ = min(total, 30.0), caps.append("expectancy <= 0 on locked newest data")
    if bt["max_drawdown"] > 0.25:
        total, _ = min(total, 55.0), caps.append("max drawdown > 25%")
    if discipline.get("holdout_locked") is False:
        total, _ = min(total, 60.0), caps.append("holdout data peeked at early")
    timeout = dry.get("timeout_rate")
    if timeout is not None and timeout > 15:
        total, _ = min(total, 70.0), caps.append("paper-trade unfilled order rate > 15%")
    return round(total, 1), caps


def band_name(score: float) -> str:
    if score < 40:
        return "weak — drop or change the thesis"
    if score < 60:
        return "needs work — change one rule and retry"
    if score < 75:
        return "promising — narrow tuning, then re-score"
    if score < 85:
        return "paper trade — dry run and review"
    if score < 93:
        return "strong — ask user before tiny live test"
    return "very strong — scale slowly"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backtest", required=True)
    ap.add_argument("--stability")
    ap.add_argument("--dryrun")
    ap.add_argument("--discipline")
    ap.add_argument("--out")
    ap.add_argument("--label", default="")
    args = ap.parse_args()

    bt = backtest_metrics(load(args.backtest))
    stability = load(args.stability)
    dry = load(args.dryrun)
    discipline = load(args.discipline)

    buckets = score_bucket(bt, stability, dry, discipline)
    weights = {"edge": 25, "safety": 20, "stability": 20, "proof": 10,
               "real_life": 10, "health": 10, "discipline": 5}
    raw_total = sum(buckets[k] * weights[k] / 100 for k in weights)
    total, caps = apply_caps(raw_total, bt, stability, dry, discipline)

    out = {
        "label": args.label or bt["strategy_name"],
        "score": total,
        "band": band_name(total),
        "buckets": {k: round(v, 2) for k, v in buckets.items()},
        "caps": caps,
        "raw_score_before_caps": round(raw_total, 1),
        "metrics": bt,
        "inputs": {
            "backtest": args.backtest,
            "stability": args.stability,
            "dryrun": args.dryrun,
            "discipline": args.discipline,
        },
    }

    if args.out:
        p = Path(args.out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    print(f"{out['label']}: {total}/100 — {out['band']}")
    for key, value in buckets.items():
        print(f"  {key:10s} {value:5.1f} / {weights[key]}")
    if caps:
        print("  CAPS: " + "; ".join(caps))
    if args.out:
        print(f"  saved: {args.out}")


if __name__ == "__main__":
    main()
