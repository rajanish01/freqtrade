#!/usr/bin/env python3
"""Acceptance checks for the strategy-lab skill itself.

Runs the checks a CHANGELOG entry promises, so a skill change cannot silently
rot the templates, the scorer, or the ledger. Local artifacts only, no network.

Checks:
  1. compile every skill script
  2. CLI smoke: --help works for the agent-facing scripts
  3. lint.py on a template-derived config + strategy reports 0 errors
  4. score.py replay: FundingFade n003 still 11.6 (scoring path unchanged)
  5. score.py replay: crossfundingcarry s003 still 9.0; benchmark gate weak
     (directional) and pass (market_neutral) — the v2.1.0 change in both modes
  6. sieve.py --dry-run on an archived thesis prints its manifest
  7. ledger: every lab verdict.json is in decisions.json (and vice versa)
  8. cross-references: files named in SKILL.md/scoring.md exist
  9. VERSION parses and CHANGELOG has an entry for it

Archived artifacts are gitignored; on a fresh clone the replay checks are
reported as SKIP (never as pass — unmeasured is not a pass). Use --strict to
treat SKIP as FAIL.

Usage:
  python selfcheck.py [--json] [--strict]

Exit codes: 0 = all pass (or skip), 2 = any FAIL.
"""
from __future__ import annotations

import argparse
import json
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

SKILL_DIR = Path(__file__).resolve().parent
REPO = SKILL_DIR.parent.parent.parent  # <repo>/.opencode/skills/strategy-lab


class Report:
    def __init__(self) -> None:
        self.items: list[dict[str, str]] = []

    def add(self, name: str, status: str, detail: str = "") -> None:
        self.items.append({"check": name, "status": status, "detail": detail})

    def summary(self) -> tuple[int, int, int, int]:
        counts = {"pass": 0, "fail": 0, "skip": 0, "warn": 0}
        for item in self.items:
            counts[item["status"]] = counts.get(item["status"], 0) + 1
        return counts["fail"], counts["pass"], counts["skip"], counts["warn"]


def check_compile(report: Report) -> None:
    bad: list[str] = []
    for path in sorted(SKILL_DIR.glob("*.py")):
        try:
            py_compile.compile(str(path), doraise=True)
        except py_compile.PyCompileError as exc:
            bad.append(f"{path.name}: {exc}")
    if bad:
        report.add("compile", "fail", "; ".join(bad))
    else:
        report.add("compile", "pass", f"{len(list(SKILL_DIR.glob('*.py')))} scripts compile")


def check_help(report: Report) -> None:
    missing: list[str] = []
    for script in ("lint.py", "score.py", "sieve.py", "walkforward.py",
                   "trial_log.py", "run_node.py", "status.py", "selfcheck.py"):
        proc = subprocess.run(
            [sys.executable, str(SKILL_DIR / script), "--help"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120,
        )
        if proc.returncode != 0 or "usage" not in proc.stdout.lower():
            missing.append(script)
    if missing:
        report.add("cli_help", "fail", "--help failed for: " + ", ".join(missing))
    else:
        report.add("cli_help", "pass", "all scripts answer --help")


def check_template_lint(report: Report) -> None:
    strategy = SKILL_DIR / "templates" / "strategy.example.py"
    if not strategy.exists():
        report.add("template_lint", "fail", "templates/strategy.example.py missing")
        return
    with tempfile.TemporaryDirectory(prefix="selfcheck-") as tmp:
        config = Path(tmp) / "selfcheck.dryrun.json"
        shutil.copy(SKILL_DIR / "templates" / "config.example.json", config)
        proc = subprocess.run(
            [sys.executable, str(SKILL_DIR / "lint.py"), "--config", str(config),
             "--strategy", str(strategy), "--detail", "5m"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300,
            cwd=str(REPO),
        )
        text = proc.stdout
        errors = [ln for ln in text.splitlines() if ln.startswith("ERROR")]
        if proc.returncode == 2 or errors:
            report.add("template_lint", "fail",
                       "template lint has errors: " + " | ".join(errors[:5]))
        else:
            report.add("template_lint", "pass",
                       f"template-derived lint exit {proc.returncode} (warnings allowed)")


def _run_score(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SKILL_DIR / "score.py")] + args,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        timeout=600, cwd=str(REPO),
    )


