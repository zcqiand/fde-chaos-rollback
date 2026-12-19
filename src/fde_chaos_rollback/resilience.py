"""ch24 降级与熔断：降级策略表、熔断阈值配置 + 过载注入后的错误率与恢复曲线。

# @impl M03.F01.I01
"""

from __future__ import annotations

import random
from typing import Final

from .constants import SEED

DEGRADE_STRATEGIES: Final[tuple[dict[str, str], ...]] = (
    {
        "id": "DG-01",
        "name": "正常直连",
        "trigger": "窗口失败率 < 0.20 且熔断器 closed",
        "behavior": "全部请求直连主模型 m-2.1.0",
        "served_by": "primary_model",
    },
    {
        "id": "DG-02",
        "name": "缓存优先 + 限流",
        "trigger": "窗口失败率 >= 0.20 或排队深度超限",
        "behavior": "命中缓存直接返回；未命中按 80% 采样放行到主模型",
        "served_by": "cache_or_primary",
    },
    {
        "id": "DG-03",
        "name": "备用轻模型兜底",
        "trigger": "窗口失败率 >= 0.35 或熔断器 open",
        "behavior": "切换合成轻模型 m-lite-1.0 生成答复（质量档 degraded）",
        "served_by": "fallback_model",
    },
    {
        "id": "DG-04",
        "name": "只读降级",
        "trigger": "主模型与备用均不可用 或 熔断器 open 且冷却未结束",
        "behavior": "写操作拒绝并返回降级错误码，读操作走最近快照",
        "served_by": "snapshot_readonly",
    },
    {
        "id": "DG-05",
        "name": "快速失败提示",
        "trigger": "只读降级持续超过冷却窗口",
        "behavior": "返回快速失败码 RETRY_LATER 与预计恢复提示",
        "served_by": "none",
    },
)

BREAKER_ID: Final[str] = "CB-01"
FAILURE_RATE_THRESHOLD: Final[float] = 0.5
MIN_REQUESTS: Final[int] = 20
WINDOW_REQUESTS: Final[int] = 20
COOLDOWN_REQUESTS: Final[int] = 40
HALF_OPEN_PROBES: Final[int] = 5
HALF_OPEN_FAILURE_THRESHOLD: Final[float] = 0.4
DEGRADE_FAILURE_THRESHOLD: Final[float] = 0.35

BREAKER_CONFIG: Final[dict[str, object]] = {
    "breaker_id": BREAKER_ID,
    "failure_rate_threshold": FAILURE_RATE_THRESHOLD,
    "min_requests": MIN_REQUESTS,
    "window_requests": WINDOW_REQUESTS,
    "cooldown_requests": COOLDOWN_REQUESTS,
    "half_open_probes": HALF_OPEN_PROBES,
    "half_open_failure_threshold": HALF_OPEN_FAILURE_THRESHOLD,
    "degrade_failure_threshold": DEGRADE_FAILURE_THRESHOLD,
}

REQUESTS_TOTAL: Final[int] = 300
WINDOW_SIZE: Final[int] = 20
BASELINE_REQUESTS: Final[int] = 60
OVERLOAD_REQUESTS: Final[int] = 120
RECOVERY_REQUESTS: Final[int] = 120

BASELINE_FAILURE_RATE: Final[float] = 0.04
OVERLOAD_FAILURE_RATE: Final[float] = 0.75
POST_RECOVERY_FAILURE_RATE: Final[float] = 0.05
FALLBACK_FAILURE_RATE: Final[float] = 0.03
RECOVERY_TOLERANCE: Final[float] = 0.02


def phase_of(index: int) -> str:
    if index < BASELINE_REQUESTS:
        return "baseline"
    if index < BASELINE_REQUESTS + OVERLOAD_REQUESTS:
        return "overload"
    return "recovery"


def failure_rate_for(index: int) -> float:
    phase = phase_of(index)
    if phase == "baseline":
        return BASELINE_FAILURE_RATE
    if phase == "overload":
        return OVERLOAD_FAILURE_RATE
    return POST_RECOVERY_FAILURE_RATE


def _primary_failures() -> list[bool]:
    rng = random.Random(SEED + 21)
    return [rng.random() < failure_rate_for(index) for index in range(REQUESTS_TOTAL)]


