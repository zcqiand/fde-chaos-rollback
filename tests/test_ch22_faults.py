"""ch22 故障注入清单的验收测试。"""

from __future__ import annotations

import sys
from collections import Counter

import pytest

from fde_chaos_rollback import faults


@pytest.mark.fn("M01.F01.I01")
def test_fault_catalog_is_layered_and_complete() -> None:
    assert sys.version_info >= (3, 11)
    catalog = faults.FAULT_CATALOG
    assert len(catalog) == 10
    assert [f.fault_id for f in catalog] == [f"FI-{i:02d}" for i in range(1, 11)]
    layers = Counter(f.layer for f in catalog)
    assert layers == {
        "runtime": 2,
        "filesystem": 2,
        "data": 2,
        "config": 2,
        "model": 2,
    }
    assert set(faults.FAULT_LAYERS) == set(layers)
    for spec in catalog:
        assert spec.title
        assert spec.description
        assert spec.target
        assert spec.expected_signal
        assert spec.recovery_procedure
        assert not hasattr(spec, "detect_s")
        assert not hasattr(spec, "recovery_time_s")
        assert callable(spec.inject)
        assert callable(spec.recover)


@pytest.mark.fn("M01.F01.I02")
def test_every_fault_detected_and_recovered() -> None:
    report = faults.fault_report()
    totals = report["totals"]
    assert totals["faults"] == 10
    assert totals["detected"] == 10
    assert totals["recovered"] == 10
    assert totals["detection_rate"] == 1.0
    assert totals["recovery_rate"] == 1.0
    assert totals["mean_recovery_time_s"] > 0
    assert "perf_counter" in str(totals["time_model"])
    assert totals["timing"]["clock"] == "time.perf_counter"
    assert totals["timing"]["deterministic"] is False
    rows = report["faults"]
    assert len(rows) == 10
    for row in rows:
        assert row["detected"] is True
        assert row["recovered"] is True
        assert row["recovery_time_s"] > 0
        assert row["timing"]["clock"] == "time.perf_counter"
        steps = row["recovery_steps"]
        assert set(steps) == {"detect_s", "restore_s", "verify_s"}
        assert all(float(value) >= 0 for value in steps.values())
        assert float(row["recovery_time_s"]) >= float(steps["detect_s"])
        assert row["baseline_healthy"] is True


@pytest.mark.fn("M01.F01.I02")
def test_layer_summary_and_execution_script_metadata() -> None:
    report = faults.fault_report()
    layers = report["layers"]
    assert len(layers) == 5
    assert sum(layer["faults"] for layer in layers) == 10
    for layer in layers:
        assert layer["detected"] == layer["faults"]
        assert layer["recovered"] == layer["faults"]
        assert layer["mean_recovery_time_s"] > 0
    assert "scripts/run_fault_drill.py" in report["execution_script"]
    assert report["drill_workspace"].startswith("临时工作区")


@pytest.mark.fn("M01.F01.I02")
def test_fault_report_includes_parquet_roundtrip() -> None:
    report = faults.fault_report()
    rt = report["parquet_roundtrip"]
    assert rt["engine"] == "pyarrow"
    assert rt["format"] == "parquet"
    assert rt["rows"] == 10
    assert rt["columns"] == [
        "fault_id",
        "layer",
        "detected",
        "recovered",
        "recovery_time_s",
    ]
    assert rt["roundtrip_equal"] is True
    assert isinstance(rt["sha256"], str) and len(rt["sha256"]) == 64


@pytest.mark.fn("M01.F01.I02")
def test_fault_report_structure_stable_and_timing_measured() -> None:
    first = faults.fault_report()
    second = faults.fault_report()
    assert [row["fault_id"] for row in first["faults"]] == [
        row["fault_id"] for row in second["faults"]
    ]
    assert [row["layer"] for row in first["faults"]] == [row["layer"] for row in second["faults"]]
    assert all(row["detected"] and row["recovered"] for row in second["faults"])
    assert second["totals"]["timing"]["measured"] is True
    assert second["totals"]["time_model"] == first["totals"]["time_model"]
    assert second["totals"]["mean_recovery_time_s"] > 0
