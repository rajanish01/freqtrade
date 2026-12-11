#!/usr/bin/env python3
"""Falsification sieve over a thesis's declared search space.

Thesis space:         thesis.json -> "space": {"param": [level, ...]}
Declared axes:        pairs (fixed universe), timeframes, sides, parameters
Stress costs:         fee x multiplier + slippage, funding when data exists
Stage 1:              every combination on the full research window
Stage 2:              stage-1 survivors on every walk-forward sub-window
Output:               falsification.json with a survivor map and verdict hint

The strategy file is copied into the lab's `sieve/strategies` folder with the
parameter overrides injected. Keep helper imports importable from the repo root.

This is a screening tool, not a promoter. A kill is only hinted when every
declared combination was tested, no combination survived, and the best
combination's one-sided 95% expectancy UCB is <= 0 with DSR < 0.05.

Usage:
  sieve.py --thesis user_data/strategy_lab/<name>/thesis.json \
      --out user_data/strategy_lab/<name>/falsification.json \
      [--dry-run] [--max-combos 200] [--sample] [--window-months 6] \
      [--detail 5m] [--strategy-file PATH] [--trials-file PATH]

Exit codes: 0 = completed (read `verdict_hint`), 2 = refused or error.
"""
from __future__ import annotations

import argparse
import itertools
import json
import keyword
import math
import re
import shlex
import subprocess
import sys
import time
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SKILL_DIR))

import score as scoring  # noqa: E402  (local skill module)

try:
    import numpy as np
    import pandas as pd
except ImportError:  # pragma: no cover - pandas is a freqtrade dependency
    np = None
    pd = None

PARAM_CLASSES = (
    "IntParameter",
    "DecimalParameter",
    "RealParameter",
    "BooleanParameter",
    "CategoricalParameter",
)
PARAM_RE = re.compile(
    rf"^(?P<indent>[ \t]*)(?P<key>{{key}})\s*=\s*"
    rf"(?P<cls>{'|'.join(PARAM_CLASSES)})\((?P<args>.*)\)\s*$",
    re.MULTILINE,
)
CLASS_RE = re.compile(r"^(?P<header>class\s+{strategy}\s*\([^)]*\)\s*:)", re.MULTILINE)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_timerange(value: str) -> tuple[date, date]:
    try:
        start_s, end_s = value.split("-")
        start = datetime.strptime(start_s[:8], "%Y%m%d").date()
        end = datetime.strptime(end_s[:8], "%Y%m%d").date()
    except (ValueError, AttributeError) as exc:
        raise SystemExit(f"bad timerange {value!r}; use YYYYMMDD-YYYYMMDD") from exc
    if start >= end:
        raise SystemExit("timerange start must be before end")
    return start, end


def fmt(value: date) -> str:
    return value.strftime("%Y%m%d")


def add_months(value: date, months: int) -> date:
    month = value.month - 1 + months
    year = value.year + month // 12
    month = month % 12 + 1
    day = min(value.day, [31, 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1])
    return date(year, month, day)


def data_dir(config: dict[str, Any]) -> Path:
    exchange = str(config.get("exchange", {}).get("name", ""))
    mode = str(config.get("trading_mode", "spot"))
    return Path("user_data/data") / exchange / ("futures" if mode == "futures" else "")


def pair_file(directory: Path, pair: str, timeframe: str, futures: bool, kind: str = "candles") -> Path:
    base = pair.replace("/", "_").replace(":", "_")
    if futures:
        if kind == "funding_rate":
            return directory / f"{base}-{timeframe}-funding_rate.feather"
        if kind == "mark":
            return directory / f"{base}-{timeframe}-mark.feather"
        return directory / f"{base}-{timeframe}-futures.feather"
    return directory / f"{base}-{timeframe}.feather"


def combo_ids(total: int) -> list[str]:
    width = max(3, len(str(total)))
    return [f"s{index:0{width}d}" for index in range(1, total + 1)]