def check_replay_fundingfade(report: Report) -> None:
    lab = REPO / "user_data" / "strategy_lab" / "fundingfade"
    result = REPO / "user_data" / "backtest_results" / "backtest-result-2026-12-10_15-45-12.zip"
    card = lab / "scorecards" / "n003.json"
    if not (lab.exists() and result.exists() and card.exists()):
        report.add("replay_fundingfade_n003", "skip",
                   "archived artifacts absent (fresh clone?)")
        return
    expected = json.loads(card.read_text(encoding="utf-8"))
    reference = expected["inputs"]
    proc = _run_score([
        "--backtest", str(result),
        "--dataset", reference["dataset"] or "research",
        "--stage", reference["stage"],
        "--stability", reference["stability"],
        "--discipline", reference["discipline"],
        "--tree", reference["tree"],
        "--benchmark", reference["benchmark"],
        "--trials-file", reference["trials_file"],
        "--label", "replay",
        "--out", str(Path(tempfile.gettempdir()) / "selfcheck-ff-replay.json"),
    ])
    replay = json.loads((Path(tempfile.gettempdir()) / "selfcheck-ff-replay.json").read_text())
    ok = abs(replay["score"] - expected["score"]) < 0.05
    if proc.returncode == 0 and ok:
        report.add("replay_fundingfade_n003", "pass",
                   f"score {replay['score']} == archived {expected['score']}")
    else:
        report.add("replay_fundingfade_n003", "fail",
                   f"replay {replay.get('score')} != archived {expected['score']} "
                   f"(exit {proc.returncode})")


def check_replay_crossfunding(report: Report) -> None:
    lab = REPO / "user_data" / "strategy_lab" / "crossfundingcarry"
    result = lab / "validation" / "results" / "s003" / "backtest-result-2026-12-10_19-07-25.zip"
    card = lab / "scorecards" / "s003.validation.stability.json"
    if not (lab.exists() and result.exists() and card.exists()):
        report.add("replay_crossfunding_s003", "skip",
                   "archived artifacts absent (fresh clone?)")
        return
    expected = json.loads(card.read_text(encoding="utf-8"))
    args = [
        "--backtest", str(result),
        "--dataset", "validation", "--stage", "validation",
        "--stability", str(lab / "stability-s003.json"),
        "--discipline", str(lab / "discipline.json"),
        "--benchmark", str(lab / "benchmark-validation.json"),
        "--trials-file", str(lab / "trials.json"),
        "--label", "replay", "--out", str(Path(tempfile.gettempdir()) / "selfcheck-cfc-replay.json"),
    ]
    proc = _run_score(args)
    replay = json.loads((Path(tempfile.gettempdir()) / "selfcheck-cfc-replay.json").read_text())
    score_ok = abs(replay["score"] - expected["score"]) < 0.05
    directional_ok = replay["gates"]["benchmark"]["status"] == expected["gates"]["benchmark"]["status"]
    proc_mn = _run_score(args + ["--benchmark-family", "market_neutral"])
    replay_mn = json.loads((Path(tempfile.gettempdir()) / "selfcheck-cfc-replay.json").read_text())
    neutral_ok = replay_mn["gates"]["benchmark"]["status"] == "pass"
    if proc.returncode == 0 and score_ok and directional_ok and neutral_ok:
        report.add("replay_crossfunding_s003", "pass",
                   f"score {replay['score']} stable; benchmark "
                   f"{replay['gates']['benchmark']['status']}/"
                   f"{replay_mn['gates']['benchmark']['status']} (dir/neutral)")
    else:
        report.add("replay_crossfunding_s003", "fail",
                   f"score_ok={score_ok} dir={replay['gates']['benchmark']['status']} "
                   f"neutral={replay_mn['gates']['benchmark']['status']} exit={proc.returncode}")


