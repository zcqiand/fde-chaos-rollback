"""ch24 降级与熔断的验收测试。"""

from __future__ import annotations

import pytest

from fde_chaos_rollback import resilience


@pytest.mark.fn("M03.F01.I01")
def test_degrade_strategy_table_and_breaker_config() -> None:
    strategies = resilience.DEGRADE_STRATEGIES
    assert len(strategies) == 5
    assert [s["id"] for s in strategies] == [f"DG-0{i}" for i in range(1, 6)]
    for strategy in strategies:
        assert strategy["name"]
        assert strategy["trigger"]
        assert strategy["behavior"]
        assert strategy["served_by"]
    breaker = resilience.BREAKER_CONFIG
    assert breaker["breaker_id"] == "CB-01"
    assert breaker["failure_rate_threshold"] == 0.5
    assert breaker["min_requests"] == 20
    assert breaker["cooldown_requests"] == 40
    assert breaker["half_open_probes"] == 5
    assert 0 < breaker["degrade_failure_threshold"] < breaker["failure_rate_threshold"]


@pytest.mark.fn("M03.F01.I02")
def test_overload_error_rates_with_and_without_protection() -> None:
    report = resilience.resilience_report()
    without = report["without_protection"]
    with_prot = report["with_protection"]
    assert 0.0 <= without["baseline_error_rate"] <= 0.1
    assert without["overload_error_rate"] >= 0.6
    assert with_prot["overload_error_rate"] <= 0.25
    assert with_prot["overload_error_rate"] < without["overload_error_rate"]
    assert with_prot["breaker_trips"] >= 1
    assert with_prot["degraded_requests"] > 0
    assert report["requests_total"] == 300
    assert report["load_plan"]["baseline_requests"] == 60
    assert report["load_plan"]["overload_requests"] == 120
    assert report["load_plan"]["recovery_requests"] == 120


@pytest.mark.fn("M03.F01.I02")
def test_recovery_curve_and_recovery_time() -> None:
    report = resilience.resilience_report()
    with_prot = report["with_protection"]
    curve = report["error_rate_curve"]
    assert len(curve) == 15
    for point in curve:
        assert point["window_size"] == 20
        assert 0.0 <= point["without_protection_error_rate"] <= 1.0
        assert 0.0 <= point["with_protection_error_rate"] <= 1.0
        assert point["phase"] in ("baseline", "overload", "recovery")
    assert with_prot["recovery_requests_to_baseline"] is not None
    assert with_prot["recovery_requests_to_baseline"] <= 80
    overload_windows = [p for p in curve if p["phase"] == "overload"]
    assert max(p["with_protection_error_rate"] for p in overload_windows) <= 0.8
    assert sum(p["with_protection_error_rate"] for p in overload_windows) < sum(
        p["without_protection_error_rate"] for p in overload_windows
    )


@pytest.mark.fn("M03.F01.I02")
def test_breaker_state_transitions_are_deterministic() -> None:
    report = resilience.resilience_report()
    with_prot = report["with_protection"]
    assert with_prot["breaker_trips"] >= 1
    assert with_prot["half_open_probes"] >= 0
    events = with_prot["breaker_events"]
    assert len(events) >= 1
    assert events[0]["to"] == "open"
    assert events[0]["request_index"] >= 60
    assert resilience.resilience_report() == report