def expand_space(space: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """Cartesian product of declared levels. Every value must be a list."""
    keys = sorted(space)
    levels: list[list[Any]] = []
    for key in keys:
        values = space[key]
        if not isinstance(values, list) or not values:
            raise SystemExit(f"space.{key} must be a non-empty list of levels")
        levels.append(values)
    combos = [dict(zip(keys, values)) for values in itertools.product(*levels)]
    return combos, keys


def auto_axes(thesis: dict[str, Any], space: dict[str, Any]) -> tuple[list[str], dict[str, list[Any]]]:
    """Expand timeframes and sides into axes unless already declared."""
    axes: dict[str, list[Any]] = {}
    notes: list[str] = []
    timeframes = [str(x) for x in thesis.get("timeframes", []) if str(x).strip()]
    if len(timeframes) > 1 and "timeframe" not in space:
        axes["timeframe"] = timeframes
        notes.append("timeframe auto-axis from thesis.timeframes")
    sides = [str(x).lower() for x in thesis.get("sides", []) if str(x).strip()]
    if "can_short" not in space:
        if "short" in sides and "long" in sides:
            axes["can_short"] = [False, True]
            notes.append("can_short auto-axis from thesis.sides")
        elif "short" in sides:
            axes["can_short"] = [True]
            notes.append("can_short auto-axis from thesis.sides")
        elif "long" in sides:
            axes["can_short"] = [False]
    return notes, axes


def merge_space(space: dict[str, Any], axes: dict[str, list[Any]]) -> dict[str, Any]:
    merged = dict(space)
    for key, values in axes.items():
        merged.setdefault(key, values)
    return merged


def deterministic_sample(items: list[Any], limit: int) -> tuple[list[Any], list[int]]:
    if limit <= 0 or len(items) <= limit:
        return list(items), list(range(len(items)))
    if limit == 1:
        return [items[0]], [0]
    step = (len(items) - 1) / (limit - 1)
    indices = sorted({round(index * step) for index in range(limit)})
    return [items[index] for index in indices], indices


def validate_key(key: str) -> None:
    if not key.isidentifier() or keyword.iskeyword(key):
        raise SystemExit(f"space key is not a Python identifier: {key!r}")


def replace_default(args: str, value: Any) -> str:
    pattern = re.compile(r"(?P<lead>default\s*=\s*)(?P<value>[^,)]+)")
    if pattern.search(args):
        return pattern.sub(lambda m: m.group("lead") + repr(value), args, count=1)
    return args.rstrip() + f", default={repr(value)}"


def patch_strategy(source: str, strategy: str, params: dict[str, Any]) -> tuple[str, dict[str, str], list[str]]:
    """Set class-level parameters without breaking Freqtrade Parameter descriptors."""
    class_re = re.compile(CLASS_RE.pattern.replace("{strategy}", re.escape(strategy)), re.MULTILINE)
    match = class_re.search(source)
    if not match:
        raise SystemExit(f"class {strategy} not found in the strategy file")
    warnings: list[str] = []
    applied: dict[str, str] = {}
    plain_lines: list[str] = []
    patched = source

    for key, value in params.items():
        validate_key(key)
        if re.search(rf"^\s*self\.{re.escape(key)}\s*=", source, re.MULTILINE):
            raise SystemExit(
                f"parameter {key!r} is assigned in __init__; the sieve cannot override it safely. "
                "Expose it as a class attribute or a Freqtrade Parameter."
            )
        param_re = re.compile(PARAM_RE.pattern.replace("{key}", re.escape(key)), re.MULTILINE)
        found = param_re.search(patched)
        if found:
            new_args = replace_default(found.group("args"), value)
            line = f"{found.group('indent')}{key} = {found.group('cls')}({new_args})"
            patched = patched[: found.start()] + line + patched[found.end() :]
            applied[key] = found.group("cls")
            continue

        plain_re = re.compile(rf"^(?P<indent> {{4}}){re.escape(key)}\s*=\s*.*$", re.MULTILINE)
        found = plain_re.search(patched)
        if found:
            line = f"{found.group('indent')}{key} = {repr(value)}"
            patched = patched[: found.start()] + line + patched[found.end() :]
            applied[key] = "class attribute"
            continue

        plain_lines.append(f"    {key} = {repr(value)}")
        applied[key] = "injected class attribute"

    if plain_lines:
        header = class_re.search(patched)
        assert header is not None
        patched = patched[: header.end()] + "\n" + "\n".join(plain_lines) + patched[header.end() :]

    if not applied:
        warnings.append("no parameters were applied")
    return patched, applied, warnings


def find_strategy_file(strategy: str, strategy_path: Path) -> Path | None:
    direct = strategy_path / f"{strategy}.py"
    if direct.exists():
        return direct
    matches = sorted(strategy_path.rglob(f"{strategy}.py"))
    return matches[0] if matches else None


def check_data(
    config: dict[str, Any],
    pairs: list[str],
    timeframes: list[str],
    detail: str | None,
    allow_missing_detail: bool,
) -> dict[str, Any]:
    directory = data_dir(config)
    futures = str(config.get("trading_mode", "spot")) == "futures"
    missing: list[str] = []
    for timeframe in timeframes:
        for pair in pairs:
            if not pair_file(directory, pair, timeframe, futures).exists():
                missing.append(f"{pair} {timeframe}")
    if missing:
        raise SystemExit("missing candle data for: " + ", ".join(missing))
    detail_missing: list[str] = []
    if detail:
        for pair in pairs:
            if not pair_file(directory, pair, detail, futures).exists():
                detail_missing.append(pair)
        if detail_missing and not allow_missing_detail:
            raise SystemExit(
                "detail data missing for: "
                + ", ".join(detail_missing)
                + " (download it or pass --allow-missing-detail)"
            )
    funding_missing: list[str] = []
    if futures:
        for pair in pairs:
            base = pair.replace("/", "_").replace(":", "_")
            if not list(directory.glob(f"{base}-*-funding_rate.feather")):
                funding_missing.append(pair)
    return {
        "detail_missing": detail_missing,
        "funding_missing": funding_missing,
        "funding_data_ok": not funding_missing,
    }


def find_result(out_dir: Path) -> Path:
    marker = out_dir / ".last_result.json"
    if marker.exists():
        try:
            name = json.loads(marker.read_text(encoding="utf-8")).get("latest_backtest")
        except (OSError, json.JSONDecodeError):
            name = None
        if name and (out_dir / name).exists():
            return out_dir / name
    files = [
        p
        for p in list(out_dir.glob("*.json")) + list(out_dir.glob("*.zip"))
        if not p.name.endswith("_config.json")
        and not p.name.endswith(".meta.json")
        and p.name != ".last_result.json"
    ]
    if not files:
        raise SystemExit(f"no backtest result in {out_dir}")
    return max(files, key=lambda p: p.stat().st_mtime)


def result_detail_ok(result: Path, requested: str | None) -> tuple[bool, str | None]:
    meta = scoring.find_meta_dict(None, str(result))
    used = meta.get("timeframe_detail")
    if not requested:
        return True, used
    return bool(used) and str(used) == str(requested), used


def expectancy_stats(trades: list[dict[str, Any]]) -> tuple[float, float, int]:
    values = [float(t.get("profit_ratio") or 0.0) for t in trades if t.get("profit_ratio") is not None]
    n = len(values)
    if n == 0:
        return 0.0, 0.0, 0
    mean = sum(values) / n
    if n < 2:
        return mean, mean, n
    sd = math.sqrt(sum((value - mean) ** 2 for value in values) / (n - 1))
    ucb = mean + 1.645 * sd / math.sqrt(n)
    return mean, ucb, n


def pair_breakdown(trades: list[dict[str, Any]], pairs: list[str]) -> dict[str, Any]:
    totals: dict[str, dict[str, float]] = {
        pair: {"trades": 0, "profit_abs": 0.0} for pair in pairs
    }
    for trade in trades:
        pair = str(trade.get("pair") or "unknown")
        totals.setdefault(pair, {"trades": 0, "profit_abs": 0.0})
        totals[pair]["trades"] += 1
        totals[pair]["profit_abs"] += float(trade.get("profit_abs") or 0.0)
    for value in totals.values():
        value["positive"] = bool(value["trades"] > 0 and value["profit_abs"] > 0)
    positive = sum(1 for value in totals.values() if value["positive"])
    return {
        "pairs": totals,
        "pairs_positive_pct": 100.0 * positive / len(totals) if totals else None,
    }


def btc_regime_tags(
    config: dict[str, Any],
    timeframe: str,
    window_ends: list[date],
    btc_pair: str,
) -> dict[str, str]:
    if pd is None:
        return {}
    directory = data_dir(config)
    futures = str(config.get("trading_mode", "spot")) == "futures"
    path = pair_file(directory, btc_pair, timeframe, futures)
    if not path.exists():
        return {}
    try:
        frame = pd.read_feather(path)
    except Exception:
        return {}
    if "date" not in frame or "close" not in frame:
        return {}
    frame["date"] = pd.to_datetime(frame["date"], utc=True)
    series = frame.set_index("date")["close"].astype(float).sort_index()
    daily = series.resample("1D").last().dropna()
    if len(daily) < 220:
        return {}
    sma = daily.rolling(200).mean()
    tags: dict[str, str] = {}
    for end in window_ends:
        stamp = pd.Timestamp(end, tz="UTC")
        if stamp not in daily.index:
            continue
        close = float(daily.loc[stamp])
        average = float(sma.loc[stamp])
        if math.isnan(average):
            continue
        prior = stamp - pd.Timedelta(days=30)
        rising = prior in sma.index and not math.isnan(float(sma.loc[prior])) and sma.loc[stamp] > sma.loc[prior]
        if close > average and rising:
            tags[str(end)] = "bull"
        elif close < average:
            tags[str(end)] = "bear"
        else:
            tags[str(end)] = "chop"
    return tags


def make_windows(start: date, end: date, months: int) -> list[tuple[date, date]]:
    windows: list[tuple[date, date]] = []
    cursor = start
    while cursor < end:
        window_end = min(add_months(cursor, months), end)
        if (window_end - cursor).days >= 7:
            windows.append((cursor, window_end))
        cursor = window_end
    return windows


def run_backtest(
    freqtrade: str,
    strategy: str,
    config: str,
    strategy_path: Path,
    timerange: str,
    timeframe: str | None,
    fee: float,
    detail: str | None,
    out_dir: Path,
    note: str,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    command = [
        freqtrade,
        "backtesting",
        "-s",
        strategy,
        "-c",
        config,
        "--strategy-path",
        str(strategy_path),
        "--timerange",
        timerange,
        "--fee",
        str(fee),
        "--enable-protections",
        "--cache",
        "none",
        "--export",
        "trades",
        "--backtest-directory",
        str(out_dir),
        "--notes",
        note,
    ]
    if timeframe:
        command.extend(["--timeframe", timeframe])
    if detail:
        command.extend(["--timeframe-detail", detail])
    result = subprocess.run(command, text=True, capture_output=True)
    if result.returncode != 0:
        print(result.stdout[-2000:])
        print(result.stderr[-2000:], file=sys.stderr)
        raise SystemExit(f"backtest failed: {timerange} ({note})")
    return find_result(out_dir)


def summarize(
    result: Path,
    pairs: list[str],
    detail: str | None,
) -> dict[str, Any]:
    raw = scoring.load_result(result)
    metrics = scoring.backtest_metrics(raw, "research")
    strat = scoring.pick_strategy(raw)
    trades = strat.get("trades") or []
    expect, ucb, n = expectancy_stats(trades)
    pair_data = pair_breakdown(trades, pairs)
    detail_ok, detail_used = result_detail_ok(result, detail)
    sharpe_daily = float(metrics.get("sharpe_daily") or 0.0)
    return {
        "result_file": str(result.resolve()),
        "profit_total": float(metrics["total_return"]),
        "trades": int(metrics["trades"]),
        "max_drawdown": float(metrics["max_drawdown"]),
        "profit_factor": float(metrics["profit_factor"]),
        "sharpe_daily": sharpe_daily,
        "sharpe_annual": float(metrics["sharpe_annual"]),
        "days": int(metrics["daily_returns"]),
        "skew": float(metrics["skew"]),
        "kurtosis": float(metrics["kurtosis"]),
        "funding_fees": float(metrics["funding_fees"]),
        "funding_seen": bool(metrics["funding_seen"]),
        "expectancy": expect,
        "expectancy_ucb": ucb,
        "expectancy_trades": n,
        "pairs_positive_pct": pair_data["pairs_positive_pct"],
        "pair_results": pair_data["pairs"],
        "detail_ok": detail_ok,
        "detail_used": detail_used,
    }


def prior_trials(path: Path) -> tuple[int, list[float]]:
    if not path.exists():
        return 0, []
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("trials", [])
    if not isinstance(raw, list):
        raise SystemExit(f"bad trial ledger: {path}")
    total = 0
    sharpes: list[float] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        total += max(1, int(entry.get("count") or entry.get("epochs") or 1))
        for key in ("sharpe", "best_sharpe"):
            if entry.get(key) is not None:
                try:
                    sharpes.append(float(entry[key]))
                except (TypeError, ValueError):
                    pass
        for value in entry.get("sharpes", []) or []:
            try:
                sharpes.append(float(value))
            except (TypeError, ValueError):
                continue
    return total, sharpes


def append_trial(path: Path, entry: dict[str, Any]) -> None:
    data: dict[str, Any] = {"trials": []}
    if path.exists():
        raw = json.loads(path.read_text(encoding="utf-8"))
        data = raw if isinstance(raw, dict) else {"trials": raw}
        data.setdefault("trials", [])
    data["trials"].append(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def sigma_from(sharpes: list[float]) -> float:
    if len(sharpes) < 2:
        return 0.0
    mean = sum(sharpes) / len(sharpes)
    variance = sum((value - mean) ** 2 for value in sharpes) / (len(sharpes) - 1)
    return math.sqrt(variance) / math.sqrt(365.0)


def self_check(combo: dict[str, Any], criteria: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    if combo["trades"] < int(criteria["min_trades"]):
        failures.append(f"trades {combo['trades']} < {criteria['min_trades']}")
    if combo["max_drawdown"] > float(criteria["max_drawdown"]):
        failures.append(
            f"drawdown {combo['max_drawdown']:.1%} > {float(criteria['max_drawdown']):.0%}"
        )
    if combo["profit_total"] <= 0:
        failures.append(f"profit {combo['profit_total']:.2%} <= 0")
    if combo["profit_factor"] <= 1.0:
        failures.append(f"profit factor {combo['profit_factor']:.2f} <= 1.0")
    pairs_pct = combo.get("pairs_positive_pct")
    if pairs_pct is None:
        failures.append("pairs not measured")
    elif pairs_pct < float(criteria["min_pairs_positive_pct"]):
        failures.append(
            f"pairs positive {pairs_pct:.0f}% < {float(criteria['min_pairs_positive_pct']):.0f}%"
        )
    if not combo.get("detail_ok", True):
        failures.append("detail timeframe missing or mismatched")
    return failures


def window_check(combo: dict[str, Any], criteria: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    total = int(combo.get("windows_total") or 0)
    positive = int(combo.get("windows_positive") or 0)
    if total == 0:
        failures.append("walk-forward not measured")
        return failures
    pct = 100.0 * positive / total
    combo["windows_positive_pct"] = pct
    if pct < float(criteria["min_windows_positive_pct"]):
        failures.append(
            f"windows positive {pct:.0f}% < {float(criteria['min_windows_positive_pct']):.0f}%"
        )
    return failures


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--thesis", required=True)
    ap.add_argument("--out", help="falsification.json to write (not needed with --dry-run)")
    ap.add_argument("--config")
    ap.add_argument("--strategy-file")
    ap.add_argument("--strategy-path", default="user_data/strategies")
    ap.add_argument("--freqtrade", default=".venv/bin/freqtrade")
    ap.add_argument("--detail")
    ap.add_argument("--window-months", type=int, default=6)
    ap.add_argument("--fee", type=float)
    ap.add_argument("--stress-multiplier", type=float)
    ap.add_argument("--slippage-pct", type=float)
    ap.add_argument("--max-combos", type=int, default=200)
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--min-trades", type=int)
    ap.add_argument("--max-drawdown", type=float)
    ap.add_argument("--min-pairs-positive", type=float)
    ap.add_argument("--min-windows-positive", type=float)
    ap.add_argument("--trials", type=int, help="override the prior trial count")
    ap.add_argument("--trials-file")
    ap.add_argument("--allow-missing-detail", action="store_true")
    ap.add_argument("--btc-pair", default="BTC/USDT:USDT")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    thesis_path = Path(args.thesis)
    if not thesis_path.exists():
        raise SystemExit(f"thesis not found: {thesis_path}")
    thesis = load_json(thesis_path)
    if not args.out and not args.dry_run:
        raise SystemExit("--out is required unless --dry-run is given")
    out_path = Path(args.out) if args.out else None
    lab = out_path.parent if out_path else thesis_path.parent

    strategy = str(thesis.get("strategy") or "")
    config_path = Path(args.config or thesis.get("config") or "")
    if not strategy or not config_path.exists():
        raise SystemExit("thesis needs a strategy class and an existing config path")
    config = load_json(config_path)
    pairs = list(config.get("exchange", {}).get("pair_whitelist", []))
    declared_pairs = list(thesis.get("pairs", []))
    if declared_pairs and declared_pairs != pairs:
        raise SystemExit(
            "thesis.pairs and config pair_whitelist differ; freeze the same universe "
            f"(thesis {declared_pairs} vs config {pairs})"
        )
    if not pairs:
        raise SystemExit("config pair_whitelist is empty")

    space = thesis.get("space") or {}
    if not isinstance(space, dict) or not space:
        raise SystemExit("thesis.space must be a non-empty object")
    notes, axes = auto_axes(thesis, space)
    space = merge_space(space, axes)
    for key in space:
        validate_key(key)

    base_fee = float(args.fee if args.fee is not None else thesis.get("costs", {}).get("fee", 0.001))
    multiplier = float(
        args.stress_multiplier
        if args.stress_multiplier is not None
        else thesis.get("costs", {}).get("stress_fee_multiplier", 2.0)
    )
    slippage = float(
        args.slippage_pct
        if args.slippage_pct is not None
        else thesis.get("costs", {}).get("slippage_pct", 0.0)
    )
    stress_fee = base_fee * multiplier + slippage / 100.0

    timeframe_levels = space.get("timeframe") or [str(config.get("timeframe", "1h"))]
    timeframes = list(dict.fromkeys(str(value) for value in timeframe_levels))

    combos, keys = expand_space(space)
    total_combos = len(combos)
    sampled = False
    full_ids = combo_ids(total_combos)
    indices = list(range(total_combos))
    if args.max_combos > 0 and total_combos > args.max_combos:
        if not args.sample:
            print(
                f"space has {total_combos} combinations, above --max-combos {args.max_combos}.\n"
                "Raise --max-combos or pass --sample. Capped runs cannot support a kill.",
                file=sys.stderr,
            )
            raise SystemExit(2)
        combos, indices = deterministic_sample(combos, args.max_combos)
        sampled = True

    ids = [full_ids[index] for index in indices]

    criteria = {
        "min_trades": int(
            args.min_trades
            if args.min_trades is not None
            else thesis.get("kill_criteria", {}).get("min_trades", 50)
        ),
        "max_drawdown": float(
            args.max_drawdown
            if args.max_drawdown is not None
            else thesis.get("kill_criteria", {}).get("max_drawdown", 0.25)
        ),
        "min_pairs_positive_pct": float(
            args.min_pairs_positive
            if args.min_pairs_positive is not None
            else thesis.get("kill_criteria", {}).get("min_pairs_positive_pct", 60)
        ),
        "min_windows_positive_pct": float(
            args.min_windows_positive
            if args.min_windows_positive is not None
            else thesis.get("kill_criteria", {}).get("min_windows_positive_pct", 60)
        ),
    }

    research_window = str(thesis.get("windows", {}).get("research") or "")
    if not research_window:
        raise SystemExit("thesis.windows.research is required")
    start, end = parse_timerange(research_window)
    windows = make_windows(start, end, args.window_months)
    detail = args.detail or thesis.get("detail")

    strategy_file = Path(args.strategy_file) if args.strategy_file else find_strategy_file(strategy, Path(args.strategy_path))
    if strategy_file is None or not strategy_file.exists():
        raise SystemExit(f"strategy file not found for {strategy} under {args.strategy_path}")
    source = strategy_file.read_text(encoding="utf-8")

    data_status = check_data(config, pairs, timeframes, detail, args.allow_missing_detail)
    coverage_gaps: list[str] = []
    if sampled:
        coverage_gaps.append(f"sampled {len(combos)} of {total_combos} combinations")
    if data_status["detail_missing"]:
        coverage_gaps.append("detail data missing for: " + ", ".join(data_status["detail_missing"]))
    if data_status["funding_missing"]:
        coverage_gaps.append("funding data missing for: " + ", ".join(data_status["funding_missing"]))

    print(f"thesis: {thesis.get('id', '<missing>')} — {thesis.get('name', '')}")
    print(f"space: {total_combos} combinations from {', '.join(keys) or '<none>'}")
    if notes:
        for note in notes:
            print(f"  note: {note}")
    if sampled:
        print(f"  sampled: {len(combos)} combinations (coverage incomplete)")
    print(f"pairs: {', '.join(pairs)}")
    print(f"timeframes: {', '.join(timeframes)}")
    print(f"research: {research_window}; windows: {len(windows)} x {args.window_months} months")
    print(f"stress fee: {stress_fee:.5f} (base {base_fee} x {multiplier} + slippage {slippage}%)")
    if detail:
        print(f"detail: {detail}")
    print(f"criteria: {criteria}")
    if coverage_gaps:
        print("coverage gaps: " + "; ".join(coverage_gaps))

    if args.dry_run:
        manifest = []
        for combo_id, params in zip(ids, combos):
            label = {key: value for key, value in params.items() if key != "can_short"}
            if "can_short" in params:
                label["side"] = "short+long" if params["can_short"] else "long"
            manifest.append({"id": combo_id, "params": label})
        print(json.dumps(manifest[:20], indent=2))
        if len(manifest) > 20:
            print(f"... {len(manifest) - 20} more")
        print("dry run: no backtests executed")
        return

    work = lab / "sieve"
    strategy_dir = work / "strategies"
    result_root = work / "results"
    strategy_dir.mkdir(parents=True, exist_ok=True)
    generated = strategy_dir / f"{strategy}.py"

    trials_path = Path(args.trials_file) if args.trials_file else lab / "trials.json"
    prior_count, prior_sharpes = prior_trials(trials_path)
    if args.trials is not None:
        prior_count = int(args.trials)

    regime_tags = btc_regime_tags(config, timeframes[0], [window_end for _, window_end in windows], args.btc_pair)

    started = time.time()
    records: list[dict[str, Any]] = []
    tested_full = 0
    tested_windows = 0
    attempted_windows = 0
    window_errors = 0
    for index, (combo_id, params) in enumerate(zip(ids, combos), start=1):
        injected = {key: value for key, value in params.items() if key != "timeframe"}
        patched, applied, warnings = patch_strategy(source, strategy, injected)
        generated.write_text(patched, encoding="utf-8")
        timeframe = str(params.get("timeframe") or timeframes[0])
        combo_dir = result_root / combo_id
        print(
            f"[{index}/{len(combos)}] {combo_id} {json.dumps({k: v for k, v in params.items() if k != 'timeframe'}, default=str)} "
            f"tf={timeframe}"
        )
        combo_started = time.time()
        try:
            result = run_backtest(
                args.freqtrade,
                strategy,
                str(config_path),
                strategy_dir,
                research_window,
                timeframe if timeframe != str(config.get("timeframe", "1h")) else None,
                stress_fee,
                detail,
                combo_dir / "full",
                f"sieve {thesis.get('id', '')} {combo_id}: full research window",
            )
            record = summarize(result, pairs, detail)
            tested_full += 1
        except SystemExit as exc:
            records.append(
                {
                    "id": combo_id,
                    "params": params,
                    "timeframe": timeframe,
                    "applied": applied,
                    "warnings": warnings,
                    "error": str(exc),
                    "survivor": False,
                    "failures": ["backtest failed"],
                }
            )
            coverage_gaps.append(f"{combo_id} backtest failed")
            print(f"  FAILED: {exc}")
            continue

        record.update(
            {
                "id": combo_id,
                "params": params,
                "timeframe": timeframe,
                "applied": applied,
                "warnings": warnings,
                "windows": [],
                "windows_total": 0,
                "windows_positive": 0,
                "windows_positive_pct": None,
            }
        )
        if detail and not record.get("detail_ok", False):
            coverage_gaps.append(f"{combo_id} result missing detail {detail}")
        failures = self_check(record, criteria)
        if failures:
            record["survivor"] = False
            record["failures"] = failures
            print(f"  stage 1: reject ({'; '.join(failures)}) [{time.time() - combo_started:.1f}s]")
            records.append(record)
            continue

        print(f"  stage 1: pass; running {len(windows)} windows")
        window_rows: list[dict[str, Any]] = []
        for window_start, window_end in windows:
            attempted_windows += 1
            try:
                window_result = run_backtest(
                    args.freqtrade,
                    strategy,
                    str(config_path),
                    strategy_dir,
                    f"{fmt(window_start)}-{fmt(window_end)}",
                    timeframe if timeframe != str(config.get("timeframe", "1h")) else None,
                    stress_fee,
                    detail,
                    combo_dir / f"{fmt(window_start)}_{fmt(window_end)}",
                    f"sieve {thesis.get('id', '')} {combo_id}: {fmt(window_start)}-{fmt(window_end)}",
                )
                window_summary = summarize(window_result, pairs, detail)
                tested_windows += 1
                if detail and not window_summary.get("detail_ok", False):
                    coverage_gaps.append(
                        f"{combo_id} window {fmt(window_start)}-{fmt(window_end)} missing detail {detail}"
                    )
                window_rows.append(
                    {
                        "start": str(window_start),
                        "end": str(window_end),
                        "regime": regime_tags.get(str(window_end), "unknown"),
                        "profit_total": window_summary["profit_total"],
                        "trades": window_summary["trades"],
                        "max_drawdown": window_summary["max_drawdown"],
                        "result_file": window_summary["result_file"],
                    }
                )
            except SystemExit as exc:
                window_rows.append(
                    {
                        "start": str(window_start),
                        "end": str(window_end),
                        "error": str(exc),
                    }
                )
                coverage_gaps.append(f"{combo_id} window {fmt(window_start)}-{fmt(window_end)} failed")
                window_errors += 1
        record["windows"] = window_rows
        record["windows_total"] = len(window_rows)
        record["windows_positive"] = sum(
            1 for row in window_rows if float(row.get("profit_total") or 0) > 0 and "error" not in row
        )
        failures.extend(window_check(record, criteria))
        record["survivor"] = not failures
        record["failures"] = failures
        print(
            f"  stage 2: {'SURVIVOR' if record['survivor'] else 'reject'} "
            f"({record['windows_positive']}/{record['windows_total']} windows positive)"
            f" [{time.time() - combo_started:.1f}s]"
        )
        records.append(record)

    elapsed = time.time() - started
    tested = tested_full + tested_windows
    attempts = len(combos) + attempted_windows
    full_sharpes = [float(record.get("sharpe_daily") or 0.0) for record in records if "error" not in record]
    all_sharpes = prior_sharpes + [value for value in full_sharpes if value]
    sigma = sigma_from(all_sharpes)
    total_trials = prior_count + attempts
    for record in records:
        if "error" in record:
            record["dsr"] = None
            continue
        dsr = scoring.deflated_sharpe(
            float(record.get("sharpe_daily") or 0.0),
            int(record.get("days") or 0),
            float(record.get("skew") or 0.0),
            float(record.get("kurtosis") or 0.0),
            total_trials,
            sigma,
        )
        record["dsr"] = dsr["dsr"] if dsr else None

    survivors = [record for record in records if record.get("survivor") is True]
    measured = [record for record in records if "error" not in record]
    best = max(
        measured,
        key=lambda record: (float(record.get("expectancy_ucb") or -99), float(record.get("dsr") or 0.0), float(record.get("profit_total") or -99)),
        default={},
    )
    max_profit = max(
        measured,
        key=lambda record: float(record.get("profit_total") or -99),
        default={},
    )

    complete = (
        not coverage_gaps
        and tested_full == len(combos)
        and len(records) == len(combos)
        and window_errors == 0
    )

    best_ucb = float(best.get("expectancy_ucb") or 0.0) if best else None
    best_dsr = best.get("dsr") if best else None

    if not complete:
        verdict_hint = "insufficient_evidence"
        certainty_hint = "insufficient_evidence"
        reason = "Coverage is incomplete; the sieve cannot claim that no combination survives."
    elif survivors:
        verdict_hint = "continue"
        certainty_hint = "survivor_found"
        reason = (
            f"{len(survivors)}/{len(records)} combinations survived the declared filters. "
            f"Best {best.get('id')}: profit {float(best.get('profit_total') or 0):.2%}, "
            f"UCB {float(best.get('expectancy_ucb') or 0):.4f}, DSR {float(best_dsr or 0):.3f}. "
            "Continue to validation; do not kill."
        )
    elif best_ucb is not None and best_ucb <= 0 and best_dsr is not None and float(best_dsr) < 0.05:
        verdict_hint = "kill"
        certainty_hint = "no_survivor_in_space"
        reason = (
            f"No survivor in {len(records)}/{total_combos} declared combinations. "
            f"Best {best.get('id')}: profit {float(best.get('profit_total') or 0):.2%}, "
            f"UCB {best_ucb:.4f} <= 0, DSR {float(best_dsr):.3f} < 0.05 after "
            f"{total_trials} trials. Structural or cost-bound edge is absent in this space."
        )
    else:
        verdict_hint = "insufficient_evidence"
        certainty_hint = "insufficient_evidence"
        reason = (
            "No combination passed every filter, but the best combination's "
            f"UCB {best_ucb if best_ucb is not None else 'n/a'} or DSR "
            f"{best_dsr if best_dsr is not None else 'n/a'} is not low enough to prove the edge absent. Hold."
        )

    regime_breakdown: dict[str, dict[str, int]] = {}
    for record in survivors:
        for row in record.get("windows", []):
            regime = str(row.get("regime") or "unknown")
            regime_breakdown.setdefault(regime, {"windows": 0, "positive": 0})
            regime_breakdown[regime]["windows"] += 1
            if float(row.get("profit_total") or 0) > 0:
                regime_breakdown[regime]["positive"] += 1

    out = {
        "thesis_id": thesis.get("id"),
        "name": thesis.get("name", ""),
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "command": " ".join(shlex.quote(part) for part in sys.argv),
        "skill_version": scoring.skill_version(),
        "scope": {
            "pairs": pairs,
            "timeframes": timeframes,
            "sides": thesis.get("sides", []),
            "research_window": research_window,
            "validation_window": thesis.get("windows", {}).get("validation"),
            "locked_window": thesis.get("windows", {}).get("locked"),
            "space": space,
            "fixed": thesis.get("fixed", {}),
            "costs": thesis.get("costs", {}),
        },
        "stress": {
            "base_fee": base_fee,
            "fee_multiplier": multiplier,
            "slippage_pct": slippage,
            "effective_fee": stress_fee,
            "detail": detail,
            "funding_included": data_status["funding_data_ok"],
        },
        "criteria": criteria,
        "combinations_total": total_combos,
        "combinations_tested": tested_full,
        "backtests_run": tested,
        "backtests_attempted": attempts,
        "coverage_complete": complete,
        "coverage_gaps": coverage_gaps,
        "sampled": sampled,
        "window_months": args.window_months,
        "trials": {
            "prior": prior_count,
            "sieve_full_runs": tested_full,
            "sieve_window_runs": tested_windows,
            "sieve_runs": tested,
            "sieve_attempts": attempts,
            "total": total_trials,
        },
        "combos": records,
        "survivors": [record["id"] for record in survivors],
        "best": {
            "id": best.get("id"),
            "params": best.get("params"),
            "profit_total": best.get("profit_total"),
            "trades": best.get("trades"),
            "expectancy": best.get("expectancy"),
            "expectancy_ucb": best.get("expectancy_ucb"),
            "dsr": best.get("dsr"),
        },
        "best_ucb": best_ucb,
        "best_dsr": best_dsr,
        "max_profit": {
            "id": max_profit.get("id"),
            "profit_total": max_profit.get("profit_total"),
            "trades": max_profit.get("trades"),
        },
        "regime_breakdown": regime_breakdown,
        "verdict_hint": verdict_hint,
        "certainty_hint": certainty_hint,
        "reason": reason,
        "trials_file": str(trials_path),
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    trial_id = f"sieve-{thesis.get('id', 'unknown')}-{datetime.now().strftime('%Y%m%dT%H%M%S')}"
    result_files = [
        record["result_file"]
        for record in records
        if record.get("result_file")
    ]
    result_files.extend(
        row["result_file"]
        for record in records
        for row in record.get("windows", [])
        if row.get("result_file")
    )
    append_trial(
        trials_path,
        {
            "id": trial_id,
            "kind": "sieve",
            "count": max(1, attempts),
            "sharpes": [value for value in full_sharpes if value],
            "result_file": str(out_path),
            "result_files": result_files,
            "note": (
                f"{len(records)} combinations, {len(survivors)} survivors, "
                f"{attempts} backtest attempts, stress fee {stress_fee:.5f}"
            ),
            "added_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        },
    )

    print(
        f"sieve: {len(survivors)}/{len(records)} survivors, {attempts} backtest attempts "
        f"({tested} completed) in {elapsed:.1f}s; trials {prior_count} -> {total_trials}"
    )
    print(f"best: {best.get('id')} UCB {best_ucb} DSR {best_dsr}")
    print(f"VERDICT HINT: {verdict_hint} ({certainty_hint}) — {reason}")
    print(f"saved: {out_path}")
    print(f"trials: {trials_path}")


if __name__ == "__main__":
    main()
