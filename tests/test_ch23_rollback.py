"""ch23 数据/配置/模型三层回滚演练的验收测试。"""

from __future__ import annotations

import pytest

from fde_chaos_rollback import rollback


@pytest.mark.fn("M02.F01.I01")
def test_three_layer_rollback_playbooks() -> None:
    playbooks = rollback.ROLLBACK_PLAYBOOKS
    assert len(playbooks) == 3
    assert [p.script_id for p in playbooks] == ["RB-DATA", "RB-CONFIG", "RB-MODEL"]
    assert [p.layer for p in playbooks] == ["data", "config", "model"]
    for playbook in playbooks:
        assert playbook.title
        assert len(playbook.steps) >= 3
        assert playbook.time_model["total_s"] == (
            playbook.time_model["detect_s"]
            + playbook.time_model["apply_s"]
            + playbook.time_model["verify_s"]
        )
        assert callable(playbook.restore)


@pytest.mark.fn("M02.F01.I02")
def test_rollback_drills_all_succeed_without_data_loss() -> None:
    report = rollback.rollback_report()
    summary = report["summary"]
    assert summary["drills"] == 9
    assert summary["succeeded"] == 9
    assert summary["success_rate"] == 1.0
    assert summary["rpo_rows"] == 0
    drills = report["drills"]
    assert len(drills) == 9
    assert [d["drill_id"] for d in drills] == [f"RBK-{i:02d}" for i in range(1, 10)]
    for drill in drills:
        assert drill["detected_broken"] is True
        assert drill["rollback_applied"] is True
        assert drill["verified_healthy"] is True
        assert drill["success"] is True
        assert drill["data_loss_rows"] == 0
        assert drill["rows_after"] == 240
        assert drill["recovery_time_s"] > 0


@pytest.mark.fn("M02.F01.I02")
def test_layer_recovery_times() -> None:
    report = rollback.rollback_report()
    summary = report["summary"]
    assert summary["mean_recovery_time_s"] > 0
    assert summary["max_recovery_time_s"] >= summary["mean_recovery_time_s"]
    layer_rows = {row["layer"]: row for row in summary["layer_summary"]}
    assert set(layer_rows) == {"data", "config", "model"}
    for row in layer_rows.values():
        assert row["drills"] == 3
        assert row["succeeded"] == 3
        assert row["success_rate"] == 1.0
        assert row["mean_recovery_time_s"] > 0
    assert layer_rows["data"]["mean_recovery_time_s"] > layer_rows["config"]["mean_recovery_time_s"]


@pytest.mark.fn("M02.F01.I01")
def test_rollback_drills_list_matches_playbooks() -> None:
    script_ids = {p.script_id for p in rollback.ROLLBACK_PLAYBOOKS}
    assert len(rollback.ROLLBACK_DRILLS) == 9
    for drill in rollback.ROLLBACK_DRILLS:
        assert drill.script_id in script_ids
        assert drill.fault_title
        assert drill.inject is not None


@pytest.mark.fn("M02.F01.I02")
def test_rollback_report_is_deterministic() -> None:
    assert rollback.rollback_report() == rollback.rollback_report()
