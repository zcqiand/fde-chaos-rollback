"""一键生成 ch22-ch26 读数报告与 reports/summary.json。"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from . import faults, postmortem, resilience, rollback, runbook
from .constants import SEED

REPO_ROOT = Path(__file__).resolve().parents[2]
REPORT_FILES = {
    "ch22": "ch22-fault-catalog.json",
    "ch23": "ch23-rollback.json",
    "ch24": "ch24-resilience.json",
    "ch25": "ch25-postmortem.json",
    "ch26": "ch26-runbook.json",
}


def _write(path: Path, data: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _group(data: dict[str, object], key: str) -> dict[str, object]:
    value = data.get(key)
    if not isinstance(value, dict):
        raise ValueError(f"报告字段缺失或不是对象: {key}")
    return cast(dict[str, object], value)


def build_all(out_dir: Path | None = None) -> dict[str, object]:
    out = out_dir or (REPO_ROOT / "reports")
    out.mkdir(parents=True, exist_ok=True)

    ch22 = faults.fault_report()
    ch23 = rollback.rollback_report()
    ch24 = resilience.resilience_report()
    ch25 = postmortem.postmortem_report()
    ch26 = runbook.runbook_report()
    reports: dict[str, dict[str, object]] = {
        "ch22": ch22,
        "ch23": ch23,
        "ch24": ch24,
        "ch25": ch25,
        "ch26": ch26,
    }

    t22 = _group(ch22, "totals")
    s23 = _group(ch23, "summary")
    wo24 = _group(ch24, "without_protection")
    wi24 = _group(ch24, "with_protection")
    ai25 = _group(ch25, "action_items")
    rc25 = _group(ch25, "regression_cases")
    s26 = _group(ch26, "summary")

    headlines: dict[str, dict[str, object]] = {
        "ch22": {
            "faults": t22["faults"],
            "detected": t22["detected"],
            "recovered": t22["recovered"],
            "mean_recovery_time_s": t22["mean_recovery_time_s"],
            "max_recovery_time_s": t22["max_recovery_time_s"],
        },
        "ch23": {
            "drills": s23["drills"],
            "succeeded": s23["succeeded"],
            "success_rate": s23["success_rate"],
            "mean_recovery_time_s": s23["mean_recovery_time_s"],
            "max_recovery_time_s": s23["max_recovery_time_s"],
        },
        "ch24": {
            "overload_error_rate_without": wo24["overload_error_rate"],
            "overload_error_rate_with": wi24["overload_error_rate"],
            "breaker_trips": wi24["breaker_trips"],
            "recovery_requests_to_baseline": wi24["recovery_requests_to_baseline"],
        },
        "ch25": {
            "action_items": ai25["total"],
            "converted_to_cases": ai25["converted_to_cases"],
            "conversion_rate": ai25["conversion_rate"],
            "regression_cases_passed": rc25["passed"],
            "regression_cases_total": rc25["total"],
        },
        "ch26": {
            "owners": s26["owners"],
            "independent_pass": s26["independent_pass"],
            "independent_pass_rate": s26["independent_pass_rate"],
            "exam_pass_rate": s26["exam_pass_rate"],
            "drill_pass_rate": s26["drill_pass_rate"],
        },
    }
    chapters: list[dict[str, object]] = []
    for chapter, filename in REPORT_FILES.items():
        _write(out / filename, reports[chapter])
        chapters.append(
            {
                "chapter": chapter,
                "title": reports[chapter]["title"],
                "report": f"reports/{filename}",
                "headline": headlines[chapter],
            }
        )
    summary: dict[str, object] = {
        "schema": 1,
        "repo": "fde-chaos-rollback",
        "title": "故障注入与回滚演练实验台",
        "chapters_served": ["第 22-26 章"],
        "synthetic_data": True,
        "seed": SEED,
        "generated_by": "python scripts/make_reports.py",
        "chapters": chapters,
    }
    _write(out / "summary.json", summary)
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成 fde-chaos-rollback 全部章节读数")
    parser.add_argument("--out", default=None, help="输出目录（默认 reports/）")
    args = parser.parse_args(list(argv) if argv is not None else None)
    out_dir = Path(args.out) if args.out else None
    summary = build_all(out_dir)
    chapters = cast(list[dict[str, object]], summary["chapters"])
    for item in chapters:
        print(f"{item['chapter']} {item['title']} -> {item['report']}")
    print("summary -> reports/summary.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