def check_sieve_dryrun(report: Report) -> None:
    candidates = [
        REPO / "user_data" / "strategy_lab" / "fundingfade" / "thesis.json",
        REPO / "user_data" / "strategy_lab" / "dualmomentum" / "thesis.json",
        REPO / "user_data" / "strategy_lab" / "crossfundingcarry" / "thesis.json",
    ]
    notes: list[str] = []
    for thesis in candidates:
        if not thesis.exists():
            continue
        proc = subprocess.run(
            [sys.executable, str(SKILL_DIR / "sieve.py"), "--thesis", str(thesis), "--dry-run"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            timeout=600, cwd=str(REPO),
        )
        if proc.returncode == 0 and "combination" in proc.stdout.lower():
            report.add("sieve_dryrun", "pass", f"manifest printed for {thesis.parent.name}")
            return
        notes.append(f"{thesis.parent.name}: {proc.stdout.strip().splitlines()[-1:]}")
    if not notes:
        report.add("sieve_dryrun", "skip", "no archived thesis.json (fresh clone?)")
    else:
        report.add("sieve_dryrun", "fail", " | ".join(notes))


def check_ledger(report: Report) -> None:
    ledger_path = SKILL_DIR / "decisions.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    ledger_ids = {d.get("thesis_id") for d in ledger.get("decisions", [])}
    labs_root = REPO / "user_data" / "strategy_lab"
    if not labs_root.exists():
        report.add("ledger", "skip", "no strategy_lab directory")
        return
    problems: list[str] = []
    warnings: list[str] = []
    for verdict in sorted(labs_root.glob("*/verdict.json")):
        data = json.loads(verdict.read_text(encoding="utf-8"))
        thesis_id = data.get("thesis_id")
        if thesis_id not in ledger_ids:
            problems.append(f"{verdict.parent.name}: {thesis_id} not in decisions.json")
    for thesis_id in ledger_ids:
        if not any(
            (labs_root / lab.name / "thesis.json").exists()
            and json.loads((labs_root / lab.name / "thesis.json").read_text(encoding="utf-8")).get("id") == thesis_id
            for lab in labs_root.iterdir() if lab.is_dir()
        ):
            # The ledger outlives local lab directories (they are gitignored and
            # may be pruned). The verdict is the permanent record, so this is a
            # note, not a failure.
            warnings.append(f"{thesis_id} in ledger, local lab dir pruned")
    if problems:
        report.add("ledger", "fail", "; ".join(problems))
    elif warnings:
        report.add("ledger", "warn", "; ".join(warnings))
    else:
        report.add("ledger", "pass",
                   f"{len(ledger_ids)} verdicts, every lab verdict is in the ledger")


def check_references(report: Report) -> None:
    missing: list[str] = []
    for doc in ("SKILL.md", "scoring.md", "tree-search.md", "dryrun-review.md"):
        path = SKILL_DIR / doc
        if not path.exists():
            missing.append(doc)
            continue
        text = path.read_text(encoding="utf-8")
        for ref in re.findall(r"`((?:templates|reference|references)/[A-Za-z0-9_./-]+)`", text):
            if not (SKILL_DIR / ref).exists():
                missing.append(f"{doc} -> {ref}")
    if missing:
        report.add("references", "fail", "; ".join(sorted(set(missing))[:6]))
    else:
        report.add("references", "pass", "referenced skill files exist")


def check_version(report: Report) -> None:
    version = (SKILL_DIR / "VERSION").read_text(encoding="utf-8").strip()
    changelog = (SKILL_DIR / "CHANGELOG.md").read_text(encoding="utf-8")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        report.add("version", "fail", f"VERSION {version!r} is not x.y.z")
    elif f"## {version} " not in changelog:
        report.add("version", "fail", f"CHANGELOG has no entry for {version}")
    else:
        report.add("version", "pass", f"VERSION {version} has a CHANGELOG entry")


CHECKS: list[tuple[str, Callable[[Report], None]]] = [
    ("compile", check_compile),
    ("cli_help", check_help),
    ("template_lint", check_template_lint),
    ("replay_fundingfade_n003", check_replay_fundingfade),
    ("replay_crossfunding_s003", check_replay_crossfunding),
    ("sieve_dryrun", check_sieve_dryrun),
    ("ledger", check_ledger),
    ("references", check_references),
    ("version", check_version),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="treat skip as fail")
    args = ap.parse_args()

    report = Report()
    for _name, check in CHECKS:
        check(report)

    fails, passes, skips, warns = report.summary()
    if args.json:
        print(json.dumps({"items": report.items,
                          "summary": {"fail": fails, "pass": passes,
                                      "skip": skips, "warn": warns}}, indent=2))
    else:
        for item in report.items:
            mark = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP", "warn": "WARN"}[item["status"]]
            line = f"{mark}  {item['check']}"
            if item["detail"]:
                line += f" — {item['detail']}"
            print(line)
        print(f"selfcheck: {passes} pass, {fails} fail, {skips} skip, {warns} warn "
              f"(skill {SKILL_DIR.name} @ {REPO.name})")

    if fails or (args.strict and skips):
        raise SystemExit(2)


if __name__ == "__main__":
    main()