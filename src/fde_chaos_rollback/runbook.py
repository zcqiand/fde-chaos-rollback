"""ch26 runbook 与受训 owner：日常操作/排障/升级路径 + 交接考核题 + 独立排障通过率。

# @impl M05.F01.I01
"""

from __future__ import annotations

import random
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from . import faults, workspace
from .constants import SEED

RUNBOOK: Final[dict[str, object]] = {
    "title": "合成网关服务 runbook（日常操作 / 排障 / 升级路径）",
    "synthetic": True,
    "sections": [
        {
            "section_id": "R-01",
            "category": "日常操作",
            "title": "每日启动与健康检查",
            "items": [
                "核对健康检查 8 项：config_readable/config_valid/key_present/"
                "quota_available/no_stale_lock/model_registry_ok/data_integrity/no_crash_marker",
                "任一 false 先按排障章节处置，禁止带病放量",
            ],
        },
        {
            "section_id": "R-02",
            "category": "日常操作",
            "title": "每日数据快照与行数核对",
            "items": [
                "核对 orders.jsonl 非空行数 = 240",
                "核对 snapshot.json 的 sha256 与文件内容一致",
            ],
        },
        {
            "section_id": "R-03",
            "category": "日常操作",
            "title": "配置与模型版本一致性巡检",
            "items": [
                "比对 config model_version 与 models/registry.json active 版本",
                "校验模型产物 sha256 与注册表记录一致",
            ],
        },
        {
            "section_id": "R-04",
            "category": "排障",
            "title": "配置/熔断/密钥/配额/锁类告警",
            "items": [
                "config_readable/config_valid/key_present 失败 -> 执行 RB-CONFIG 配置层回滚",
                "quota_available/no_stale_lock 失败 -> 清理 quota 标记或过期锁文件后复核健康",
            ],
        },
        {
            "section_id": "R-05",
            "category": "排障",
            "title": "数据完整性告警",
            "items": [
                "data_integrity=false -> 核对行数与 sha256，执行 RB-DATA 数据层回滚",
                "恢复后确认 240 行且 snapshot 哈希一致",
            ],
        },
        {
            "section_id": "R-06",
            "category": "排障",
            "title": "模型与产物告警",
            "items": [
                "model_registry_ok=false -> 核对 active 版本与产物 sha256，"
                "执行 RB-MODEL 模型层回滚",
                "回滚后确认 active == config model_version",
            ],
        },
        {
            "section_id": "R-07",
            "category": "升级路径",
            "title": "分级升级矩阵与交接",
            "items": [
                "L1 值班 owner 15 分钟内响应；L2 平台值班 10 分钟；"
                "L3 研发 5 分钟；L4 事故指挥立即响应",
                "每次升级必须附带 health 失败项、last_good 备份版本与已执行的回滚剧本编号",
            ],
        },
    ],
    "escalation": [
        {
            "level": "L1",
            "trigger": "日常健康检查告警或单类故障",
            "owner_role": "值班 owner",
            "response_window": "15 分钟内响应",
            "section_ref": "R-07",
        },
        {
            "level": "L2",
            "trigger": "L1 在窗口内未恢复或影响面扩大",
            "owner_role": "平台值班工程师",
            "response_window": "10 分钟内响应",
            "section_ref": "R-07",
        },
        {
            "level": "L3",
            "trigger": "数据/模型层回滚失败或错误率持续超阈值",
            "owner_role": "平台/模型研发",
            "response_window": "5 分钟内响应",
            "section_ref": "R-07",
        },
        {
            "level": "L4",
            "trigger": "涉及全量流量或合规风险",
            "owner_role": "事故指挥（合成）",
            "response_window": "立即响应",
            "section_ref": "R-07",
        },
    ],
    "troubleshooting_flows": [
        {
            "symptom": "health config_readable / config_valid / key_present 任一为 false",
            "checks": [
                "读 config/service.json 是否合法 JSON",
                "核对 degrade_mode 与 breaker.failure_rate_threshold 取值",
                "核对 api_key_ref 为合成占位符非空",
            ],
            "action": "执行配置层回滚 RB-CONFIG 后复核 health",
            "rollback_ref": "RB-CONFIG",
            "section_ref": "R-04",
        },
        {
            "symptom": "health data_integrity=false（行数或 sha256 不符）",
            "checks": [
                "统计 orders.jsonl 非空行数",
                "对比 snapshot.json rows 与 sha256",
            ],
            "action": "执行数据层回滚 RB-DATA 并核对 240 行",
            "rollback_ref": "RB-DATA",
            "section_ref": "R-05",
        },
        {
            "symptom": "health model_registry_ok=false",
            "checks": [
                "核对 registry active 与 config model_version",
                "校验 artifact sha256 与注册表记录",
            ],
            "action": "执行模型层回滚 RB-MODEL 后复核",
            "rollback_ref": "RB-MODEL",
            "section_ref": "R-06",
        },
        {
            "symptom": "health quota_available 或 no_stale_lock 为 false",
            "checks": ["查看 run/quota.flag", "查看 run/worker.lock"],
            "action": "清理配额标记/残余锁后复核 health",
            "rollback_ref": "—",
            "section_ref": "R-04",
        },
        {
            "symptom": "熔断器跳闸频繁或错误率持续高于基线",
            "checks": [
                "查看 CB-01 状态与 20 请求滑窗错误率",
                "确认当前降级档位 DG-01..DG-05",
            ],
            "action": "按降级策略降级；仍不恢复则升级 L2",
            "rollback_ref": "—",
            "section_ref": "R-07",
        },
    ],
}


