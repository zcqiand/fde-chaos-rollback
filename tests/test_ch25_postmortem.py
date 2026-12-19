"""ch25 事故复盘的验收测试。"""

from __future__ import annotations

import pytest

from fde_chaos_rollback import postmortem


@pytest.mark.fn("M04.F01.I01")
def test_review_template_sections() -> None:
    template = postmortem.REVIEW_TEMPLATE
    sections = template["sections"]
    assert len(sections) >= 6
    keys = {section["key"] for section in sections}
    assert {"summary", "impact", "timeline", "root_cause", "actions"} <= keys
    for section in sections:
        assert section["title"]
        assert section["required_fields"]


@pytest.mark.fn("M04.F01.I01")
def test_sample_postmortem_is_complete() -> None:
    sample = postmortem.SAMPLE_POSTMORTEM
    assert sample["incident_id"] == "PM-001"
    assert sample["title"]
    assert sample["severity"] in ("S1", "S2", "S3")
    assert sample["summary"]
    assert sample["impact"]["affected_requests"] > 0
    assert sample["impact"]["peak_error_rate"] > 0
    timeline = sample["timeline"]
    assert len(timeline) >= 5
    for event in timeline:
        assert event["step"]
        assert event["event"]
    chain = sample["root_cause_chain"]
    assert len(chain) == 5
    assert all(isinstance(why, str) and why for why in chain)
    assert sample["what_went_well"]
    assert sample["what_went_wrong"]
    assert len(sample["action_items"]) == 8
    fault_ids = {f.fault_id for f in postmortem_linked_faults()}
    assert "FI-09" in fault_ids or "FI-07" in fault_ids


def postmortem_linked_faults() -> list[object]:
    from fde_chaos_rollback import faults

    return list(faults.FAULT_CATALOG)


@pytest.mark.fn("M04.F01.I02")
def test_action_item_to_test_conversion_rate() -> None:
    report = postmortem.postmortem_report()
    items = report["action_items"]
    assert items["total"] == 8
    assert items["converted_to_cases"] == 6
    assert items["process_items"] == 2
    assert items["conversion_rate"] == 0.75
    assert items["testable_items"] == 6
    assert items["testable_conversion_rate"] == 1.0
    for row in items["items"]:
        assert row["action_id"].startswith("AI-")
        assert row["description"]
        assert row["owner_role"]
        assert row["due_days"] > 0
        if row["type"] == "test":
            assert row["linked_case_id"].startswith("RT-")
        else:
            assert row["linked_case_id"] is None


@pytest.mark.fn("M04.F01.I02")
def test_regression_cases_execute_and_pass() -> None:
    report = postmortem.postmortem_report()
    cases = report["regression_cases"]
    assert cases["total"] == 6
    assert cases["passed"] == 6
    assert cases["pass_rate"] == 1.0
    assert [c["case_id"] for c in cases["cases"]] == [f"RT-{i:02d}" for i in range(1, 7)]
    for case in cases["cases"]:
        assert case["passed"] is True
        assert case["action_item_id"].startswith("AI-")
        assert case["title"]
    assert postmortem.postmortem_report() == report
