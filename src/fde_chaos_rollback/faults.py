"""ch22 故障注入清单：按依赖分层注入 -> 健康检查检测 -> 恢复 -> 校验。

# @impl M01.F01.I01
"""

from __future__ import annotations

import json
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pandas as pd

from . import tabular, workspace
from .constants import SEED

FAULT_LAYERS: Final[tuple[str, ...]] = ("runtime", "filesystem", "data", "config", "model")


@dataclass(frozen=True)
class FaultSpec:
    fault_id: str
    layer: str
    title: str
    description: str
    target: str
    expected_signal: str
    recovery_procedure: str
    inject: Callable[[Path], None]
    recover: Callable[[Path], None]


def inject_crash(ws: Path) -> None:
    crash = ws / workspace.CRASH_REL
    crash.parent.mkdir(parents=True, exist_ok=True)
    crash.write_text("crash\n", encoding="utf-8")
    inflight = ws / workspace.INFLIGHT_REL
    inflight.write_text(
        json.dumps({"pending": ["JOB-001", "JOB-002"]}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def recover_crash(ws: Path) -> None:
    inflight = ws / workspace.INFLIGHT_REL
    replayed = ws / workspace.REPLAYED_REL
    replayed.parent.mkdir(parents=True, exist_ok=True)
    jobs: list[str] = []
    if inflight.exists():
        raw: object = json.loads(inflight.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            pending = raw.get("pending")
            if isinstance(pending, list):
                jobs = [str(job) for job in pending]
    with replayed.open("a", encoding="utf-8") as handle:
        for job in jobs:
            handle.write(f"replayed {job}\n")
    inflight.write_text("", encoding="utf-8")
    crash = ws / workspace.CRASH_REL
    if crash.exists():
        crash.unlink()


def inject_lock(ws: Path) -> None:
    lock = ws / workspace.LOCK_REL
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("pid=99999 stale\n", encoding="utf-8")


def recover_lock(ws: Path) -> None:
    lock = ws / workspace.LOCK_REL
    if lock.exists():
        lock.unlink()


def inject_quota(ws: Path) -> None:
    quota = ws / workspace.QUOTA_REL
    quota.parent.mkdir(parents=True, exist_ok=True)
    quota.write_text("free_bytes=0\n", encoding="utf-8")


def recover_quota(ws: Path) -> None:
    quota = ws / workspace.QUOTA_REL
    if quota.exists():
        quota.unlink()


def inject_config_truncate(ws: Path) -> None:
    (ws / workspace.CONFIG_REL).write_text(
        '{"service": "synthetic-gateway", "timeout_ms": ', encoding="utf-8"
    )


def recover_config(ws: Path) -> None:
    workspace.restore_config(ws)


def inject_snapshot_corrupt(ws: Path) -> None:
    (ws / workspace.SNAPSHOT_REL).write_text(
        json.dumps({"rows": 239, "sha256": "0" * 64}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def recover_data(ws: Path) -> None:
    workspace.restore_data(ws)


def inject_partial_write(ws: Path) -> None:
    path = ws / workspace.DATA_REL
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")


def inject_flag_misconfig(ws: Path) -> None:
    path = ws / workspace.CONFIG_REL
    cfg: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cfg, dict):
        raise workspace.StateError("配置顶层必须是对象")
    cfg["degrade_mode"] = "broken"
    breaker = cfg.get("breaker")
    if isinstance(breaker, dict):
        breaker["failure_rate_threshold"] = 1.8
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def inject_key_missing(ws: Path) -> None:
    path = ws / workspace.CONFIG_REL
    cfg: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cfg, dict):
        raise workspace.StateError("配置顶层必须是对象")
    cfg["api_key_ref"] = ""
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def inject_model_version_mismatch(ws: Path) -> None:
    path = ws / workspace.MODEL_REL
    registry: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(registry, dict):
        raise workspace.StateError("模型注册表顶层必须是对象")
    registry["active"] = "m-9.9.9"
    path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def inject_artifact_missing(ws: Path) -> None:
    artifact = ws / workspace.MODEL_ARTIFACT_REL
    if artifact.exists():
        artifact.unlink()


def recover_model(ws: Path) -> None:
    workspace.restore_model(ws)


FAULT_CATALOG: Final[tuple[FaultSpec, ...]] = (
    FaultSpec(
        "FI-01",
        "runtime",
        "worker 进程异常退出",
        "模拟 worker 进程崩溃退出并遗留 2 条待重放 inflight 任务",
        "run/crash.flag + run/inflight.json",
        "no_crash_marker",
        "重启 worker：清理 crash 标记，把 inflight 任务重放到 replayed.log",
        inject_crash,
        recover_crash,
    ),
    FaultSpec(
        "FI-02",
        "runtime",
        "残余锁文件阻塞重启",
        "上一实例异常退出遗留 run/worker.lock，新实例启动被拒",
        "run/worker.lock",
        "no_stale_lock",
        "确认无存活进程后删除残余锁文件并重启",
        inject_lock,
        recover_lock,
    ),
    FaultSpec(
        "FI-03",
        "filesystem",
        "磁盘配额写满",
        "工作区剩余配额为 0，写入请求全部失败",
        "run/quota.flag",
        "quota_available",
        "清理配额阈值标记并扩容释放空间",
        inject_quota,
        recover_quota,
    ),
    FaultSpec(
        "FI-04",
        "filesystem",
        "配置文件被截断",
        "config/service.json 写到一半被截断为非法 JSON",
        "config/service.json",
        "config_readable",
        "从备份恢复上一版配置文件（RB-CONFIG）",
        inject_config_truncate,
        recover_config,
    ),
    FaultSpec(
        "FI-05",
        "data",
        "数据快照校验不一致",
        "snapshot.json 行数与哈希被篡改为与 orders.jsonl 不符",
        "data/snapshot.json",
        "data_integrity",
        "执行数据层回滚（RB-DATA）：从备份恢复数据与快照",
        inject_snapshot_corrupt,
        recover_data,
    ),
    FaultSpec(
        "FI-06",
        "data",
        "数据半写丢行",
        "orders.jsonl 末行被截断，行数 240 -> 239 且哈希不符",
        "data/orders.jsonl",
        "data_integrity",
        "执行数据层回滚（RB-DATA）：从备份恢复并核对 240 行",
        inject_partial_write,
        recover_data,
    ),
    FaultSpec(
        "FI-07",
        "config",
        "开关与熔断阈值误配",
        "degrade_mode 被改为 broken，熔断阈值被改为 1.8",
        "config/service.json#degrade_mode + breaker.failure_rate_threshold",
        "config_valid",
        "执行配置层回滚（RB-CONFIG）：恢复上一版合法配置",
        inject_flag_misconfig,
        recover_config,
    ),
    FaultSpec(
        "FI-08",
        "config",
        "密钥引用缺失",
        "api_key_ref 被清空，鉴权失败（合成占位符）",
        "config/service.json#api_key_ref",
        "key_present",
        "执行配置层回滚（RB-CONFIG）：恢复 api_key_ref 占位引用",
        inject_key_missing,
        recover_config,
    ),
    FaultSpec(
        "FI-09",
        "model",
        "模型版本与配置不一致",
        "模型注册表 active 被切到 m-9.9.9，与配置 model_version 不符",
        "models/registry.json#active",
        "model_registry_ok",
        "执行模型层回滚（RB-MODEL）：注册表与产物回到备份版本",
        inject_model_version_mismatch,
        recover_model,
    ),
    FaultSpec(
        "FI-10",
        "model",
        "模型产物缺失",
        "模型产物文件 m-2.1.0.bin 被删除，加载失败",
        "models/artifacts/m-2.1.0.bin",
        "model_registry_ok",
        "执行模型层回滚（RB-MODEL）：从备份恢复产物并校验 sha256",
        inject_artifact_missing,
        recover_model,
    ),
)


# @impl M01.F01.I02
def run_drill(spec: FaultSpec) -> dict[str, object]:
    """在独立临时工作区真实执行：初始化 -> 注入 -> 检测 -> 恢复 -> 校验，并墙钟计时。"""
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "ws"
        t0 = time.perf_counter()
        workspace.init_workspace(ws)
        workspace.create_backup(ws)
        baseline = workspace.GatewayService(ws).health()
        spec.inject(ws)
        broken = workspace.GatewayService(ws).health()
        detect_s = time.perf_counter() - t0
        detected = (not broken.healthy) and spec.expected_signal in broken.failed_checks
        t_restore = time.perf_counter()
        spec.recover(ws)
        restore_s = time.perf_counter() - t_restore
        t_verify = time.perf_counter()
        recovered = workspace.GatewayService(ws).health()
        rows_after = workspace.count_rows(ws)
        verify_s = time.perf_counter() - t_verify
        total_s = time.perf_counter() - t0
        return {
            "fault_id": spec.fault_id,
            "layer": spec.layer,
            "title": spec.title,
            "description": spec.description,
            "target": spec.target,
            "expected_signal": spec.expected_signal,
            "recovery_procedure": spec.recovery_procedure,
            "baseline_healthy": baseline.healthy,
            "broken_signals": list(broken.failed_checks),
            "detected": detected,
            "recovered": recovered.healthy and rows_after == workspace.ORDER_ROWS,
            "rows_after": rows_after,
            "recovery_time_s": round(total_s, 6),
            "recovery_steps": {
                "detect_s": round(detect_s, 6),
                "restore_s": round(restore_s, 6),
                "verify_s": round(verify_s, 6),
            },
            "timing": {"clock": "time.perf_counter", "unit": "s", "measured": True},
        }


def _measured_seconds(row: dict[str, object]) -> float:
    value = row.get("recovery_time_s")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise TypeError("recovery_time_s 必须是数值")
    return float(value)


def fault_report() -> dict[str, object]:
    """生成 ch22 读数：10 类故障清单、逐类墙钟恢复时间与分层汇总。"""
    rows = [run_drill(spec) for spec in FAULT_CATALOG]
    total = len(FAULT_CATALOG)
    detected = sum(1 for row in rows if row["detected"] is True)
    recovered = sum(1 for row in rows if row["recovered"] is True)
    flat_columns = ["fault_id", "layer", "detected", "recovered", "recovery_time_s"]
    flat_rows: list[dict[str, object]] = [
        {
            "fault_id": row["fault_id"],
            "layer": row["layer"],
            "detected": row["detected"],
            "recovered": row["recovered"],
            "recovery_time_s": row["recovery_time_s"],
        }
        for row in rows
    ]
    times = [_measured_seconds(row) for row in rows]
    frame = pd.DataFrame(flat_rows, columns=flat_columns)
    time_by_layer = frame.groupby("layer")["recovery_time_s"].mean()
    layer_rows: list[dict[str, object]] = []
    for layer in FAULT_LAYERS:
        specs = [spec for spec in FAULT_CATALOG if spec.layer == layer]
        layer_detected = sum(1 for row in rows if row["layer"] == layer and row["detected"] is True)
        layer_recovered = sum(
            1 for row in rows if row["layer"] == layer and row["recovered"] is True
        )
        layer_rows.append(
            {
                "layer": layer,
                "faults": len(specs),
                "fault_ids": [spec.fault_id for spec in specs],
                "detected": layer_detected,
                "recovered": layer_recovered,
                "mean_recovery_time_s": round(float(time_by_layer.loc[layer]), 6),
            }
        )
    return {
        "chapter": "ch22",
        "title": "故障注入清单",
        "synthetic_data": True,
        "seed": SEED,
        "faults": rows,
        "layers": layer_rows,
        "totals": {
            "faults": total,
            "detected": detected,
            "detection_rate": round(detected / total, 6),
            "recovered": recovered,
            "recovery_rate": round(recovered / total, 6),
            "mean_recovery_time_s": round(float(frame["recovery_time_s"].mean()), 6),
            "min_recovery_time_s": round(min(times), 6),
            "max_recovery_time_s": round(max(times), 6),
            "total_recovery_time_s": round(sum(times), 6),
            "time_model": "真实墙钟计时（time.perf_counter，单次实测；非确定性）",
            "timing": {
                "clock": "time.perf_counter",
                "unit": "s",
                "measured": True,
                "deterministic": False,
            },
        },
        "parquet_roundtrip": tabular.parquet_roundtrip(flat_rows, flat_columns),
        "execution_script": (
            "scripts/run_fault_drill.py（对本地临时工作区真实执行注入→检测→恢复→校验）"
        ),
        "drill_workspace": (
            "临时工作区（tempfile.TemporaryDirectory，每类故障独立副本，用完即清理）"
        ),
    }