@dataclass(frozen=True)
class ExamQuestion:
    question_id: str
    category: str
    difficulty: float
    prompt: str
    expected_answer: str
    runbook_ref: str


EXAM_QUESTIONS: Final[tuple[ExamQuestion, ...]] = (
    ExamQuestion(
        "EX-01",
        "日常操作",
        0.2,
        "每日巡检必须核对的健康检查项有哪些？",
        "config_readable/config_valid/key_present/quota_available/no_stale_lock/"
        "model_registry_ok/data_integrity/no_crash_marker 共 8 项",
        "R-01",
    ),
    ExamQuestion(
        "EX-02",
        "日常操作",
        0.25,
        "数据快照核对的两个指标是什么？",
        "orders.jsonl 非空行数 240 与 snapshot.json 的 sha256",
        "R-02",
    ),
    ExamQuestion(
        "EX-03",
        "日常操作",
        0.3,
        "如何确认配置中的模型版本与模型注册表一致？",
        "比较 config model_version 与 registry active，并校验产物 sha256",
        "R-03",
    ),
    ExamQuestion(
        "EX-04",
        "排障",
        0.45,
        "健康检查 config_valid=false 时第一步做什么？",
        "执行配置层回滚 RB-CONFIG 并复核 health",
        "R-04",
    ),
    ExamQuestion(
        "EX-05",
        "排障",
        0.5,
        "data_integrity=false 且行数为 239，用哪本回滚剧本？恢复后应为多少行？",
        "RB-DATA，恢复后应为 240 行且 sha256 一致",
        "R-05",
    ),
    ExamQuestion(
        "EX-06",
        "排障",
        0.55,
        "model_registry_ok=false 的两个常见原因？",
        "模型版本不一致（FI-09）或产物缺失/哈希不一致（FI-10）",
        "R-06",
    ),
    ExamQuestion(
        "EX-07",
        "排障",
        0.6,
        "熔断器 CB-01 的关键阈值有哪些？",
        "failure_rate_threshold=0.5、min_requests=20、cooldown_requests=40、half_open_probes=5",
        "R-07",
    ),
    ExamQuestion(
        "EX-08",
        "升级路径",
        0.65,
        "什么情况升级到 L2？",
        "L1 值班 owner 在响应窗口内未恢复或影响面扩大",
        "R-07",
    ),
    ExamQuestion(
        "EX-09",
        "升级路径",
        0.7,
        "L3 升级的触发条件与接手角色？",
        "数据/模型层回滚失败或错误率持续超阈值，由平台/模型研发接手",
        "R-07",
    ),
    ExamQuestion(
        "EX-10",
        "升级路径",
        0.75,
        "交接考核的通过标准是什么？",
        "考核题 >=8/10 且 3 类排障演练全部通过",
        "R-07",
    ),
)

EXAM_PASS_THRESHOLD: Final[int] = 8


@dataclass(frozen=True)
class OwnerProfile:
    owner_id: str
    name: str
    topic_proficiency: dict[str, float]
    layer_proficiency: dict[str, float]


OWNER_PROFILES: Final[tuple[OwnerProfile, ...]] = (
    OwnerProfile(
        "OW-01",
        "值班工程师A（合成）",
        {"日常操作": 0.95, "排障": 0.95, "升级路径": 0.95},
        {"runtime": 0.95, "filesystem": 0.9, "data": 0.95, "config": 0.95, "model": 0.95},
    ),
    OwnerProfile(
        "OW-02",
        "值班工程师B（合成）",
        {"日常操作": 0.9, "排障": 0.9, "升级路径": 0.9},
        {"runtime": 0.9, "filesystem": 0.85, "data": 0.85, "config": 0.85, "model": 0.85},
    ),
    OwnerProfile(
        "OW-03",
        "值班工程师C（合成）",
        {"日常操作": 0.6, "排障": 0.45, "升级路径": 0.55},
        {"runtime": 0.75, "filesystem": 0.7, "data": 0.55, "config": 0.7, "model": 0.55},
    ),
)

