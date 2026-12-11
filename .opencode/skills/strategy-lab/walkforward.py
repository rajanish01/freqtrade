#!/usr/bin/env python3
"""Walk-forward stability and benchmark builder.

Runs the same strategy over sequential windows, a doubled-fee run, and writes:
  - stability.json: windows, positive share, pairs positive, fee stress,
    correlation, regime tags
  - benchmark.json: BTC buy-and-hold and equal-weight buy-and-hold

The strategy parameters do not change between windows. This measures whether
the edge is stable, not whether it can be tuned.

Usage:
  walkforward.py --config <config> --strategy <Name> --timerange 20210101-20240630 \
      --window-months 6 --detail 5m --fee 0.001 \
      --out user_data/strategy_lab/<name>/stability.json \
      --benchmark-out user_data/strategy_lab/<name>/benchmark.json

  walkforward.py ... --dry-run     # plan + benchmark + correlation only
"""
from __future__ import annotations

import argparse
import calendar
import json
import math
import subprocess
import sys
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

try:
    import numpy as np
    import pandas as pd
except ImportError:  # pandas is a freqtrade dependency; keep a clear error
    np = None
    pd = None


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_timerange(value: str) -> tuple[date, date]:
    try:
        start_s, end_s = value.split("-")
        start = datetime.strptime(start_s[:8], "%Y%m%d").date()
        end = datetime.strptime(end_s[:8], "%Y%m%d").date()
    except ValueError as exc:
        raise SystemExit(f"bad timerange {value!r}; use YYYYMMDD-YYYYMMDD") from exc
    if start >= end:
        raise SystemExit("timerange start must be before end")
    return start, end


def add_months(value: date, months: int) -> date:
    month = value.month - 1 + months
    year = value.year + month // 12
    month = month % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def fmt(value: date) -> str:
    return value.strftime("%Y%m%d")


def data_dir(config: dict[str, Any]) -> Path:
    exchange = str(config.get("exchange", {}).get("name", ""))
    mode = str(config.get("trading_mode", "spot"))
    return Path("user_data/data") / exchange / ("futures" if mode == "futures" else "")


def pair_file(directory: Path, pair: str, timeframe: str, futures: bool) -> Path:
    base = pair.replace("/", "_").replace(":", "_")
    suffix = "-futures.feather" if futures else ".feather"
    return directory / f"{base}-{timeframe}{suffix}"


def read_close(path: Path, start: date, end: date) -> pd.Series | None:
    if pd is None or not path.exists():
        return None
    try:
        frame = pd.read_feather(path)
    except Exception:
        return None
    if "date" not in frame or "close" not in frame:
        return None
    frame["date"] = pd.to_datetime(frame["date"], utc=True)
    series = frame.set_index("date")["close"].astype(float).sort_index()
    series = series.loc[str(start) : str(end)]
    return series if not series.empty else None


def drawdown(series: pd.Series) -> float:
    peak = series.cummax()
    return float((series / peak - 1.0).min())


