#!/usr/bin/env python3
"""Compute the strategy-lab score, gates and decision from local artifacts.

Standard library only. See scoring.md for the rules this implements.

Usage:
  python score.py --backtest PATH [--dataset research|validation|test]
                  [--stage research|validation|paper|live]
                  [--stability PATH] [--dryrun PATH] [--discipline PATH]
                  [--tree DIR] [--benchmark PATH] [--meta PATH]
                  [--detail 5m] [--trials N] [--trial-sharpes PATH]
                  [--benchmark-family directional|market_neutral]
                  [--out PATH] [--label NAME]
"""
from __future__ import annotations

import argparse
import json
import math
import shlex
import sys
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

SCORING_VERSION = "2.1.0"

BENCHMARK_FAMILIES = ("directional", "market_neutral")


def skill_version() -> str:
    version_file = Path(__file__).resolve().parent / "VERSION"
    try:
        return version_file.read_text(encoding="utf-8").strip()
    except OSError:
        return "2.0.0"


WEIGHTS = {
    "edge": 25,
    "safety": 20,
    "stability": 20,
    "proof": 10,
    "real_life": 10,
    "health": 10,
    "discipline": 5,
}

GATE_ORDER = [
    "lookahead",
    "recursive",
    "holdout",
    "selection",
    "benchmark",
    "stability",
    "funding",
    "execution",
    "process",
]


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


def load_result(path: str | Path) -> dict[str, Any]:
    """Load a Freqtrade result JSON, from a plain file or a result zip."""
    p = Path(path)
    if p.suffix == ".zip":
        with zipfile.ZipFile(p) as zf:
            names = [
                n
                for n in zf.namelist()
                if n.endswith(".json")
                and not n.endswith("_config.json")
                and not n.endswith(".meta.json")
            ]
            if not names:
                raise SystemExit(f"no result json inside {p}")
            with zf.open(names[0]) as fh:
                data = json.load(fh)
    else:
        data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"expected a JSON object in {p}")
    return data


def pick_strategy(raw: dict[str, Any]) -> dict[str, Any]:
    metadata = raw.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    if "strategy" in raw and isinstance(raw["strategy"], dict):
        strategies = raw["strategy"]
        strat = strategies.get(metadata.get("active_strategy", ""))
        if not isinstance(strat, dict):
            strat = next((v for v in strategies.values() if isinstance(v, dict)), {})
        return strat
    return raw


def parse_date(value: Any) -> date | None:
    if not value:
        return None
    text = str(value)
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            return None


def daily_returns(trades: list[dict[str, Any]], starting_balance: float) -> list[float]:
    pnl: dict[date, float] = {}
    for trade in trades:
        day = parse_date(trade.get("close_date") or trade.get("open_date"))
        if day is None:
            continue
        pnl[day] = pnl.get(day, 0.0) + float(trade.get("profit_abs") or 0.0)
    if not pnl:
        return []
    start, end = min(pnl), max(pnl)
    balance = starting_balance if starting_balance else 1.0
    days = (end - start).days + 1
    return [pnl.get(start + timedelta(days=i), 0.0) / balance for i in range(days)]


def moments(values: list[float]) -> tuple[float, float, float]:
    """Return (skewness, Pearson kurtosis, sample standard deviation)."""
    n = len(values)
    if n < 2:
        return 0.0, 0.0, 0.0
    mean = sum(values) / n
    var_pop = sum((x - mean) ** 2 for x in values) / n
    sd_pop = math.sqrt(var_pop)
    if sd_pop == 0:
        return 0.0, 0.0, 0.0
    skew = sum((x - mean) ** 3 for x in values) / n / sd_pop**3
    kurt = sum((x - mean) ** 4 for x in values) / n / sd_pop**4
    sd_sample = math.sqrt(sum((x - mean) ** 2 for x in values) / (n - 1))
    return skew, kurt, sd_sample


def phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def phi_inv(p: float) -> float:
    """Acklam's inverse normal CDF approximation."""
    if p <= 0.0 or p >= 1.0:
        raise ValueError("p must be between 0 and 1")
    a = [
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    ]
    b = [
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    ]
    c = [
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    ]
    d = [
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    ]
    plow = 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (
            (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
            / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
        )
    if p > 1.0 - plow:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        return -(
            (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
            / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
        )
    q = p - 0.5
    r = q * q
    return (
        (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
        / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
    )


def deflated_sharpe(
    sr: float,
    days: int,
    skew: float,
    kurt: float,
    trials: int,
    sigma: float,
) -> dict[str, float] | None:
    if days < 2 or not math.isfinite(sr):
        return None
    if trials < 2 or sigma <= 0:
        sr0 = 0.0
    else:
        gamma = 0.5772156649015329
        sr0 = sigma * (
            (1.0 - gamma) * phi_inv(1.0 - 1.0 / trials)
            + gamma * phi_inv(1.0 - 1.0 / (trials * math.e))
        )
    variance = 1.0 - skew * sr + ((kurt - 1.0) / 4.0) * sr**2
    if variance <= 0:
        variance = 1e-12
    z = (sr - sr0) * math.sqrt(days - 1) / math.sqrt(variance)
    return {
        "sr_per_period": sr,
        "sr_annual": sr * math.sqrt(365.0),
        "sr0": sr0,
        "sr0_annual": sr0 * math.sqrt(365.0),
        "z": z,
        "dsr": phi(z),
        "days": days,
        "trials": trials,
        "sigma": sigma,
    }


def trial_stats(
    tree_dir: str | None,
    current_raw: dict[str, Any],
    trials_override: int | None,
    trial_sharpes_path: str | None,
    trials_file_path: str | None = None,
    current_result_path: str | None = None,
) -> dict[str, Any]:
    sharpes: list[float] = []
    sources: list[str] = []
    entries: dict[str, dict[str, Any]] = {}
    known_ids: set[str] = set()
    known_results: set[str] = set()

    def normalize_result(value: Any, base: Path) -> str | None:
        if not value:
            return None
        text = str(value)
        if any(token in text for token in "*?["):
            return None
        path = Path(text)
        if not path.is_absolute():
            path = base / path
        if not path.exists():
            return None
        try:
            return str(path.resolve())
        except OSError:
            return str(path)

    def add_entry(
        key: str,
        count: int = 1,
        sharpe: float | None = None,
        source: str | None = None,
        kind: str = "backtest",
        note: str = "",
    ) -> None:
        item = entries.get(key)
        if item is None:
            entries[key] = {
                "count": max(1, int(count)),
                "sharpe": sharpe,
                "source": source,
                "kind": kind,
                "note": note,
            }
        else:
            item["count"] = max(item["count"], max(1, int(count)))
            if sharpe is not None and item["sharpe"] is None:
                item["sharpe"] = sharpe
        if sharpe is not None:
            sharpes.append(float(sharpe))
        if source:
            sources.append(source)

    if trials_file_path:
        ledger = Path(trials_file_path)
        if not ledger.exists():
            raw_trials: list[Any] = []
        else:
            raw_trials = json.loads(ledger.read_text(encoding="utf-8"))
        if isinstance(raw_trials, dict):
            raw_trials = raw_trials.get("trials", [])
        if not isinstance(raw_trials, list):
            raise SystemExit("trials file must contain a JSON list or {'trials': [...]}")
        for index, entry in enumerate(raw_trials):
            if not isinstance(entry, dict):
                continue
            key = str(entry.get("id") or entry.get("identifier") or f"trial-{index}")
            known_ids.add(key)
            result_value = entry.get("result_file")
            normalized = normalize_result(result_value, Path(trials_file_path).parent)
            if normalized:
                known_results.add(normalized)
            for extra in entry.get("result_files", []) or []:
                normalized_extra = normalize_result(extra, Path(trials_file_path).parent)
                if normalized_extra:
                    known_results.add(normalized_extra)
            key = f"{key}|{index}"
            count = entry.get("count") or entry.get("epochs") or 1
            sharpe = entry.get("sharpe")
            if sharpe is None:
                sharpe = entry.get("best_sharpe")
            add_entry(
                key,
                count=int(count),
                sharpe=float(sharpe) if sharpe is not None else None,
                source=str(entry.get("result_file") or key),
                kind=str(entry.get("kind") or "backtest"),
                note=str(entry.get("note") or ""),
            )
            for extra in entry.get("sharpes", []) or []:
                try:
                    sharpes.append(float(extra))
                except (TypeError, ValueError):
                    continue

    if trial_sharpes_path:
        raw = json.loads(Path(trial_sharpes_path).read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise SystemExit("--trial-sharpes must contain a JSON list")
        for value in raw:
            sharpes.append(float(value))
            add_entry(f"trial-sharpe-{len(entries)}", 1, float(value), trial_sharpes_path)

    if tree_dir:
        tree = Path(tree_dir)
        for file in sorted(tree.glob("*.json")):
            try:
                node = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            result_file = node.get("result_file")
            key = str(node.get("id") or file.name)
            normalized = normalize_result(result_file, tree.parent.parent)
            if key in known_ids:
                if normalized:
                    known_results.add(normalized)
                continue
            if normalized and normalized in known_results:
                continue
            sharpe = None
            result_path = None
            if result_file:
                result_path = Path(result_file)
                if not result_path.is_absolute():
                    result_path = tree.parent.parent / result_path
                if result_path.exists():
                    try:
                        raw = load_result(result_path)
                        strat = pick_strategy(raw)
                        value = strat.get("sharpe")
                        if value is not None:
                            sharpe = float(value)
                    except (SystemExit, json.JSONDecodeError, OSError):
                        pass
            add_entry(
                key,
                count=1,
                sharpe=sharpe,
                source=str(result_path) if result_path else key,
                kind="backtest",
                note=str(node.get("change") or ""),
            )
            if normalized:
                known_results.add(normalized)

    current_sharpe = pick_strategy(current_raw).get("sharpe")
    current_normalized = normalize_result(current_result_path, Path.cwd())
    current_known = bool(current_normalized and current_normalized in known_results)
    if current_sharpe is not None and not current_known:
        add_entry(
            "current",
            count=1,
            sharpe=float(current_sharpe),
            source="current backtest",
            kind="backtest",
        )

    n_trials = trials_override or max(sum(item["count"] for item in entries.values()), 1)
    sigma = 0.0
    if len(sharpes) >= 2:
        mean = sum(sharpes) / len(sharpes)
        var = sum((x - mean) ** 2 for x in sharpes) / (len(sharpes) - 1)
        sigma = math.sqrt(var) / math.sqrt(365.0)
    return {
        "trials": n_trials,
        "sharpes_found": len(sharpes),
        "sigma_per_period": sigma,
        "sources": sources,
        "entries": list(entries.values()),
    }


def backtest_metrics(raw: dict[str, Any], dataset: str | None = None) -> dict[str, Any]:
    strat = pick_strategy(raw)
    metadata = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}

    trades = strat.get("trades") or []
    wins = [t for t in trades if float(t.get("profit_abs") or 0) > 0]
    losses = [t for t in trades if float(t.get("profit_abs") or 0) < 0]
    gross_win = sum(float(t.get("profit_abs") or 0) for t in wins)
    gross_loss = abs(sum(float(t.get("profit_abs") or 0) for t in losses))
    profit_total_abs = sum(float(t.get("profit_abs") or 0) for t in trades)

    profit_factor = strat.get("profit_factor")
    if profit_factor is None:
        profit_factor = (
            gross_win / gross_loss if gross_loss > 0 else (99.0 if gross_win > 0 else 0.0)
        )

    expectancy_ratio = strat.get("expectancy_ratio")
    if expectancy_ratio is None:
        n = len(trades)
        if n:
            mean = sum(float(t.get("profit_ratio") or 0) for t in trades) / n
            sd = (
                sum(
                    (float(t.get("profit_ratio") or 0) - mean) ** 2
                    for t in trades
                )
                / n
            ) ** 0.5
            expectancy_ratio = mean / sd if sd > 0 else (99.0 if mean > 0 else 0.0)
        else:
            expectancy_ratio = 0.0

    total_return = strat.get("profit_total")
    if total_return is None:
        start = float(strat.get("starting_balance") or 0)
        end = float(strat.get("final_balance") or 0)
        total_return = (end - start) / start if start else 0.0

    max_dd = (
        strat.get("max_drawdown")
        or strat.get("max_relative_drawdown")
        or strat.get("max_drawdown_account")
        or 0.0
    )

    calmar = strat.get("calmar")
    if calmar is None and max_dd:
        calmar = total_return / max_dd

    p_value = strat.get("p_value")
    if p_value is None and len(trades) >= 2:
        n = len(trades)
        mean = sum(float(t.get("profit_ratio") or 0) for t in trades) / n
        sd = (
            sum(
                (float(t.get("profit_ratio") or 0) - mean) ** 2
                for t in trades
            )
            / (n - 1)
        ) ** 0.5
        if sd > 0:
            z = abs(mean) / (sd / math.sqrt(n))
            p_value = math.erfc(z / math.sqrt(2))
        else:
            p_value = 0.0 if mean > 0 else 1.0
    if p_value is None:
        p_value = 1.0

    starting_balance = float(strat.get("starting_balance") or 0)
    returns = daily_returns(trades, starting_balance)
    skew, kurt, sd_sample = moments(returns)
    sr_daily = 0.0
    if returns and sd_sample > 0:
        sr_daily = (sum(returns) / len(returns)) / sd_sample

    funding_seen = any("funding_fees" in t for t in trades)
    funding_fees = sum(float(t.get("funding_fees") or 0) for t in trades)

    chosen_dataset = dataset or raw.get("dataset") or strat.get("dataset") or "research"

    return {
        "trades": int(strat.get("total_trades") or len(trades)),
        "profit_factor": float(profit_factor),
        "expectancy_ratio": float(expectancy_ratio),
        "total_return": float(total_return),
        "profit_total_abs": float(profit_total_abs),
        "gross_profit": float(gross_win),
        "gross_loss": float(gross_loss),
        "max_drawdown": float(max_dd),
        "calmar": float(calmar or 0),
        "p_value": float(p_value),
        "funding_fees": float(funding_fees),
        "funding_seen": bool(funding_seen),
        "daily_returns": len(returns),
        "skew": float(skew),
        "kurtosis": float(kurt),
        "sharpe_daily": float(sr_daily),
        "sharpe_annual": float(sr_daily * math.sqrt(365.0)),
        "dataset": chosen_dataset,
        "strategy_name": strat.get("strategy_name")
        or metadata.get("active_strategy")
        or "unknown",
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
    edge = (
        pf_points
        + exp_points
        + band(bt["total_return"], [(0.15, 5), (0.05, 4), (0.000001, 2)])
    )

    dd = bt["max_drawdown"]
    safety = band(-dd, [(-0.05, 10), (-0.10, 8), (-0.15, 5), (-0.20, 2)]) + band(
        bt["calmar"], [(2.0, 10), (1.0, 7), (0.5, 4), (0.000001, 2)]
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
    p_points = 0.0
    if bt["expectancy_ratio"] > 0 and bt["profit_factor"] > 1:
        p_points = band(-float(bt["p_value"]), [(-0.01, 5), (-0.05, 3), (-0.10, 1)])
        if trades < 20:
            p_points = min(p_points, 2.0)

    dsr = bt.get("dsr")
    if dsr is None:
        significance = p_points
    else:
        dsr_points = band(
            float(dsr),
            [(0.95, 5), (0.90, 3), (0.80, 1)],
        )
        significance = min(p_points, dsr_points)
    proof += significance

    fill = dry.get("fill_rate")
    slip = dry.get("slippage_pct")
    timeout = dry.get("timeout_rate")
    match = dry.get("profit_match_ratio")
    real_life = (
        band(fill if fill is not None else -1, [(90, 2.5), (75, 2), (60, 1)])
        + band(-(slip if slip is not None else 99), [(-0.1, 2.5), (-0.3, 2), (-0.5, 1)])
        + band(-(timeout if timeout is not None else 99), [(-2, 2.5), (-5, 2), (-10, 1)])
        + (
            2.5
            if match is not None and 0.8 <= match <= 1.2
            else 2.0
            if match is not None and 0.6 <= match <= 1.4
            else 1.0
            if match is not None and 0.4 <= match <= 1.6
            else 0.0
        )
    )

    uptime = dry.get("uptime_pct")
    errors = dry.get("error_count")
    health = (
        band(uptime if uptime is not None else -1, [(99, 2.5), (95, 2), (90, 1)])
        + (
            2.5
            if errors == 0
            else 2.0
            if errors in (1, 2)
            else 1.0
            if errors in (3, 4, 5)
            else 0.0
        )
        + (2.5 if dry.get("loop_lag_ok") is True else 0.0)
        + (2.5 if dry.get("data_gaps") is False else 0.0)
    )

    checks = [
        "lookahead_check",
        "recursive_check",
        "holdout_locked",
        "one_change_per_run",
        "preregistered",
    ]
    discipline_score = sum(1.0 for key in checks if discipline.get(key) is True)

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


def gate(status: str, detail: str, recovery: list[str] | None = None) -> dict[str, Any]:
    return {"status": status, "detail": detail, "recovery": recovery or []}


def find_meta_dict(path: str | None, backtest: str) -> dict[str, Any]:
    if path:
        meta_path = Path(path)
    else:
        meta_path = Path(backtest).with_suffix(".meta.json")
    if not meta_path.exists():
        return {}
    try:
        raw = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if isinstance(raw, dict):
        if "timeframe_detail" in raw or "notes" in raw:
            return raw
        for value in raw.values():
            if isinstance(value, dict) and (
                "timeframe_detail" in value or "notes" in value
            ):
                return value
    return {}


def load_benchmark(path: str | None, backtest: str) -> dict[str, Any]:
    candidates: list[Path] = []
    if path:
        candidates.append(Path(path))
    else:
        base = Path(backtest).resolve().parent
        candidates.extend([base / "benchmark.json", base.parent / "benchmark.json"])
    for candidate in candidates:
        if candidate.exists():
            try:
                data = json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(data, dict):
                return data
    return {}


def build_gates(
    bt: dict[str, Any],
    stability: dict[str, Any],
    discipline: dict[str, Any],
    meta: dict[str, Any],
    benchmark: dict[str, Any],
    plateau_ok: bool | None,
    detail_requested: str | None,
    benchmark_family: str = "directional",
) -> dict[str, dict[str, Any]]:
    gates: dict[str, dict[str, Any]] = {}

    lookahead = discipline.get("lookahead_check")
    if lookahead is False or stability.get("lookahead_fail") is True:
        gates["lookahead"] = gate("fail", "lookahead check failed", ["fix the strategy code"])
    elif lookahead is True:
        gates["lookahead"] = gate("pass", "lookahead check clean")
    else:
        gates["lookahead"] = gate("unmeasured", "no lookahead record", ["run lookahead-analysis"])

    recursive = discipline.get("recursive_check")
    if recursive is False:
        gates["recursive"] = gate(
            "fail",
            "recursive analysis failed",
            ["raise startup_candle_count and re-run"],
        )
    elif recursive is True:
        gates["recursive"] = gate("pass", "recursive check clean")
    else:
        gates["recursive"] = gate("unmeasured", "no recursive record", ["run recursive-analysis"])

    holdout = discipline.get("holdout_locked")
    if holdout is False or stability.get("holdout_peeked") is True:
        gates["holdout"] = gate("fail", "holdout was opened too early", ["new untouched window"])
    elif holdout is True:
        gates["holdout"] = gate("pass", "holdout still locked")
    else:
        gates["holdout"] = gate("unmeasured", "no holdout record", ["record holdout status"])

    dsr = bt.get("dsr")
    if dsr is None:
        gates["selection"] = gate(
            "unmeasured",
            "no Deflated Sharpe available",
            ["record all trials", "score the tree"],
        )
    elif dsr >= 0.95:
        gates["selection"] = gate("pass", f"DSR {dsr:.3f}")
    elif dsr >= 0.05:
        gates["selection"] = gate("weak", f"DSR {dsr:.3f}", ["collect more data", "new thesis"])
    else:
        gates["selection"] = gate(
            "fail",
            f"DSR {dsr:.3f} after {bt.get('trials', 1)} trials",
            ["do not validate", "change the thesis"],
        )

    if not benchmark:
        gates["benchmark"] = gate(
            "unmeasured",
            "no benchmark.json",
            ["run walkforward.py"],
        )
    else:
        btc_return = benchmark.get("btc_return")
        btc_calmar = benchmark.get("btc_calmar")
        ret = bt["total_return"]
        calmar = bt["calmar"]
        if btc_return is None or btc_calmar is None:
            gates["benchmark"] = gate("unmeasured", "benchmark missing BTC fields")
        elif benchmark_family == "market_neutral":
            # A dollar-neutral book cannot beat BTC's absolute return in a bull
            # year, so the directional legs are the wrong bar. Market-neutral
            # theses must beat cash (return > 0) and match BTC's risk-adjusted
            # return (Calmar >= BTC Calmar). Evidence: thesis-20261210-cross-
            # funding-carry shelved with +17.9% / Calmar 1.35 vs BTC Calmar
            # 1.13 while "weak" on absolute return.
            ret_ok = ret > 0.0
            calmar_ok = calmar >= float(btc_calmar)
            detail = (
                f"market-neutral: strategy {ret:.1%} vs cash 0.0%; "
                f"Calmar {calmar:.2f} vs BTC {float(btc_calmar):.2f}"
            )
            if ret_ok and calmar_ok:
                gates["benchmark"] = gate("pass", detail)
            elif ret_ok or calmar_ok:
                gates["benchmark"] = gate("weak", detail, ["improve risk-adjusted return"])
            else:
                gates["benchmark"] = gate(
                    "fail",
                    detail,
                    ["change the thesis", "explain why exposure is better"],
                )
        else:
            ret_ok = ret >= float(btc_return)
            calmar_ok = calmar >= float(btc_calmar)
            detail = (
                f"strategy {ret:.1%} vs BTC {float(btc_return):.1%}; "
                f"Calmar {calmar:.2f} vs {float(btc_calmar):.2f}"
            )
            if ret_ok and calmar_ok:
                gates["benchmark"] = gate("pass", detail)
            elif ret_ok or calmar_ok:
                gates["benchmark"] = gate("weak", detail, ["improve risk-adjusted return"])
            else:
                gates["benchmark"] = gate(
                    "fail",
                    detail,
                    ["change the thesis", "explain why exposure is better"],
                )

    wf = stability.get("walkforward_positive_pct")
    pairs = stability.get("pairs_positive_pct")
    fee_double = stability.get("fee_double_ok")
    corr = stability.get("correlation_ok")
    if plateau_ok is None:
        plateau_ok = stability.get("plateau_ok")
    if not stability and plateau_ok is None:
        gates["stability"] = gate(
            "unmeasured",
            "no stability checks",
            ["run walkforward.py", "check pairs, fees and correlation"],
        )
    else:
        fail = (
            (wf is not None and wf < 30)
            or (pairs is not None and pairs < 30)
            or fee_double is False
            or corr is False
            or plateau_ok is False
        )
        passed = (
            wf is not None
            and wf >= 60
            and pairs is not None
            and pairs >= 60
            and fee_double is True
            and corr is True
            and plateau_ok is True
        )
        corr_detail = corr
        corr_max = stability.get("correlation_max")
        corr_pairs = stability.get("correlation_pairs")
        if corr_max is not None:
            # Context only: the 0.80 threshold is unchanged. A 5-pair
            # universe is structurally near 0.8; a wider pair set is the
            # honest fix, not a lower bar.
            corr_detail = f"{corr} (max {float(corr_max):.3f}"
            if corr_pairs is not None:
                corr_detail += f", {corr_pairs} pairs measured"
            corr_detail += ")"
        detail = (
            f"windows {wf if wf is not None else 'n/a'}, "
            f"pairs {pairs if pairs is not None else 'n/a'}, "
            f"fee2x {fee_double}, corr {corr_detail}, plateau {plateau_ok}"
        )
        if fail:
            gates["stability"] = gate(
                "fail",
                detail,
                ["drop bad pairs", "change timeframe", "reduce costs"],
            )
        elif passed:
            gates["stability"] = gate("pass", detail)
        else:
            gates["stability"] = gate(
                "weak",
                detail,
                ["measure the missing items", "grow the plateau"],
            )

    funding = bt.get("funding_fees", 0.0)
    net = bt.get("profit_total_abs", 0.0)
    if not bt.get("funding_seen"):
        gates["funding"] = gate(
            "unmeasured",
            "no funding data in trades",
            ["check futures funding data"],
        )
    elif funding >= 0:
        gates["funding"] = gate("pass", f"funding {funding:.2f} (rebate or zero)")
    elif net > 0:
        drag = abs(funding) / net
        if drag <= 0.25:
            gates["funding"] = gate("pass", f"funding drag {drag:.0%}")
        elif drag <= 0.50:
            gates["funding"] = gate(
                "weak",
                f"funding drag {drag:.0%}",
                ["funding-aware entries", "shorter holds", "spot instead of perp"],
            )
        else:
            gates["funding"] = gate(
                "fail",
                f"funding drag {drag:.0%}",
                ["change the thesis", "spot instead of perp"],
            )
    else:
        gates["funding"] = gate("unmeasured", "strategy not profitable; funding is not the cause")

    if not meta:
        gates["execution"] = gate(
            "unmeasured",
            "no result meta",
            ["keep the .meta.json next to the result"],
        )
    else:
        detail_used = meta.get("timeframe_detail")
        notes = meta.get("notes")
        detail_ok = bool(detail_used)
        notes_ok = bool(str(notes or "").strip())
        if detail_requested and detail_used and str(detail_used) != str(detail_requested):
            gates["execution"] = gate(
                "fail",
                f"detail {detail_used} != requested {detail_requested}",
                ["re-run with the requested detail timeframe"],
            )
        elif detail_ok and notes_ok:
            gates["execution"] = gate("pass", f"detail {detail_used}, notes present")
        elif detail_ok or notes_ok:
            gates["execution"] = gate(
                "weak",
                f"detail {detail_used}, notes {notes_ok}",
                ["add the missing detail or note"],
            )
        else:
            gates["execution"] = gate(
                "fail",
                "no detail timeframe and no notes",
                ["download detail data", "add a note"],
            )

    process_values = [
        discipline.get("one_change_per_run"),
        discipline.get("preregistered"),
        discipline.get("pair_order_ok"),
    ]
    if all(v is None for v in process_values):
        gates["process"] = gate(
            "unmeasured",
            "no process record",
            ["record one-change, preregistration and pair order"],
        )
    elif any(v is False for v in process_values):
        gates["process"] = gate(
            "fail",
            "one-change, preregistration or pair order failed",
            ["fix the process before the next stage"],
        )
    elif all(v is True for v in process_values):
        gates["process"] = gate("pass", "process checks clean")
    else:
        gates["process"] = gate(
            "weak",
            "some process checks missing",
            ["record the missing checks"],
        )

    return gates


def find_flags(
    bt: dict[str, Any],
    dry: dict[str, Any],
    measured: dict[str, bool],
    gates: dict[str, dict[str, Any]],
) -> tuple[list[str], list[dict[str, Any]]]:
    absolute: list[str] = []
    flags: list[dict[str, Any]] = []

    if gates["lookahead"]["status"] == "fail":
        absolute.append("lookahead_failed")
    if gates["holdout"]["status"] == "fail":
        absolute.append("holdout_peeked")

    if bt["max_drawdown"] > 0.25:
        flags.append(
            {
                "name": "high_drawdown",
                "detail": f"max drawdown {bt['max_drawdown']:.0%} > 25%",
                "recoverable": True,
                "recovery": [
                    "lower leverage",
                    "wider ATR stop",
                    "regime filter",
                    "smaller stake",
                    "drop bad pairs",
                ],
            }
        )
    if bt["profit_factor"] < 1.1 and bt["trades"] >= 20:
        flags.append(
            {
                "name": "weak_edge",
                "detail": f"profit factor {bt['profit_factor']:.2f} < 1.1",
                "recoverable": True,
                "recovery": ["change entry logic", "change exit logic", "check fees"],
            }
        )
    if bt["dataset"] == "test" and bt["expectancy_ratio"] <= 0:
        flags.append(
            {
                "name": "test_failed",
                "detail": "expectancy <= 0 on the locked newest data",
                "recoverable": False,
                "recovery": [
                    "kill the thesis for this window",
                    "collect a new untouched window",
                ],
            }
        )
    if bt["trades"] < 50:
        flags.append(
            {
                "name": "low_trade_count",
                "detail": f"only {bt['trades']} trades",
                "recoverable": True,
                "recovery": ["longer timerange", "more pairs", "looser but sensible entry rule"],
            }
        )
    timeout = dry.get("timeout_rate")
    if timeout is not None and timeout > 15:
        flags.append(
            {
                "name": "execution_drag",
                "detail": f"unfilled order rate {timeout:.1f}% > 15%",
                "recoverable": True,
                "recovery": ["order type", "entry and exit pricing", "unfilledtimeout"],
            }
        )
    if not measured["stability"]:
        flags.append(
            {
                "name": "stability_unmeasured",
                "detail": "no stability checks recorded",
                "recoverable": True,
                "recovery": ["walk-forward", "pair consistency", "doubled fee", "plateau check"],
            }
        )
    if not measured["real_life"]:
        flags.append(
            {
                "name": "paper_unmeasured",
                "detail": "no dry-run summary recorded",
                "recoverable": True,
                "recovery": ["run a paper trade"],
            }
        )
    if not measured["discipline"]:
        flags.append(
            {
                "name": "discipline_unmeasured",
                "detail": "no discipline record",
                "recoverable": True,
                "recovery": ["record lookahead, recursive, holdout and one-change checks"],
            }
        )
    if bt.get("dsr") is None:
        flags.append(
            {
                "name": "trials_unmeasured",
                "detail": "no Deflated Sharpe or trial count",
                "recoverable": True,
                "recovery": ["score the tree", "state the trial count"],
            }
        )
    elif bt["dsr"] < 0.05:
        flags.append(
            {
                "name": "overfit_risk",
                "detail": f"Deflated Sharpe {bt['dsr']:.3f} < 0.05",
                "recoverable": True,
                "recovery": ["collect more data", "simplify the thesis", "new thesis"],
            }
        )
    elif bt["dsr"] < 0.95:
        flags.append(
            {
                "name": "selection_weak",
                "detail": f"Deflated Sharpe {bt['dsr']:.3f} < 0.95",
                "recoverable": True,
                "recovery": ["more trades", "more independent windows"],
            }
        )
    if gates["funding"]["status"] in ("weak", "fail"):
        flags.append(
            {
                "name": "funding_drag",
                "detail": gates["funding"]["detail"],
                "recoverable": True,
                "recovery": ["funding-aware entries", "shorter holds", "spot instead of perp"],
            }
        )
    if gates["benchmark"]["status"] in ("weak", "fail"):
        flags.append(
            {
                "name": "below_benchmark",
                "detail": gates["benchmark"]["detail"],
                "recoverable": True,
                "recovery": ["change the thesis", "explain why exposure is better"],
            }
        )
    pairs = bt.get("pairs_positive_pct")
    if pairs is not None and pairs < 60:
        flags.append(
            {
                "name": "pair_concentration",
                "detail": f"only {pairs:.0f}% of pairs positive",
                "recoverable": True,
                "recovery": ["drop bad pairs", "narrow the thesis"],
            }
        )
    if gates["execution"]["status"] in ("weak", "fail"):
        flags.append(
            {
                "name": "detail_missing",
                "detail": gates["execution"]["detail"],
                "recoverable": True,
                "recovery": ["download detail data", "re-run with detail"],
            }
        )
    return absolute, flags


def missing_points(
    stability: dict[str, Any], tree: dict[str, Any], measured: dict[str, bool]
) -> float:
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


def band_name(score: float, absolute: list[str], decision: str) -> str:
    if absolute:
        return "invalid — process stop"
    if decision in ("kill", "prune"):
        return "rejected — do not advance"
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


def make_decision(
    bt: dict[str, Any],
    gates: dict[str, dict[str, Any]],
    raw_score: float,
    research_score: float,
    stage: str,
    absolute: list[str],
) -> tuple[str, str, str]:
    status = {name: gates[name]["status"] for name in gates}
    all_pass = all(value == "pass" for value in status.values())

    if absolute:
        return "kill", "invalid", "Shelve. Fix the leak or collect a new untouched window."

    if stage == "research":
        if status["selection"] == "fail":
            return (
                "prune",
                "failed_selection",
                "Do not validate. No edge survives multiple testing.",
            )
        if status["benchmark"] == "fail":
            return (
                "prune",
                "below_benchmark",
                "Do not validate. The thesis is below buy-and-hold.",
            )
        if status["selection"] == "unmeasured" or status["stability"] == "unmeasured":
            return (
                "hold",
                "insufficient_evidence",
                "Collect the missing selection or stability evidence.",
            )
        if research_score >= 60 and status["stability"] == "pass" and status["benchmark"] in (
            "pass",
            "weak",
        ):
            return (
                "validate",
                "survivor",
                "Pre-register the top nodes and open validation once.",
            )
        if research_score < 40:
            return (
                "grow",
                "recovery",
                "Grow one recovery branch; do not validate yet.",
            )
        return ("grow", "recovery", "Change one thing and re-score.")

    if stage == "validation":
        if bt["expectancy_ratio"] <= 0 or bt["profit_factor"] < 1:
            return (
                "kill",
                "failed_validation",
                "Kill the thesis. Do not tune on validation.",
            )
        if status["selection"] == "fail":
            return (
                "kill",
                "failed_validation",
                "Kill the thesis. Selection evidence failed.",
            )
        if status["benchmark"] == "fail":
            return ("hold", "blocked", "Do not paper. The thesis is below buy-and-hold.")
        if any(value == "unmeasured" for value in status.values()):
            return (
                "hold",
                "insufficient_evidence",
                "Collect the unmeasured gates before paper.",
            )
        if raw_score >= 75 and all_pass:
            return ("paper", "validated", "Run the paper trade.")
        return ("hold", "needs_work", "Fix the failing gates; do not paper yet.")

    if stage in ("test", "holdout"):
        if bt["expectancy_ratio"] <= 0:
            return (
                "kill",
                "failed_validation",
                "Kill the thesis. The locked window failed.",
            )
        return ("paper", "validated", "Run the paper trade.")

    if stage == "paper":
        if raw_score >= 85 and all_pass:
            return (
                "ask_user_live",
                "paper_passed",
                "Ask the user once before any live step.",
            )
        return ("continue_paper", "paper_running", "Keep the paper trade running.")

    if stage == "live":
        return ("monitor", "live", "Monitor. Stop and ask on any breach.")
    return ("hold", "insufficient_evidence", "State the stage.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backtest", required=True)
    ap.add_argument("--dataset", choices=["research", "validation", "test"])
    ap.add_argument("--stage", choices=["research", "validation", "test", "paper", "live"])
    ap.add_argument("--stability")
    ap.add_argument("--dryrun")
    ap.add_argument("--discipline")
    ap.add_argument("--tree")
    ap.add_argument("--benchmark")
    ap.add_argument("--meta")
    ap.add_argument("--detail")
    ap.add_argument("--benchmark-family", choices=sorted(BENCHMARK_FAMILIES), default=None)
    ap.add_argument("--trials", type=int)
    ap.add_argument("--trial-sharpes")
    ap.add_argument("--trials-file")
    ap.add_argument("--out")
    ap.add_argument("--label", default="")
    args = ap.parse_args()

    raw = load_result(args.backtest)
    bt = backtest_metrics(raw, args.dataset)
    stability = load(args.stability)
    dry = load(args.dryrun)
    discipline = load(args.discipline)
    meta = find_meta_dict(args.meta, args.backtest)
    benchmark = load_benchmark(args.benchmark, args.backtest)
    # Precedence: explicit CLI flag > field in benchmark.json > directional
    # (default keeps every archived directional replay byte-identical).
    if args.benchmark_family:
        benchmark_family = args.benchmark_family
    else:
        candidate = str(benchmark.get("benchmark_family") or "directional")
        benchmark_family = candidate if candidate in BENCHMARK_FAMILIES else "directional"

    trials_file = args.trials_file
    if not trials_file and args.tree:
        candidate = Path(args.tree).parent.parent / "trials.json"
        if candidate.exists():
            trials_file = str(candidate)

    trials = trial_stats(
        args.tree, raw, args.trials, args.trial_sharpes, trials_file, args.backtest
    )
    dsr = deflated_sharpe(
        bt["sharpe_daily"],
        bt["daily_returns"],
        bt["skew"],
        bt["kurtosis"],
        trials["trials"],
        trials["sigma_per_period"],
    )
    bt["trials"] = trials["trials"]
    bt["trial_sigma"] = trials["sigma_per_period"]
    bt["trial_sharpes_found"] = trials["sharpes_found"]
    bt["dsr"] = dsr["dsr"] if dsr else None
    bt["dsr_detail"] = dsr
    bt["benchmark"] = benchmark
    bt["pairs_positive_pct"] = stability.get("pairs_positive_pct")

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

    gates = build_gates(
        bt,
        stability,
        discipline,
        meta,
        benchmark,
        plateau_ok,
        args.detail,
        benchmark_family,
    )
    absolute, flags = find_flags(bt, dry, measured, gates)

    raw_total = sum(buckets[k] * WEIGHTS[k] / 100 for k in WEIGHTS)
    measured_weight = (
        WEIGHTS["edge"]
        + WEIGHTS["safety"]
        + WEIGHTS["proof"]
        + (WEIGHTS["stability"] if measured["stability"] else 0)
        + (WEIGHTS["real_life"] if measured["real_life"] else 0)
        + (WEIGHTS["health"] if measured["health"] else 0)
        + (WEIGHTS["discipline"] if measured["discipline"] else 0)
    )
    research_score = (raw_total / measured_weight * 100) if measured_weight else 0.0

    stage = args.stage or ("validation" if args.dataset == "validation" else args.dataset or "research")
    decision, certainty, next_action = make_decision(
        bt, gates, raw_total, research_score, stage, absolute
    )
    total = 0.0 if absolute else round(raw_total, 1)

    if absolute:
        potential = 0.0
    else:
        unmeasured = missing_points(stability, tree, measured)
        measurement_flags = {
            "stability_unmeasured",
            "paper_unmeasured",
            "discipline_unmeasured",
            "trials_unmeasured",
        }
        recoverable = sum(
            1
            for flag in flags
            if flag["recoverable"] and flag["name"] not in measurement_flags
        )
        potential = round(min(100.0, raw_total + unmeasured + 5.0 * recoverable), 1)

    command = " ".join(shlex.quote(part) for part in sys.argv)
    out = {
        "label": args.label or bt["strategy_name"],
        "score": total,
        "research_score": round(research_score, 1),
        "measured_weight_pct": round(measured_weight, 1),
        "potential_score": potential,
        "band": band_name(total, absolute, decision),
        "decision": decision,
        "certainty": certainty,
        "next_action": next_action,
        "buckets": {k: round(v, 2) for k, v in buckets.items()},
        "measured": measured,
        "gates": gates,
        "flags": flags,
        "absolute_stops": absolute,
        "pattern": tree,
        "raw_score": round(raw_total, 1),
        "metrics": bt,
        "benchmark_family": benchmark_family,
        "inputs": {
            "backtest": args.backtest,
            "dataset": args.dataset,
            "stage": stage,
            "stability": args.stability,
            "dryrun": args.dryrun,
            "discipline": args.discipline,
            "tree": args.tree,
            "benchmark": args.benchmark,
            "meta": args.meta,
            "trials_file": trials_file,
            "benchmark_family": benchmark_family,
        },
        "scoring_version": SCORING_VERSION,
        "skill_version": skill_version(),
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "command": command,
    }

    if args.out:
        p = Path(args.out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    print(
        f"{out['label']}: {total}/100 (research {out['research_score']}, "
        f"potential {potential}) — {out['band']}"
    )
    print(f"  DECISION: {decision} ({certainty}) — {next_action}")
    for key, value in buckets.items():
        mark = "" if measured[key] else " [not measured]"
        print(f"  {key:10s} {value:5.1f} / {WEIGHTS[key]}{mark}")
    failed = [name for name, data in gates.items() if data["status"] in ("fail", "weak", "unmeasured")]
    if failed:
        print("  GATES: " + ", ".join(f"{name}={gates[name]['status']}" for name in failed))
    if flags:
        print("  FLAGS: " + ", ".join(f["name"] for f in flags))
    if absolute:
        print("  ABSOLUTE STOPS: " + ", ".join(absolute))
    if tree:
        print(
            f"  PATTERN: {tree['trend']}, plateau {tree['plateau_width']:.0%}, "
            f"{tree['suggestion']}"
        )
    if args.out:
        print(f"  saved: {args.out}")


if __name__ == "__main__":
    main()