HANDOVER_DRILLS: Final[tuple[dict[str, object], ...]] = (
    {
        "drill_id": "HD-01",
        "fault_id": "FI-05",
        "layer": "data",
        "difficulty": 0.8,
        "title": "数据快照校验失败（FI-05）独立排障",
    },
    {
        "drill_id": "HD-02",
        "fault_id": "FI-08",
        "layer": "config",
        "difficulty": 0.75,
        "title": "密钥引用缺失（FI-08）独立排障",
    },
    {
        "drill_id": "HD-03",
        "fault_id": "FI-09",
        "layer": "model",
        "difficulty": 0.8,
        "title": "模型版本不一致（FI-09）独立排障",
    },
)

_FAULT_BY_ID: Final[dict[str, faults.FaultSpec]] = {
    spec.fault_id: spec for spec in faults.FAULT_CATALOG
}


def _run_owner_drill(owner: OwnerProfile, drill: dict[str, object]) -> dict[str, object]:
    fault_id = str(drill["fault_id"])
    layer = str(drill["layer"])
    difficulty = float(str(drill["difficulty"]))
    spec = _FAULT_BY_ID[fault_id]
    proficiency = owner.layer_proficiency[layer]
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "ws"
        workspace.init_workspace(ws)
        workspace.create_backup(ws)
        spec.inject(ws)
        broken = workspace.GatewayService(ws).health()
        detected: bool = (not broken.healthy) and spec.expected_signal in broken.failed_checks
        handled = proficiency >= difficulty
        if handled:
            spec.recover(ws)
        after = workspace.GatewayService(ws).health()
        passed = detected and handled and after.healthy
        return {
            "drill_id": str(drill["drill_id"]),
            "fault_id": fault_id,
            "layer": layer,
            "difficulty": difficulty,
            "detected": detected,
            "actioned": handled,
            "recovered": after.healthy,
            "passed": passed,
        }


# @impl M05.F01.I02
def runbook_report() -> dict[str, object]:
    """生成 ch26 读数：runbook 结构、10 道交接考核题与 3 位受训 owner 独立排障通过率。"""
    owners_out: list[dict[str, object]] = []
    for owner_index, owner in enumerate(OWNER_PROFILES):
        correct = 0
        for question_index, question in enumerate(EXAM_QUESTIONS):
            rng = random.Random(SEED + 10000 + owner_index * 131 + question_index * 17)
            if rng.random() < owner.topic_proficiency[question.category]:
                correct += 1
        exam_passed = correct >= EXAM_PASS_THRESHOLD
        drill_results = [_run_owner_drill(owner, drill) for drill in HANDOVER_DRILLS]
        drills_passed = sum(1 for row in drill_results if row["passed"] is True)
        owners_out.append(
            {
                "owner_id": owner.owner_id,
                "name": owner.name,
                "exam_correct": correct,
                "exam_total": len(EXAM_QUESTIONS),
                "exam_passed": exam_passed,
                "drills_passed": drills_passed,
                "drills_total": len(HANDOVER_DRILLS),
                "drill_results": drill_results,
                "independent_pass": exam_passed and drills_passed == len(HANDOVER_DRILLS),
            }
        )
    independent = sum(1 for row in owners_out if row["independent_pass"] is True)
    exam_passed_count = sum(1 for row in owners_out if row["exam_passed"] is True)
    drills_total = len(OWNER_PROFILES) * len(HANDOVER_DRILLS)
    drills_passed_total = 0
    for row in owners_out:
        value = row["drills_passed"]
        if isinstance(value, int):
            drills_passed_total += value
    return {
        "chapter": "ch26",
        "title": "runbook 与受训 owner",
        "synthetic_data": True,
        "seed": SEED,
        "runbook": RUNBOOK,
        "exam": {
            "questions": len(EXAM_QUESTIONS),
            "pass_threshold": EXAM_PASS_THRESHOLD,
            "categories": ["日常操作", "排障", "升级路径"],
            "questions_list": [
                {
                    "question_id": question.question_id,
                    "category": question.category,
                    "difficulty": question.difficulty,
                    "prompt": question.prompt,
                    "expected_answer": question.expected_answer,
                    "runbook_ref": question.runbook_ref,
                }
                for question in EXAM_QUESTIONS
            ],
        },
        "handover_drills": [dict(drill) for drill in HANDOVER_DRILLS],
        "owners": owners_out,
        "summary": {
            "owners": len(owners_out),
            "independent_pass": independent,
            "independent_pass_rate": round(independent / len(owners_out), 6),
            "exam_pass": exam_passed_count,
            "exam_pass_rate": round(exam_passed_count / len(owners_out), 6),
            "drills_total": drills_total,
            "drills_passed": drills_passed_total,
            "drill_pass_rate": round(drills_passed_total / drills_total, 6),
        },
    }