def benchmark(
    config: dict[str, Any],
    pairs: list[str],
    timeframe: str,
    start: date,
    end: date,
    btc_pair: str,
) -> dict[str, Any]:
    directory = data_dir(config)
    futures = str(config.get("trading_mode", "spot")) == "futures"
    returns: dict[str, float] = {}
    curves: dict[str, pd.Series] = {}
    for pair in pairs:
        series = read_close(pair_file(directory, pair, timeframe, futures), start, end)
        if series is None or len(series) < 2:
            continue
        returns[pair] = float(series.iloc[-1] / series.iloc[0] - 1.0)
        curves[pair] = series / series.iloc[0]

    btc_series = read_close(pair_file(directory, btc_pair, timeframe, futures), start, end)
    btc_return = None
    btc_dd = None
    btc_calmar = None
    if btc_series is not None and len(btc_series) >= 2:
        btc_return = float(btc_series.iloc[-1] / btc_series.iloc[0] - 1.0)
        btc_dd = drawdown(btc_series)
        btc_calmar = btc_return / abs(btc_dd) if btc_dd else None

    equal_return = None
    equal_dd = None
    equal_calmar = None
    if curves:
        normalized = pd.DataFrame(curves).dropna(how="all").ffill().dropna()
        if len(normalized) >= 2:
            equal_curve = normalized.mean(axis=1)
            equal_return = float(equal_curve.iloc[-1] / equal_curve.iloc[0] - 1.0)
            equal_dd = drawdown(equal_curve)
            equal_calmar = equal_return / abs(equal_dd) if equal_dd else None

    return {
        "window": f"{fmt(start)}-{fmt(end)}",
        "pairs": pairs,
        "pair_returns": returns,
        "btc_pair": btc_pair,
        "btc_return": btc_return,
        "btc_max_drawdown": btc_dd,
        "btc_calmar": btc_calmar,
        "equal_weight_return": equal_return,
        "equal_weight_max_drawdown": equal_dd,
        "equal_weight_calmar": equal_calmar,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def correlation(
    config: dict[str, Any], pairs: list[str], timeframe: str, start: date, end: date
) -> dict[str, Any]:
    if pd is None:
        return {"correlation_max": None, "correlation_ok": None, "pairs": 0}
    directory = data_dir(config)
    futures = str(config.get("trading_mode", "spot")) == "futures"
    daily: dict[str, pd.Series] = {}
    for pair in pairs:
        series = read_close(pair_file(directory, pair, timeframe, futures), start, end)
        if series is None or len(series) < 3:
            continue
        daily[pair] = series.resample("1D").last().pct_change().dropna()
    if len(daily) < 2:
        return {"correlation_max": None, "correlation_ok": None, "pairs": len(daily)}
    frame = pd.DataFrame(daily).dropna()
    if len(frame) < 3:
        return {"correlation_max": None, "correlation_ok": None, "pairs": len(daily)}
    corr = frame.corr()
    values = corr.where(~np.eye(len(corr), dtype=bool)).abs()
    maximum = float(values.max().max())
    return {
        "correlation_max": maximum,
        "correlation_ok": maximum <= 0.80,
        "pairs": len(daily),
    }


def btc_regime(
    config: dict[str, Any], timeframe: str, start: date, end: date, btc_pair: str
) -> dict[str, str]:
    directory = data_dir(config)
    futures = str(config.get("trading_mode", "spot")) == "futures"
    series = read_close(pair_file(directory, btc_pair, timeframe, futures), start, end)
    if series is None or len(series) < 220:
        return {}
    daily = series.resample("1D").last().dropna()
    if len(daily) < 220:
        return {}
    daily.index = [stamp.date() for stamp in daily.index]
    sma = daily.rolling(200).mean()
    tags: dict[str, str] = {}
    for day in pd.date_range(str(start), str(end), freq="1D"):
        key = day.date()
        if key not in daily.index:
            continue
        close = float(daily.loc[key])
        average = float(sma.loc[key])
        if pd.isna(average):
            continue
        prior = key - timedelta(days=30)
        rising = prior in sma.index and not pd.isna(sma.loc[prior]) and sma.loc[key] > sma.loc[prior]
        if close > average and rising:
            tags[str(key)] = "bull"
        elif close < average:
            tags[str(key)] = "bear"
        else:
            tags[str(key)] = "chop"
    return tags


def load_backtest(path: Path) -> dict[str, Any]:
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as zf:
            names = [
                n
                for n in zf.namelist()
                if n.endswith(".json")
                and not n.endswith("_config.json")
                and not n.endswith(".meta.json")
            ]
            if not names:
                raise SystemExit(f"no result json inside {path}")
            with zf.open(names[0]) as fh:
                return json.load(fh)
    return load_json(path)


def run_backtest(
    freqtrade: str,
    strategy: str,
    config: str,
    timerange: str,
    fee: float,
    detail: str | None,
    out_dir: Path,
    note: str,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    command = [
        freqtrade,
        "backtesting",
        "-s",
        strategy,
        "-c",
        config,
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
    if detail:
        command.extend(["--timeframe-detail", detail])
    print("running:", " ".join(command))
    result = subprocess.run(command, text=True, capture_output=True)
    if result.returncode != 0:
        print(result.stdout[-2000:])
        print(result.stderr[-2000:], file=sys.stderr)
        raise SystemExit(f"backtest failed: {timerange}")
    marker = out_dir / ".last_result.json"
    if marker.exists():
        try:
            name = json.loads(marker.read_text(encoding="utf-8")).get("latest_backtest")
        except (OSError, json.JSONDecodeError):
            name = None
        if name and (out_dir / name).exists():
            latest = out_dir / name
            raw = load_backtest(latest)
            return summarize_result(latest, raw)
    files = [
        p
        for p in list(out_dir.glob("*.json")) + list(out_dir.glob("*.zip"))
        if not p.name.endswith("_config.json")
        and not p.name.endswith(".meta.json")
        and p.name != ".last_result.json"
    ]
    if not files:
        raise SystemExit(f"no result in {out_dir}")
    latest = max(files, key=lambda p: p.stat().st_mtime)
    raw = load_backtest(latest)
    return summarize_result(latest, raw)


def summarize_result(latest: Path, raw: dict[str, Any]) -> dict[str, Any]:
    strategies = raw.get("strategy", {})
    strat = next((v for v in strategies.values() if isinstance(v, dict)), raw)
    returns = [
        float(t.get("profit_ratio") or 0.0)
        for t in strat.get("trades", [])
        if t.get("profit_ratio") is not None
    ]
    return {
        "result_file": str(latest),
        "profit_total": float(strat.get("profit_total") or 0.0),
        "trades": int(strat.get("total_trades") or len(returns)),
        "max_drawdown": float(
            strat.get("max_drawdown") or strat.get("max_drawdown_account") or 0.0
        ),
        "profit_factor": strat.get("profit_factor"),
        "results_per_pair": strat.get("results_per_pair", []),
        "funding_fees": sum(float(t.get("funding_fees") or 0.0) for t in strat.get("trades", [])),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--strategy", required=True)
    ap.add_argument("--timerange", required=True)
    ap.add_argument("--window-months", type=int, default=6)
    ap.add_argument("--fee", type=float, default=0.001)
    ap.add_argument("--detail")
    ap.add_argument("--btc-pair", default="BTC/USDT:USDT")
    ap.add_argument("--out", required=True)
    ap.add_argument("--benchmark-out", required=True)
    ap.add_argument("--freqtrade", default=".venv/bin/freqtrade")
    ap.add_argument("--backtest-dir")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-windows", type=int)
    ap.add_argument("--allow-missing-detail", action="store_true")
    args = ap.parse_args()

    config = load_json(Path(args.config))
    pairs = list(config.get("exchange", {}).get("pair_whitelist", []))
    timeframe = str(config.get("timeframe", "1h"))
    start, end = parse_timerange(args.timerange)
    futures = str(config.get("trading_mode", "spot")) == "futures"

    if args.detail:
        directory = data_dir(config)
        missing = [
            p
            for p in pairs
            if not pair_file(directory, p, args.detail, futures).exists()
        ]
        if missing and not args.allow_missing_detail:
            raise SystemExit(
                "detail data missing for: " + ", ".join(missing) + " (download it or pass --allow-missing-detail)"
            )

    bench = benchmark(config, pairs, timeframe, start, end, args.btc_pair)
    corr = correlation(config, pairs, timeframe, start, end)
    regime_tags = btc_regime(config, timeframe, start, end, args.btc_pair)

    bench_path = Path(args.benchmark_out)
    bench_path.parent.mkdir(parents=True, exist_ok=True)
    bench_path.write_text(json.dumps(bench, indent=2) + "\n", encoding="utf-8")

    windows: list[tuple[date, date]] = []
    cursor = start
    while cursor < end:
        window_end = min(add_months(cursor, args.window_months), end)
        if (window_end - cursor).days >= 7:
            windows.append((cursor, window_end))
        cursor = window_end
    if args.max_windows:
        windows = windows[: args.max_windows]

    if args.dry_run:
        print(f"benchmark: BTC {bench['btc_return']}, equal-weight {bench['equal_weight_return']}")
        print(f"correlation: {corr}")
        print(f"windows: {len(windows)}")
        for window_start, window_end in windows:
            print(f"  {fmt(window_start)}-{fmt(window_end)}")
        print("dry run: no backtests executed")
        return

    out_dir = Path(args.backtest_dir or (Path(args.out).parent / "walkforward"))
    full = run_backtest(
        args.freqtrade,
        args.strategy,
        args.config,
        args.timerange,
        args.fee,
        args.detail,
        out_dir / "full",
        "walkforward: full range",
    )
    double = run_backtest(
        args.freqtrade,
        args.strategy,
        args.config,
        args.timerange,
        args.fee * 2,
        args.detail,
        out_dir / "fee2x",
        "walkforward: doubled fee",
    )

    window_rows: list[dict[str, Any]] = []
    for window_start, window_end in windows:
        row = run_backtest(
            args.freqtrade,
            args.strategy,
            args.config,
            f"{fmt(window_start)}-{fmt(window_end)}",
            args.fee,
            args.detail,
            out_dir / f"{fmt(window_start)}_{fmt(window_end)}",
            f"walkforward: {fmt(window_start)}-{fmt(window_end)}",
        )
        row["start"] = str(window_start)
        row["end"] = str(window_end)
        row["regime"] = regime_tags.get(str(window_end), "unknown")
        window_rows.append(row)

    positive = sum(1 for row in window_rows if row["profit_total"] > 0)
    wf_pct = 100.0 * positive / len(window_rows) if window_rows else None

    per_pair = [
        row for row in full.get("results_per_pair", []) if row.get("key") not in (None, "TOTAL")
    ]
    if per_pair:
        pairs_positive = 100.0 * sum(1 for row in per_pair if float(row.get("profit_total") or 0) > 0) / len(per_pair)
    else:
        pairs_positive = None

    stability = {
        "window_months": args.window_months,
        "windows": window_rows,
        "walkforward_positive_pct": wf_pct,
        "pairs_positive_pct": pairs_positive,
        "fee_double_ok": bool(double["profit_total"] > 0),
        "fee_double_profit": double["profit_total"],
        "correlation_max": corr.get("correlation_max"),
        "correlation_ok": corr.get("correlation_ok"),
        # Reporting context only: the 0.80 pass/fail threshold is unchanged.
        # Five liquid majors are structurally ~0.8 correlated, so a small
        # universe can fail this gate through universe size alone — the
        # honest fix is a wider declared pair set, not a lower bar.
        "correlation_pairs": corr.get("pairs"),
        "correlation_threshold": 0.80,
        "plateau_ok": None,
        "full": full,
        "benchmark": str(bench_path),
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "command": " ".join(sys.argv),
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(stability, indent=2) + "\n", encoding="utf-8")

    print(
        f"walk-forward: {positive}/{len(window_rows)} positive ({wf_pct:.0f}%), "
        f"pairs {pairs_positive if pairs_positive is None else round(pairs_positive)}%, "
        f"fee2x {'ok' if stability['fee_double_ok'] else 'fail'}, "
        f"corr {corr.get('correlation_max')}"
    )
    print(f"BTC {bench['btc_return']}, equal-weight {bench['equal_weight_return']}")
    corr_note = (
        f" ({corr.get('pairs')} pairs measured)"
        if corr.get("pairs") is not None
        else ""
    )
    print(
        f"correlation context: max {corr.get('correlation_max')} "
        f"against threshold 0.80{corr_note}"
    )
    print(f"saved: {out_path}")
    print(f"saved: {bench_path}")


if __name__ == "__main__":
    main()