def _fallback_failures() -> list[bool]:
    rng = random.Random(SEED + 22)
    return [rng.random() < FALLBACK_FAILURE_RATE for _ in range(REQUESTS_TOTAL)]


def simulate_without_protection(primary_fail: list[bool]) -> list[dict[str, object]]:
    """无降级无熔断：全部请求直连主模型。"""
    outcomes: list[dict[str, object]] = []
    for index in range(REQUESTS_TOTAL):
        failed = primary_fail[index]
        outcomes.append(
            {
                "index": index,
                "phase": phase_of(index),
                "mode": "primary",
                "degrade_id": "DG-01",
                "breaker_state": "closed",
                "success": not failed,
            }
        )
    return outcomes


def simulate_with_protection(
    primary_fail: list[bool],
    fallback_fail: list[bool],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """降级 + 熔断器（CB-01）：closed 直连主模型；open 切备用轻模型；half-open 探测。"""
    threshold = FAILURE_RATE_THRESHOLD
    min_requests = MIN_REQUESTS
    window_size = WINDOW_REQUESTS
    cooldown_requests = COOLDOWN_REQUESTS
    probe_limit = HALF_OPEN_PROBES
    half_open_threshold = HALF_OPEN_FAILURE_THRESHOLD

    state = "closed"
    window: list[bool] = []
    cooldown_remaining = 0
    probes_remaining = 0
    probe_failures = 0
    probe_total = 0
    events: list[dict[str, object]] = []
    outcomes: list[dict[str, object]] = []

    for index in range(REQUESTS_TOTAL):
        degrade_id = "DG-01"
        mode = "primary"
        success = False

        if state == "open":
            degrade_id = "DG-03"
            mode = "fallback"
            success = not fallback_fail[index]
            cooldown_remaining -= 1
            if cooldown_remaining <= 0:
                state = "half_open"
                probes_remaining = probe_limit
                probe_failures = 0
                events.append({"request_index": index, "from": "open", "to": "half_open"})
        elif state == "half_open":
            success = not primary_fail[index]
            probes_remaining -= 1
            probe_total += 1
            if primary_fail[index]:
                probe_failures += 1
            if probes_remaining <= 0:
                failed_ratio = probe_failures / probe_limit
                if failed_ratio >= half_open_threshold:
                    state = "open"
                    cooldown_remaining = cooldown_requests
                    window.clear()
                    events.append(
                        {
                            "request_index": index,
                            "from": "half_open",
                            "to": "open",
                            "probe_failed_ratio": round(failed_ratio, 6),
                        }
                    )
                else:
                    state = "closed"
                    window.clear()
                    events.append(
                        {
                            "request_index": index,
                            "from": "half_open",
                            "to": "closed",
                            "probe_failed_ratio": round(failed_ratio, 6),
                        }
                    )
        else:
            window.append(primary_fail[index])
            if len(window) > window_size:
                window = window[-window_size:]
            success = not primary_fail[index]
            if len(window) >= min_requests:
                failure_rate = sum(1 for flag in window if flag) / len(window)
                if failure_rate >= threshold:
                    state = "open"
                    cooldown_remaining = cooldown_requests
                    events.append(
                        {
                            "request_index": index,
                            "from": "closed",
                            "to": "open",
                            "failure_rate": round(failure_rate, 6),
                        }
                    )
                    window.clear()

        outcomes.append(
            {
                "index": index,
                "phase": phase_of(index),
                "mode": mode,
                "degrade_id": degrade_id,
                "breaker_state": state,
                "success": success,
            }
        )

    summary: dict[str, object] = {"half_open_probe_total": probe_total}
    return outcomes, events + [summary]


def _window_rate(outcomes: list[dict[str, object]], start: int, end: int) -> float:
    errors = sum(1 for row in outcomes[start:end] if row["success"] is not True)
    return round(errors / (end - start), 6)


def _phase_rate(outcomes: list[dict[str, object]], phase: str) -> float:
    rows = [row for row in outcomes if row["phase"] == phase]
    errors = sum(1 for row in rows if row["success"] is not True)
    return round(errors / len(rows), 6)


def _recovery_requests(
    outcomes: list[dict[str, object]],
    baseline_rate: float,
) -> int | None:
    """过载结束后，滚动 20 请求错误率首次回到 基线+容差 以内的请求数。"""
    start = BASELINE_REQUESTS + OVERLOAD_REQUESTS
    for index in range(start, REQUESTS_TOTAL):
        window_start = max(start, index - WINDOW_SIZE + 1)
        rate = _window_rate(outcomes, window_start, index + 1)
        if (index - start + 1) >= WINDOW_SIZE and rate <= baseline_rate + RECOVERY_TOLERANCE:
            return index - start + 1
    return None


# @impl M03.F01.I02
def resilience_report() -> dict[str, object]:
    """生成 ch24 读数：过载注入前后错误率、熔断跳闸与恢复曲线。"""
    primary_fail = _primary_failures()
    fallback_fail = _fallback_failures()
    without = simulate_without_protection(primary_fail)
    with_prot, raw_events = simulate_with_protection(primary_fail, fallback_fail)
    probe_total = 0
    events: list[dict[str, object]] = []
    for event in raw_events:
        value = event.get("half_open_probe_total")
        if isinstance(value, int):
            probe_total = value
        else:
            events.append(event)

    curve: list[dict[str, object]] = []
    peak_without = 0.0
    peak_with = 0.0
    for window_index in range(REQUESTS_TOTAL // WINDOW_SIZE):
        start = window_index * WINDOW_SIZE
        end = start + WINDOW_SIZE
        wo_rate = _window_rate(without, start, end)
        wp_rate = _window_rate(with_prot, start, end)
        peak_without = max(peak_without, wo_rate)
        peak_with = max(peak_with, wp_rate)
        curve.append(
            {
                "window_index": window_index,
                "window_start": start,
                "window_end": end - 1,
                "window_size": WINDOW_SIZE,
                "phase": phase_of(start),
                "without_protection_error_rate": wo_rate,
                "with_protection_error_rate": wp_rate,
            }
        )

    without_baseline = _phase_rate(without, "baseline")
    with_baseline = _phase_rate(with_prot, "baseline")
    without_overload = _phase_rate(without, "overload")
    with_overload = _phase_rate(with_prot, "overload")
    without_recovery = _phase_rate(without, "recovery")
    with_recovery = _phase_rate(with_prot, "recovery")

    degraded_requests = sum(1 for row in with_prot if row["mode"] == "fallback")
    overload_degraded = sum(
        1 for row in with_prot if row["phase"] == "overload" and row["mode"] == "fallback"
    )
    trips = sum(1 for event in events if event.get("to") == "open")
    recovery_requests = _recovery_requests(with_prot, with_baseline)

    return {
        "chapter": "ch24",
        "title": "降级与熔断",
        "synthetic_data": True,
        "seed": SEED,
        "strategy_table": [dict(strategy) for strategy in DEGRADE_STRATEGIES],
        "breaker_config": dict(BREAKER_CONFIG),
        "requests_total": REQUESTS_TOTAL,
        "window_size": WINDOW_SIZE,
        "load_plan": {
            "baseline_requests": BASELINE_REQUESTS,
            "overload_requests": OVERLOAD_REQUESTS,
            "recovery_requests": RECOVERY_REQUESTS,
            "baseline_failure_rate": BASELINE_FAILURE_RATE,
            "overload_failure_rate": OVERLOAD_FAILURE_RATE,
            "post_recovery_failure_rate": POST_RECOVERY_FAILURE_RATE,
            "fallback_failure_rate": FALLBACK_FAILURE_RATE,
        },
        "without_protection": {
            "baseline_error_rate": without_baseline,
            "overload_error_rate": without_overload,
            "recovery_error_rate": without_recovery,
            "peak_window_error_rate": peak_without,
        },
        "with_protection": {
            "baseline_error_rate": with_baseline,
            "overload_error_rate": with_overload,
            "recovery_error_rate": with_recovery,
            "peak_window_error_rate": peak_with,
            "error_rate_reduction": round((without_overload - with_overload) / without_overload, 6)
            if without_overload > 0
            else 0.0,
            "breaker_trips": trips,
            "half_open_probes": probe_total,
            "degraded_requests": degraded_requests,
            "degraded_share_during_overload": round(overload_degraded / OVERLOAD_REQUESTS, 6),
            "strategies_used": sorted({str(row["degrade_id"]) for row in with_prot}),
            "breaker_events": events,
            "recovery_requests_to_baseline": recovery_requests,
            "recovery_tolerance": RECOVERY_TOLERANCE,
        },
        "error_rate_curve": curve,
    }
