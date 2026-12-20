"""ch23 回滚演练：数据/配置/模型三层回滚剧本 + 演练成功次数与恢复耗时。

# @impl M02.F01.I01
"""

from __future__ import annotations

import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pandas as pd

from . import faults, tabular, workspace
from .constants import SEED


@dataclass(frozen=True)
class RollbackScript:
    script_id: str
    layer: str
    title: str
    steps: tuple[str, ...]
    restore: Callable[[Path], None]


ROLLBACK_PLAYBOOKS: Final[tuple[RollbackScript, ...]] = (
    RollbackScript(
        "RB-DATA",
        "data",
        "数据层回滚剧本（备份快照恢复）",
        (
            "冻结写入并记录当前行数",
            "校验备份 manifest 与快照 sha256",
            "从 backup/data 恢复 orders.jsonl 与 snapshot.json",
            "核对恢复后行数 240 与 sha256 一致",
            "解除写入冻结并复核健康检查",
        ),
        workspace.restore_data,
    ),
    RollbackScript(
        "RB-CONFIG",
        "config",
        "配置层回滚剧本（上一版配置备份替换）",
        (
            "读取 config/service.json 当前版本",
            "从备份额取上一版合法配置并校验 schema",
            "原子替换配置文件",
            "复核 degrade_mode 与熔断阈值取值合法",
        ),
        workspace.restore_config,
    ),
    RollbackScript(
        "RB-MODEL",
        "model",
        "模型层回滚剧本（注册表版本回切）",
        (
            "暂停新请求路由到当前模型版本",
            "从备份恢复 models/registry.json 与产物文件",
            "校验产物 sha256 与注册表记录一致",
            "确认 active 版本等于配置 model_version",
            "灰度探测 5 条请求通过后恢复全量路由",
        ),
        workspace.restore_model,
    ),
)

_PLAYBOOK_BY_ID: Final[dict[str, RollbackScript]] = {
    playbook.script_id: playbook for playbook in ROLLBACK_PLAYBOOKS
}


def _inject_data_extra_row(ws: Path) -> None:
    path = ws / workspace.DATA_REL
    existing = path.read_text(encoding="utf-8")
    row = (
        '{"order_id": "ORD-9999", "amount_cents": 1, "status": "paid", '
        '"model_version": "m-2.1.0"}\n'
    )
    path.write_text(existing + row, encoding="utf-8")


def _inject_artifact_tamper(ws: Path) -> None:
    artifact = ws / workspace.MODEL_ARTIFACT_REL
    artifact.write_bytes(artifact.read_bytes() + b"-tampered")


@dataclass(frozen=True)
class RollbackDrill:
    drill_id: str
    layer: str
    script_id: str
    fault_title: str
    inject: Callable[[Path], None]


ROLLBACK_DRILLS: Final[tuple[RollbackDrill, ...]] = (
    RollbackDrill(
        "RBK-01", "data", "RB-DATA", "数据快照校验不一致", faults.inject_snapshot_corrupt
    ),
    RollbackDrill(
        "RBK-02", "data", "RB-DATA", "数据半写丢行（239/240）", faults.inject_partial_write
    ),
    RollbackDrill("RBK-03", "data", "RB-DATA", "数据多写脏行（241/240）", _inject_data_extra_row),
    RollbackDrill(
        "RBK-04", "config", "RB-CONFIG", "配置文件截断损坏", faults.inject_config_truncate
    ),
    RollbackDrill(
        "RBK-05", "config", "RB-CONFIG", "开关与熔断阈值误配", faults.inject_flag_misconfig
    ),
    RollbackDrill("RBK-06", "config", "RB-CONFIG", "密钥引用缺失", faults.inject_key_missing),
    RollbackDrill(
        "RBK-07", "model", "RB-MODEL", "模型版本与配置不一致", faults.inject_model_version_mismatch
    ),
    RollbackDrill("RBK-08", "model", "RB-MODEL", "模型产物缺失", faults.inject_artifact_missing),
    RollbackDrill("RBK-09", "model", "RB-MODEL", "模型产物哈希被篡改", _inject_artifact_tamper),
)


