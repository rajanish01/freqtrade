#!/usr/bin/env python3
"""Lint a strategy-lab setup before spending compute.

Checks config safety, dry-run shape, data readiness, protections,
strategy hazards, result metadata, capabilities and (optionally) a tree node's
config diff against its parent.

Usage:
  lint.py --config user_data/configs/<name>.dryrun.json \
          [--strategy user_data/strategies/<Name>.py] [--detail 5m] \
          [--result <backtest.json|zip>] [--node tree/nodes/n001.json] \
          [--thesis thesis.json] [--capabilities] [--json-out PATH]

Exit codes: 0 = clean, 1 = warnings, 2 = errors.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import zipfile
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent
SECRET_KEYS = {"key", "secret", "password", "token", "api_key", "secret_key", "apikey"}
PLACEHOLDERS = {"", "change_me", "changeme", "your_key", "your_secret", "xxx", "***"}


class Report:
    def __init__(self) -> None:
        self.items: list[dict[str, str]] = []

    def add(self, level: str, code: str, message: str, fix: str = "") -> None:
        self.items.append({"level": level, "code": code, "message": message, "fix": fix})

    def error(self, code: str, message: str, fix: str = "") -> None:
        self.add("error", code, message, fix)

    def warn(self, code: str, message: str, fix: str = "") -> None:
        self.add("warn", code, message, fix)

    def ok(self, code: str, message: str) -> None:
        self.add("ok", code, message)

    def counts(self) -> tuple[int, int, int]:
        errors = sum(1 for i in self.items if i["level"] == "error")
        warns = sum(1 for i in self.items if i["level"] == "warn")
        oks = sum(1 for i in self.items if i["level"] == "ok")
        return errors, warns, oks


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def walk_secrets(node: Any, path: str = "") -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if isinstance(node, dict):
        for key, value in node.items():
            child = f"{path}.{key}" if path else str(key)
            if str(key).lower() in SECRET_KEYS and isinstance(value, str):
                if value.strip().lower() not in PLACEHOLDERS:
                    found.append((child, value))
            found.extend(walk_secrets(value, child))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            found.extend(walk_secrets(value, f"{path}[{index}]"))
    return found


def data_path(datadir: Path, pair: str, timeframe: str, futures: bool, kind: str) -> Path:
    base = pair.replace("/", "_").replace(":", "_")
    if futures:
        name = f"{base}-{timeframe}-{kind}.feather" if kind != "futures" else f"{base}-{timeframe}-futures.feather"
    else:
        name = f"{base}-{timeframe}.feather"
    return datadir / name


def check_data(config: dict[str, Any], detail: str | None, report: Report) -> None:
    exchange = str(config.get("exchange", {}).get("name", ""))
    mode = str(config.get("trading_mode", "spot"))
    timeframe = str(config.get("timeframe", ""))
    pairs = list(config.get("exchange", {}).get("pair_whitelist", []))
    if not exchange or not timeframe or not pairs:
        report.error("data.config", "exchange, timeframe or pair_whitelist missing")
        return
    datadir = Path("user_data/data") / exchange / ("futures" if mode == "futures" else "")
    if not datadir.exists():
        report.error("data.dir", f"data directory missing: {datadir}", "download data first")
        return
    futures = mode == "futures"
    missing_base = [p for p in pairs if not data_path(datadir, p, timeframe, futures, "futures").exists()]
    if missing_base:
        report.error(
            "data.base",
            f"missing {timeframe} data for: {', '.join(missing_base)}",
            "run freqtrade download-data",
        )
    else:
        report.ok("data.base", f"{timeframe} data present for all pairs")

    if detail:
        missing_detail = [p for p in pairs if not data_path(datadir, p, detail, futures, "futures").exists()]
        if missing_detail:
            report.error(
                "data.detail",
                f"detail {detail} missing for: {', '.join(missing_detail)}",
                "download the detail timeframe or do not claim detailed fills",
            )
        else:
            report.ok("data.detail", f"{detail} detail data present for all pairs")

    if futures:
        missing_funding = [
            p for p in pairs if not data_path(datadir, p, timeframe, True, "funding_rate").exists()
        ]
        if missing_funding:
            report.warn(
                "data.funding",
                f"funding data missing for: {', '.join(missing_funding)}",
                "download funding_rate; otherwise perp results ignore funding",
            )
        else:
            report.ok("data.funding", "funding data present")
        missing_mark = [
            p for p in pairs if not data_path(datadir, p, timeframe, True, "mark").exists()
        ]
        if missing_mark:
            report.warn(
                "data.mark",
                f"mark data missing for: {', '.join(missing_mark)}",
                "download mark prices for liquidation realism",
            )


def check_config(config: dict[str, Any], path: Path, report: Report) -> None:
    if not path.name.endswith(".dryrun.json"):
        report.error("config.name", "config filename must end in .dryrun.json")
    if config.get("dry_run") is not True:
        report.error("config.dry_run", "dry_run must be true", "set dry_run: true")
    else:
        report.ok("config.dry_run", "dry run is on")

    for field in ("stake_currency", "stake_amount", "max_open_trades", "timeframe", "trading_mode"):
        if field not in config:
            report.error("config.field", f"missing {field}")
    if config.get("stake_amount") in ("unlimited", "Unlimited"):
        report.error("config.stake", "stake_amount is unlimited", "set a fixed or bounded stake")
    if config.get("max_open_trades") == -1:
        report.warn("config.trades", "max_open_trades is unlimited", "set a finite cap")

    secrets = walk_secrets(config)
    if secrets:
        for where, _value in secrets:
            report.error("config.secret", f"secret-looking value in {where}", "use env vars")
    else:
        report.ok("config.secrets", "no secrets in config")

    pairs = list(config.get("exchange", {}).get("pair_whitelist", []))
    if len(pairs) != len(set(pairs)):
        report.error("config.pairs", "duplicate pairs in pair_whitelist")
    if pairs != sorted(pairs):
        report.warn(
            "config.pair_order",
            "pair_whitelist is not sorted; order changes results",
            "sort the list and treat any reorder as its own node",
        )
    else:
        report.ok("config.pair_order", "pair_whitelist sorted")

    protections = config.get("protections")
    if protections:
        # Current freqtrade rejects a config "protections" block outright
        # (deprecated_settings). Protections belong in the strategy's
        # `protections` property; telling the agent to add them to the
        # config breaks every backtest. See freqtrade-toolbox.md traps.
        report.error(
            "config.protections",
            "config protections block is rejected by current freqtrade",
            "move protections into the strategy `protections` property",
        )
    else:
        report.ok(
            "config.protections",
            "no config protections block (protections are strategy-owned)",
        )

    order_types = config.get("order_types", {})
    for field in ("entry", "exit", "stoploss", "emergency_exit"):
        if field not in order_types:
            report.warn("config.order_types", f"order_types.{field} missing")
    if "unfilledtimeout" not in config:
        report.warn("config.timeout", "unfilledtimeout missing", "set entry/exit timeouts")
    if config.get("trading_mode") == "futures" and "margin_mode" not in config:
        report.error("config.margin", "futures config needs margin_mode")


def check_strategy(path: Path, report: Report) -> None:
    if not path.exists():
        report.error("strategy.missing", f"strategy file not found: {path}")
        return
    text = path.read_text(encoding="utf-8")
    if "INTERFACE_VERSION" not in text:
        report.warn("strategy.interface", "INTERFACE_VERSION not found")
    if "startup_candle_count" not in text:
        report.warn("strategy.startup", "startup_candle_count not found", "recursive-analysis needs it")
    if "protections" not in text:
        report.warn("strategy.protections", "no protections property/attribute in strategy")
    elif "MaxDrawdown" not in text:
        report.warn(
            "strategy.max_drawdown",
            "protections have no MaxDrawdown brake",
            "add MaxDrawdown to the strategy protections property",
        )
    else:
        report.ok("strategy.protections", "strategy protections include MaxDrawdown")
    if "use_custom_stoploss = True" in text and "trailing_stop = True" in text:
        report.warn(
            "strategy.trailing",
            "trailing_stop is ignored when use_custom_stoploss is on",
            "remove trailing settings or the custom stop",
        )
    if "use_custom_roi = True" in text:
        report.warn(
            "strategy.roi",
            "use_custom_roi overrides minimal_roi; minimal_roi is only a fallback",
        )
    if "can_short = True" not in text:
        report.warn(
            "strategy.short",
            "can_short is not true; shorts unavailable",
            "set can_short = True and add enter_short/exit_short only if the thesis declares a short side",
        )
    report.ok("strategy.file", f"strategy file loaded: {path.name}")


def find_meta(result: Path) -> dict[str, Any]:
    meta_path = result.with_suffix(".meta.json")
    if not meta_path.exists():
        return {}
    raw = load_json(meta_path)
    if isinstance(raw, dict):
        if "timeframe_detail" in raw or "notes" in raw:
            return raw
        for value in raw.values():
            if isinstance(value, dict) and ("timeframe_detail" in value or "notes" in value):
                return value
    return {}


def check_result(result: Path, detail: str | None, report: Report) -> None:
    if not result.exists():
        report.error("result.missing", f"result not found: {result}")
        return
    meta = find_meta(result)
    if not meta:
        report.warn("result.meta", "no .meta.json next to the result", "keep the meta file")
        return
    detail_used = meta.get("timeframe_detail")
    notes = str(meta.get("notes") or "").strip()
    if not detail_used:
        report.error(
            "result.detail",
            "result has no timeframe_detail",
            "re-run with --timeframe-detail",
        )
    elif detail and str(detail_used) != str(detail):
        report.error("result.detail", f"detail used {detail_used} != requested {detail}")
    else:
        report.ok("result.detail", f"detail timeframe used: {detail_used}")
    if not notes:
        report.error("result.notes", "result has no note", "add --notes '<node>: <one change>'")
    else:
        report.ok("result.notes", "note present")


def result_config(result: Path) -> dict[str, Any] | None:
    if result.suffix == ".zip":
        with zipfile.ZipFile(result) as zf:
            names = [n for n in zf.namelist() if n.endswith("_config.json")]
            if not names:
                return None
            with zf.open(names[0]) as fh:
                return json.load(fh)
    candidate = result.with_name(result.stem + "_config.json")
    if candidate.exists():
        return load_json(candidate)
    return None


def normalize_config(config: dict[str, Any]) -> dict[str, Any]:
    drop = {"$schema", "config_files", "api_server", "internals", "telegram", "discord", "webhook"}
    clean = {k: v for k, v in config.items() if k not in drop}
    exchange = dict(clean.get("exchange", {}))
    exchange.pop("ccxt_config", None)
    exchange.pop("ccxt_async_config", None)
    clean["exchange"] = exchange
    return clean


def diff_configs(parent: dict[str, Any], node: dict[str, Any]) -> list[str]:
    diffs: list[str] = []

    def walk(a: Any, b: Any, path: str) -> None:
        if type(a) is not type(b):
            diffs.append(path or "<root>")
            return
        if isinstance(a, dict):
            for key in sorted(set(a) | set(b)):
                walk(a.get(key), b.get(key), f"{path}.{key}" if path else key)
        elif isinstance(a, list):
            if a != b:
                diffs.append(path or "<root>")
        elif a != b:
            diffs.append(path or "<root>")

    walk(parent, node, "")
    return diffs


def check_node(node_path: Path, report: Report) -> None:
    node = load_json(node_path)
    lab = node_path.parent.parent.parent
    declared = node.get("change", {})
    node_result = node.get("result_file")
    if not node_result:
        report.warn("node.result", "node has no result_file")
        return
    node_file = lab / node_result
    node_config = result_config(node_file)
    if node_config is None:
        report.warn("node.config", f"cannot read config from {node_file}")
        return

    parent_id = node.get("parent")
    parent_file = lab / "tree" / "nodes" / f"{parent_id}.json"
    if not parent_file.exists():
        report.warn("node.parent", f"parent node not found: {parent_id}")
        return
    parent = load_json(parent_file)
    parent_result = parent.get("result_file")
    if not parent_result:
        report.warn("node.parent_result", f"parent {parent_id} has no result")
        return
    parent_config = result_config(lab / parent_result)
    if parent_config is None:
        report.warn("node.parent_config", f"cannot read config from {parent_result}")
        return

    parent_norm = normalize_config(parent_config)
    node_norm = normalize_config(node_config)
    diffs = diff_configs(parent_norm, node_norm)

    parent_pairs = list(parent_config.get("exchange", {}).get("pair_whitelist", []))
    node_pairs = list(node_config.get("exchange", {}).get("pair_whitelist", []))
    pair_order_changed = parent_pairs != node_pairs and sorted(parent_pairs) == sorted(node_pairs)
    if pair_order_changed:
        report.error(
            "node.pair_order",
            "pair order changed without a pair-set change",
            "restore the parent order; reordering is a hidden variable",
        )

    if len(diffs) > 1:
        report.warn(
            "node.multi_change",
            f"{len(diffs)} config fields differ: {', '.join(diffs[:8])}",
            f"declared change: {declared}",
        )
    elif diffs:
        report.ok("node.one_change", f"one config field differs: {diffs[0]}")
    else:
        report.ok("node.one_change", "no config difference; change is in strategy code")

    field = str(declared.get("field", "")) if isinstance(declared, dict) else ""
    if diffs and field and not any(field in d for d in diffs):
        report.warn(
            "node.declared",
            f"declared change '{field}' does not match config diff {diffs}",
            "verify the strategy diff manually",
        )


def check_thesis(path: Path, report: Report) -> None:
    thesis = load_json(path)
    thesis_id = str(thesis.get("id") or "")
    if not thesis_id.startswith("thesis-"):
        report.error("thesis.id", "thesis id must look like thesis-YYYYMMDD-slug")
    for field in ("strategy", "config", "thesis", "space", "costs", "windows", "kill_criteria"):
        if not thesis.get(field):
            report.error("thesis.field", f"missing {field}")
    windows = thesis.get("windows", {})
    for name in ("research", "validation", "locked"):
        if not windows.get(name):
            report.error("thesis.window", f"missing {name} window")

    def parse_range(value: str) -> tuple[str, str] | None:
        match = re.fullmatch(r"(\d{8})-(\d{8})", str(value))
        return (match.group(1), match.group(2)) if match else None

    ranges = {name: parse_range(str(windows.get(name, ""))) for name in ("research", "validation", "locked")}
    locked = ranges["locked"]
    for name in ("research", "validation"):
        current = ranges[name]
        if current and locked and not (current[1] < locked[0] or locked[1] < current[0]):
            report.error("thesis.overlap", f"{name} window overlaps the locked window")

    ledger_path = SKILL_DIR / "decisions.json"
    if ledger_path.exists():
        ledger = load_json(ledger_path)
        for decision in ledger.get("decisions", []):
            if decision.get("thesis_id") == thesis_id:
                report.error(
                    "thesis.killed",
                    f"thesis {thesis_id} is already in the decisions ledger",
                    "a new idea needs a new thesis ID",
                )
    report.ok("thesis.file", f"thesis {thesis_id} loaded")


def check_capabilities(report: Report) -> None:
    checks = {
        "hyperopt": ["optuna", "cmaes", "sklearn"],
        "freqai": ["lightgbm", "xgboost", "sklearn"],
        "freqai_rl": ["torch", "stable_baselines3", "gymnasium"],
        "plot": ["plotly"],
    }
    for feature, modules in checks.items():
        missing = [m for m in modules if importlib.util.find_spec(m) is None]
        if missing:
            report.warn(
                f"capability.{feature}",
                f"{feature} dependencies missing: {', '.join(missing)}",
                f"pip install -e '.[{feature}]' (ask the user first)",
            )
        else:
            report.ok(f"capability.{feature}", f"{feature} dependencies present")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--strategy")
    ap.add_argument("--detail")
    ap.add_argument("--result")
    ap.add_argument("--node")
    ap.add_argument("--thesis")
    ap.add_argument("--capabilities", action="store_true")
    ap.add_argument("--json-out")
    args = ap.parse_args()

    report = Report()
    config_path = Path(args.config)
    if not config_path.exists():
        report.error("config.missing", f"config not found: {config_path}")
    else:
        config = load_json(config_path)
        check_config(config, config_path, report)
        check_data(config, args.detail, report)

    if args.strategy:
        check_strategy(Path(args.strategy), report)
    if args.result:
        check_result(Path(args.result), args.detail, report)
    if args.node:
        check_node(Path(args.node), report)
    if args.thesis:
        check_thesis(Path(args.thesis), report)
    if args.capabilities:
        check_capabilities(report)

    errors, warns, oks = report.counts()
    for item in report.items:
        if item["level"] == "ok":
            continue
        mark = "ERROR" if item["level"] == "error" else "WARN "
        print(f"{mark} [{item['code']}] {item['message']}")
        if item["fix"]:
            print(f"       fix: {item['fix']}")
    print(f"summary: {errors} errors, {warns} warnings, {oks} checks passed")

    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(
                {"errors": errors, "warnings": warns, "checks": report.items},
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"saved: {out}")

    raise SystemExit(2 if errors else 1 if warns else 0)


if __name__ == "__main__":
    main()
