#!/usr/bin/env python3
"""Collect dry-run (paper trade) numbers from the bot's REST API.

This is the measurement half of SKILL.md Phase 5. It reads the bot, saves raw
endpoint dumps, and *generates* the summary.json that score.py reads — no
hand-transcribed numbers, so the paper gate measures what the bot actually did.
Anything it cannot measure is written as null (never guessed).

Usage:
  python dryrun_collect.py --lab user_data/strategy_lab/<name> \
      --base-url http://127.0.0.1:8080 \
      --username $FT_USERNAME --password $FT_PASSWORD \
      [--backtest user_data/backtest_results/....zip] [--date YYYY-MM-DD]

Secrets come from arguments or env vars; they are never written to disk.
Outputs: <lab>/dryrun/<date>/raw/*.json and <lab>/dryrun/<date>/summary.json
Exit codes: 0 = collected, 2 = could not reach the bot or bad arguments.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    from freqtrade_client import FtRestClient
except ImportError:  # pragma: no cover - freqtrade-client ships with freqtrade
    FtRestClient = None  # type: ignore


def pick_strategy(raw: dict[str, Any]) -> dict[str, Any]:
    metadata = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
    if "strategy" in raw and isinstance(raw["strategy"], dict):
        strategies = raw["strategy"]
        strat = strategies.get(metadata.get("active_strategy", ""))
        if not isinstance(strat, dict):
            strat = next((v for v in strategies.values() if isinstance(v, dict)), {})
        return strat
    return raw


def load_backtest_profit(path: str | None) -> tuple[float | None, int | None]:
    """Total return fraction and trade count from a backtest result."""
    if not path:
        return None, None
    p = Path(path)
    if not p.exists():
        return None, None
    data: dict[str, Any]
    if p.suffix == ".zip":
        with zipfile.ZipFile(p) as zf:
            names = [
                n for n in zf.namelist()
                if n.endswith(".json")
                and not n.endswith("_config.json")
                and not n.endswith(".meta.json")
            ]
            if not names:
                return None, None
            with zf.open(names[0]) as fh:
                data = json.load(fh)
    else:
        data = json.loads(p.read_text(encoding="utf-8"))
    strat = pick_strategy(data)
    profit = strat.get("profit_total")
    trades = strat.get("total_trades")
    try:
        return (float(profit) if profit is not None else None,
                int(trades) if trades is not None else None)
    except (TypeError, ValueError):
        return None, None


def order_stats(trades: list[dict[str, Any]]) -> tuple[float | None, float | None]:
    """(fill_rate, unfilled_rate) over the orders of closed trades.

    fill_rate: filled amount / (filled + remaining) across all finished orders.
    unfilled_rate: orders with status 'expired' / all orders. Orders that are
    still open at collection time are excluded (their outcome is unknown).
    """
    filled_total = 0.0
    amount_total = 0.0
    expired = 0
    orders_total = 0
    for trade in trades:
        if trade.get("is_open"):
            continue
        for order in trade.get("orders") or []:
            status = str(order.get("status") or "")
            if status in ("open", "partially_filled"):
                continue
            orders_total += 1
            if status == "expired":
                expired += 1
            filled = float(order.get("filled") or 0.0)
            remaining = float(order.get("remaining") or 0.0)
            filled_total += filled
            amount_total += filled + remaining
    if amount_total <= 0 or orders_total == 0:
        return None, None
    return 100.0 * filled_total / amount_total, 100.0 * expired / orders_total


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab", required=True)
    ap.add_argument("--base-url", default=os.environ.get("FT_BASE_URL", "http://127.0.0.1:8080"))
    ap.add_argument("--username", default=os.environ.get("FT_USERNAME"))
    ap.add_argument("--password", default=os.environ.get("FT_PASSWORD"))
    ap.add_argument("--backtest", help="result json/zip for the profit-match ratio")
    ap.add_argument("--date", help="YYYY-MM-DD; default today")
    ap.add_argument("--timeout", type=int, default=30)
    args = ap.parse_args()

    if FtRestClient is None:
        raise SystemExit("freqtrade-client not importable; run with .venv/bin/python")
    if not args.username or not args.password:
        raise SystemExit(
            "no API credentials: pass --username/--password or set FT_USERNAME/FT_PASSWORD"
        )

    date = args.date or datetime.now().astimezone().date().isoformat()
    out_dir = Path(args.lab) / "dryrun" / date
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    client = FtRestClient(args.base_url, args.username, args.password, timeout=args.timeout)

    def fetch(name: str, method) -> Any:
        try:
            data = method()
        except Exception as exc:  # noqa: BLE001 - recorded, never guessed
            data = {"error": f"{type(exc).__name__}: {exc}"}
        (raw_dir / f"{name}.json").write_text(json.dumps(data, indent=2, default=str) + "\n",
                                              encoding="utf-8")
        return data

    ping = fetch("ping", client.ping)
    health = fetch("health", client.health)
    status = fetch("status", client.status)
    profit = fetch("profit", client.profit)
    trades = fetch("trades", client.trades)
    logs = fetch("logs", client.logs)
    balance = fetch("balance", client.balance)

    def unreachable(payload: Any) -> bool:
        """freqtrade-client returns {'status': 'not_running'} instead of raising."""
        return isinstance(payload, dict) and (
            payload.get("error") is not None or payload.get("status") == "not_running"
        )

    if unreachable(ping) or unreachable(health):
        print(f"cannot reach the bot at {args.base_url} (is api_server enabled in the config?)")
        print("start it with: .venv/bin/freqtrade trade -c <config> --strategy <Name>")
        raise SystemExit(2)

    # --- measured summary (score.py reads these keys) ---
    closed_trades = profit.get("closed_trade_count") if isinstance(profit, dict) else None
    profit_closed_coin = profit.get("profit_closed_coin") if isinstance(profit, dict) else None
    profit_closed_pct = profit.get("profit_closed_percent_sum") if isinstance(profit, dict) else None

    fill_rate, unfilled_rate = order_stats(trades if isinstance(trades, list) else [])

    bt_profit, bt_trades = load_backtest_profit(args.backtest)
    profit_match = None
    if profit_closed_pct is not None and bt_profit not in (None, 0):
        # Both sides are fractions of the starting wallet, so the ratio is
        # comparable even if the paper wallet differs from the backtest wallet.
        profit_match = float(profit_closed_pct) / float(bt_profit)

    days_running = None
    if isinstance(trades, list) and trades:
        dates = [t.get("open_date") for t in trades if t.get("open_date")]
        if dates:
            try:
                first = datetime.fromisoformat(str(min(dates)).replace("Z", "+00:00"))
                days_running = (datetime.now(first.tzinfo) - first).days
            except ValueError:
                days_running = None

    error_count = None
    if isinstance(logs, dict):
        lines = logs.get("logs") or []
        error_count = sum(1 for ln in lines if "ERROR" in str(ln))
    elif isinstance(logs, list):
        error_count = sum(1 for ln in logs if "ERROR" in str(ln))

    loop_lag_ok = None
    if isinstance(health, dict):
        stamp = health.get("last_process_ts")
        if stamp is not None:
            age = datetime.now().timestamp() - float(stamp)
            loop_lag_ok = bool(age < 120)

    summary = {
        "collected_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "base_url": args.base_url,
        "days_running": days_running,
        "closed_trades": closed_trades,
        "open_trades": len(status) if isinstance(status, list) else None,
        "fill_rate": fill_rate,
        "slippage_pct": None,  # needs signal-candle vs fill price; REST does not expose it
        "timeout_rate": unfilled_rate,
        "profit_match_ratio": profit_match,
        "profit_closed_coin": profit_closed_coin,
        "profit_closed_percent_sum": profit_closed_pct,
        "backtest_profit_total": bt_profit,
        "backtest_trades": bt_trades,
        "uptime_pct": None,  # no downtime record in REST; track it yourself
        "error_count": error_count,
        "loop_lag_ok": loop_lag_ok,
        "data_gaps": None,  # set true only with log evidence
        "issues": [],
        "notes": (
            "null = not measured, never guessed. slippage/uptime/data_gaps need extra "
            "evidence: log the bot's start time, compare signal candle vs fill, and "
            "watch logs for data errors."
        ),
    }
    out_path = out_dir / "summary.json"
    out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print(f"dry-run collected into {out_dir}")
    print(f"  closed trades {closed_trades}, open {summary['open_trades']}, "
          f"days running {days_running}")
    print(f"  fill {fill_rate if fill_rate is None else round(fill_rate, 1)}%, "
          f"unfilled {unfilled_rate if unfilled_rate is None else round(unfilled_rate, 1)}%, "
          f"errors {error_count}, loop lag ok {loop_lag_ok}")
    if profit_match is not None:
        print(f"  profit match {profit_match:.2f} (paper {float(profit_closed_pct):.2%} "
              f"vs backtest {float(bt_profit):.2%})")
    if isinstance(status, list) and not status and not closed_trades:
        print("  WARNING: no trades yet — days alone prove nothing; keep it running")
    print("  next: score the paper stage with:")
    print(f"    .venv/bin/python .opencode/skills/strategy-lab/score.py \\")
    print(f"      --backtest <latest-backtest.json> --dataset validation --stage paper \\")
    print(f"      --dryrun {out_path} --stability <lab>/stability.json \\")
    print(f"      --benchmark <lab>/benchmark.json --trials-file <lab>/trials.json \\")
    print(f"      --discipline <lab>/discipline.json --tree <lab>/tree/nodes \\")
    print(f"      --out <lab>/scorecards/paper-review.json")


if __name__ == "__main__":
    main()