def run_rollback_drill(drill: RollbackDrill) -> dict[str, object]:
    """在独立临时工作区真实执行：注入 -> 体检确认异常 -> 执行回滚剧本 -> 复核，并墙钟计时。"""
    playbook = _PLAYBOOK_BY_ID[drill.script_id]
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "ws"
        t0 = time.perf_counter()
        workspace.init_workspace(ws)
        workspace.create_backup(ws)
        baseline = workspace.GatewayService(ws).health()
        drill.inject(ws)
        broken = workspace.GatewayService(ws).health()
        detected_broken = (not broken.healthy) and baseline.healthy
        detect_s = time.perf_counter() - t0
        t_apply = time.perf_counter()
        playbook.restore(ws)
        apply_s = time.perf_counter() - t_apply
        t_verify = time.perf_counter()
        after = workspace.GatewayService(ws).health()
        rows_after = workspace.count_rows(ws)
        verify_s = time.perf_counter() - t_verify
        total_s = time.perf_counter() - t0
        rows_before = workspace.ORDER_ROWS
        data_loss = max(rows_before - rows_after, 0) if rows_after >= 0 else rows_before
        verified_healthy = after.healthy
        success = (
            detected_broken and verified_healthy and rows_after == rows_before and data_loss == 0
        )
        return {
            "drill_id": drill.drill_id,
            "layer": drill.layer,
            "rollback_script": drill.script_id,
            "fault_title": drill.fault_title,
            "baseline_healthy": baseline.healthy,
            "broken_signals": list(broken.failed_checks),
            "detected_broken": detected_broken,
            "rollback_applied": True,
            "verified_healthy": verified_healthy,
            "success": success,
            "rows_before": rows_before,
            "rows_after": rows_after,
            "data_loss_rows": data_loss,
            "recovery_time_s": round(total_s, 6),
            "recovery_steps": {
                "detect_s": round(detect_s, 6),
                "apply_s": round(apply_s, 6),
                "verify_s": round(verify_s, 6),
            },
            "timing": {"clock": "time.perf_counter", "unit": "s", "measured": True},
        }


# @impl M02.F01.I02
def _measured_seconds(row: dict[str, object]) -> float:
    value = row.get("recovery_time_s")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise TypeError("recovery_time_s 必须是数值")
    return float(value)


def rollback_report() -> dict[str, object]:
    """生成 ch23 读数：三层回滚剧本、9 次演练成功次数与墙钟恢复耗时。"""
    drills = [run_rollback_drill(drill) for drill in ROLLBACK_DRILLS]
    succeeded = sum(1 for row in drills if row["success"] is True)
    flat_columns = [
        "drill_id",
        "layer",
        "success",
        "rows_before",
        "rows_after",
        "data_loss_rows",
        "recovery_time_s",
    ]
    flat_rows: list[dict[str, object]] = [
        {
            "drill_id": row["drill_id"],
            "layer": row["layer"],
            "success": row["success"],
            "rows_before": row["rows_before"],
            "rows_after": row["rows_after"],
            "data_loss_rows": row["data_loss_rows"],
            "recovery_time_s": row["recovery_time_s"],
        }
        for row in drills
    ]
    times = [_measured_seconds(row) for row in drills]
    frame = pd.DataFrame(flat_rows, columns=flat_columns)
    time_by_layer = frame.groupby("layer")["recovery_time_s"].mean()
    layer_rows: list[dict[str, object]] = []
    for layer in ("data", "config", "model"):
        layer_drills = [row for row in drills if row["layer"] == layer]
        layer_ok = sum(1 for row in layer_drills if row["success"] is True)
        layer_rows.append(
            {
                "layer": layer,
                "drills": len(layer_drills),
                "succeeded": layer_ok,
                "success_rate": round(layer_ok / len(layer_drills), 6),
                "mean_recovery_time_s": round(float(time_by_layer.loc[layer]), 6),
            }
        )
    return {
        "chapter": "ch23",
        "title": "回滚演练",
        "synthetic_data": True,
        "seed": SEED,
        "playbooks": [
            {
                "script_id": playbook.script_id,
                "layer": playbook.layer,
                "title": playbook.title,
                "steps": list(playbook.steps),
            }
            for playbook in ROLLBACK_PLAYBOOKS
        ],
        "checkpoint": {
            "rows": workspace.ORDER_ROWS,
            "backup_manifest": "backup/manifest.json",
            "snapshot_path": workspace.SNAPSHOT_REL,
        },
        "drills": drills,
        "parquet_roundtrip": tabular.parquet_roundtrip(flat_rows, flat_columns),
        "summary": {
            "drills": len(drills),
            "succeeded": succeeded,
            "success_rate": round(succeeded / len(drills), 6),
            "rpo_rows": 0,
            "layer_summary": layer_rows,
            "total_recovery_time_s": round(sum(times), 6),
            "mean_recovery_time_s": round(float(frame["recovery_time_s"].mean()), 6),
            "min_recovery_time_s": round(min(times), 6),
            "max_recovery_time_s": round(max(times), 6),
            "time_model": "真实墙钟计时（time.perf_counter，单次实测；非确定性）",
            "timing": {
                "clock": "time.perf_counter",
                "unit": "s",
                "measured": True,
                "deterministic": False,
            },
        },
    }
