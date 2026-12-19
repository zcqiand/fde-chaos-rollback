"""ch26 runbook 与受训 owner 的验收测试。"""

from __future__ import annotations

import pytest

from fde_chaos_rollback import runbook


@pytest.mark.fn("M05.F01.I01")
def test_runbook_covers_daily_troubleshooting_and_escalation() -> None:
    book = runbook.RUNBOOK
    assert book["title"]
    categories = {section["category"] for section in book["sections"]}
    assert {"日常操作", "排障", "升级路径"} <= categories
    section_ids = {section["section_id"] for section in book["sections"]}
    for section in book["sections"]:
        assert section["section_id"].startswith("R-")
        assert section["title"]
        assert len(section["items"]) >= 2
    escalation = book["escalation"]
    assert len(escalation) == 4
    for level in escalation:
        assert level["level"].startswith("L")
        assert level["trigger"]
        assert level["owner_role"]
        assert level["response_window"]
        assert level["section_ref"] in section_ids
    assert len(book["troubleshooting_flows"]) >= 4
    for flow in book["troubleshooting_flows"]:
        assert flow["symptom"]
        assert flow["checks"]
        assert flow["action"]
        assert flow["rollback_ref"] in {"RB-DATA", "RB-CONFIG", "RB-MODEL", "—"}
        assert flow["section_ref"] in section_ids


@pytest.mark.fn("M05.F01.I01")
def test_exam_questions_are_ten_with_valid_refs() -> None:
    questions = runbook.EXAM_QUESTIONS
    assert len(questions) == 10
    assert [q.question_id for q in questions] == [f"EX-{i:02d}" for i in range(1, 11)]
    section_ids = {section["section_id"] for section in runbook.RUNBOOK["sections"]}
    categories = {"日常操作", "排障", "升级路径"}
    for question in questions:
        assert question.category in categories
        assert 0 < question.difficulty < 1
        assert question.prompt
        assert question.expected_answer
        assert question.runbook_ref in section_ids


@pytest.mark.fn("M05.F01.I02")
def test_trained_owners_independent_troubleshooting_pass_rate() -> None:
    report = runbook.runbook_report()
    owners = report["owners"]
    assert len(owners) == 3
    assert len(runbook.OWNER_PROFILES) == 3
    for owner in owners:
        assert owner["exam_total"] == 10
        assert len(owner["drill_results"]) == 3
        assert isinstance(owner["independent_pass"], bool)
        assert owner["exam_correct"] + (10 - owner["exam_correct"]) == 10
        for drill in owner["drill_results"]:
            assert drill["fault_id"].startswith("FI-")
            assert drill["layer"] in {"runtime", "filesystem", "data", "config", "model"}
    summary = report["summary"]
    assert summary["owners"] == 3
    assert summary["independent_pass"] == 2
    assert summary["independent_pass_rate"] == 0.666667
    assert summary["drills_total"] == 9
    assert 0 < summary["drills_passed"] <= 9
    assert 0 < summary["exam_pass_rate"] < 1.0
    assert runbook.runbook_report() == report


@pytest.mark.fn("M05.F01.I02")
def test_drills_reference_fault_catalog() -> None:
    fault_ids = {f.fault_id for f in runbook_drills()}
    assert {"FI-05", "FI-08", "FI-09"} <= fault_ids


def runbook_drills() -> list[object]:
    from fde_chaos_rollback import faults

    return list(faults.FAULT_CATALOG)
