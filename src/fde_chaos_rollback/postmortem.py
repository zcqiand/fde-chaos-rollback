"""ch25 事故复盘：复盘模板 + 基于注入故障的完整复盘样例 + 复盘项转回归用例。

# @impl M04.F01.I01
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from . import faults, workspace
from .constants import SEED

REVIEW_TEMPLATE: Final[dict[str, object]] = {
    "template_id": "PM-TPL-01",
    "title": "合成事故复盘模板（时间线用相对请求序号/步骤号，不含墙钟时间）",
    "sections": [
        {
            "key": "summary",
            "title": "事故摘要",
            "required_fields": ["incident_id", "title", "severity", "summary"],
        },
        {
            "key": "impact",
            "title": "影响面",
            "required_fields": [
                "affected_requests",
                "peak_error_rate",
                "duration_requests",
            ],
        },
        {
            "key": "timeline",
            "title": "时间线（相对请求序号）",
            "required_fields": ["step", "event", "source"],
        },
        {
            "key": "root_cause",
            "title": "根因分析（5 Whys）",
            "required_fields": ["root_cause_chain", "contributing_factors"],
        },
        {
            "key": "actions",
            "title": "改进项与行动项",
            "required_fields": [
                "action_id",
                "description",
                "owner_role",
                "due_days",
                "type",
                "linked_case_id",
            ],
        },
        {
            "key": "lessons",
            "title": "经验与反经验",
            "required_fields": ["what_went_well", "what_went_wrong"],
        },
    ],
}

ACTION_ITEMS: Final[tuple[dict[str, object], ...]] = (
    {
        "action_id": "AI-01",
        "description": "配置加载期校验 degrade_mode 与熔断阈值取值，非法配置拒绝启动",
        "owner_role": "平台工程师",
        "due_days": 3,
        "type": "test",
        "linked_case_id": "RT-01",
        "status": "已转化",
    },
    {
        "action_id": "AI-02",
        "description": "模型产物加载前校验 sha256，缺失或不匹配拒绝切换",
        "owner_role": "模型平台",
        "due_days": 5,
        "type": "test",
        "linked_case_id": "RT-02",
        "status": "已转化",
    },
    {
        "action_id": "AI-03",
        "description": "数据快照校验不一致时从备份快照回滚并告警",
        "owner_role": "数据平台",
        "due_days": 5,
        "type": "test",
        "linked_case_id": "RT-03",
        "status": "已转化",
    },
    {
        "action_id": "AI-04",
        "description": "熔断阈值配置加取值范围校验（0 < 阈值 <= 1）",
        "owner_role": "平台工程师",
        "due_days": 3,
        "type": "test",
        "linked_case_id": "RT-04",
        "status": "已转化",
    },
    {
        "action_id": "AI-05",
        "description": "存储配额耗尽时健康检查暴露 quota 告警并返回降级错误码",
        "owner_role": "SRE",
        "due_days": 4,
        "type": "test",
        "linked_case_id": "RT-05",
        "status": "已转化",
    },
    {
        "action_id": "AI-06",
        "description": "残余锁文件进入健康检查告警，重启前先清理",
        "owner_role": "SRE",
        "due_days": 2,
        "type": "test",
        "linked_case_id": "RT-06",
        "status": "已转化",
    },
    {
        "action_id": "AI-07",
        "description": "把排障路径与升级矩阵写入 runbook 并纳入交接考核",
        "owner_role": "值班 owner",
        "due_days": 7,
        "type": "process",
        "linked_case_id": None,
        "status": "已转 runbook/考核题",
    },
    {
        "action_id": "AI-08",
        "description": "每日巡检增加配置与模型版本一致性核对项",
        "owner_role": "值班 owner",
        "due_days": 7,
        "type": "process",
        "linked_case_id": None,
        "status": "已转 runbook 巡检项",
    },
)

SAMPLE_POSTMORTEM: Final[dict[str, object]] = {
    "incident_id": "PM-001",
    "title": "合成事故：模型版本切换未校验产物哈希叠加熔断阈值误配，过载期错误率拉高",
    "severity": "S1",
    "synthetic": True,
    "based_on_faults": ["FI-07", "FI-09"],
    "summary": (
        "合成网关在模型版本切换演练中，因产物哈希未校验且配置熔断阈值被误配为 1.8（合法上限 1），"
        "熔断器未能在过载初期跳闸；值班 owner 按 runbook 回滚模型层与配置层后恢复，"
        "事后把 8 条改进项中的 6 条转成可执行回归用例。"
    ),
    "impact": {
        "affected_requests": 120,
        "peak_error_rate": 0.75,
        "duration_requests": 120,
        "degraded_requests": 90,
        "fallback_error_rate": 0.03,
    },
    "timeline": [
        {
            "step": "T+0",
            "event": "第 60 个请求起合成过载开始（主路径失败率 0.75）",
            "source": "load-plan",
        },
        {
            "step": "T+20",
            "event": "熔断器 CB-01 本应跳闸，但阈值被误配为 1.8，仍保持 closed",
            "source": "config-audit",
        },
        {
            "step": "T+45",
            "event": "值班 owner 巡检发现 health config_valid=false（degrade_mode=broken）",
            "source": "health-check",
        },
        {
            "step": "T+60",
            "event": "同时发现模型注册表 active=m-9.9.9 与配置 model_version=m-2.1.0 不符",
            "source": "health-check",
        },
        {
            "step": "T+70",
            "event": "执行配置层回滚 RB-CONFIG，config_valid 恢复 true",
            "source": "rollback",
        },
        {
            "step": "T+85",
            "event": "执行模型层回滚 RB-MODEL，model_registry_ok 恢复 true",
            "source": "rollback",
        },
        {
            "step": "T+120",
            "event": "过载结束进入恢复期，错误率回落到基线区间",
            "source": "load-plan",
        },
    ],
    "root_cause_chain": [
        "为什么过载期错误率一度达到 0.75？因为熔断器 CB-01 没有按预期跳闸。",
        "为什么熔断器没有跳闸？因为 breaker.failure_rate_threshold 被写成 1.8，永远达不到 0.75。",
        "为什么配置出现非法阈值仍被加载？因为配置加载期没有做取值范围校验。",
        "为什么模型层同时出现版本不一致？因为切换模型时只改注册表 active，"
        "未校验产物 sha256 与配置一致性。",
        "为什么这些问题没被提前发现？因为首个 eval 集没有覆盖配置合法性与模型产物校验。",
    ],
    "contributing_factors": [
        "配置变更缺少取值范围校验",
        "模型切换缺少产物哈希校验",
        "健康检查覆盖项未被日常巡检强制核对",
    ],
    "what_went_well": [
        "健康检查 8 项检查在 45 个请求内暴露了配置非法",
        "三层回滚剧本 RB-CONFIG / RB-MODEL 一次成功且无数据丢失",
    ],
    "what_went_wrong": [
        "配置误配未被加载期拦截",
        "复盘项中 2 条流程类行动项未落成自动化用例（只进 runbook 与考核题）",
    ],
    "action_items": [dict(item) for item in ACTION_ITEMS],
}


@dataclass(frozen=True)
class RegressionCase:
    case_id: str
    action_item_id: str
    title: str
    check: Callable[[], bool]


def _check_rt01() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "ws"
        workspace.init_workspace(ws)
        faults.inject_flag_misconfig(ws)
        report = workspace.GatewayService(ws).health()
        return (not report.healthy) and "config_valid" in report.failed_checks


def _check_rt02() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "ws"
        workspace.init_workspace(ws)
        artifact = ws / workspace.MODEL_ARTIFACT_REL
        artifact.write_bytes(artifact.read_bytes() + b"-tampered")
        report = workspace.GatewayService(ws).health()
        return (not report.healthy) and "model_registry_ok" in report.failed_checks


def _check_rt03() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "ws"
        workspace.init_workspace(ws)
        workspace.create_backup(ws)
        faults.inject_snapshot_corrupt(ws)
        service = workspace.GatewayService(ws)
        broken = service.health()
        workspace.restore_data(ws)
        after = service.health()
        return (not broken.healthy) and "data_integrity" in broken.failed_checks and after.healthy


def _check_rt04() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "ws"
        workspace.init_workspace(ws)
        path = ws / workspace.CONFIG_REL
        cfg: object = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(cfg, dict):
            return False
        breaker = cfg.get("breaker")
        if not isinstance(breaker, dict):
            return False
        breaker["failure_rate_threshold"] = 1.8
        path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report = workspace.GatewayService(ws).health()
        return (not report.healthy) and "config_valid" in report.failed_checks


def _check_rt05() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "ws"
        workspace.init_workspace(ws)
        faults.inject_quota(ws)
        report = workspace.GatewayService(ws).health()
        return (not report.healthy) and "quota_available" in report.failed_checks


def _check_rt06() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "ws"
        workspace.init_workspace(ws)
        faults.inject_lock(ws)
        report = workspace.GatewayService(ws).health()
        return (not report.healthy) and "no_stale_lock" in report.failed_checks


REGRESSION_CASES: Final[tuple[RegressionCase, ...]] = (
    RegressionCase(
        "RT-01", "AI-01", "非法配置（degrade_mode/熔断阈值）被健康检查拦截", _check_rt01
    ),
    RegressionCase("RT-02", "AI-02", "模型产物哈希被篡改时健康检查失败", _check_rt02),
    RegressionCase("RT-03", "AI-03", "快照校验失败后可回滚恢复健康", _check_rt03),
    RegressionCase("RT-04", "AI-04", "熔断阈值超范围被健康检查拦截", _check_rt04),
    RegressionCase("RT-05", "AI-05", "存储配额耗尽暴露 quota 告警", _check_rt05),
    RegressionCase("RT-06", "AI-06", "残余锁文件暴露 no_stale_lock 告警", _check_rt06),
)


# @impl M04.F01.I02
def postmortem_report() -> dict[str, object]:
    """生成 ch25 读数：复盘模板、完整样例、行动项转回归用例转化率与用例执行结果。"""
    executed: list[dict[str, object]] = []
    for case in REGRESSION_CASES:
        executed.append(
            {
                "case_id": case.case_id,
                "action_item_id": case.action_item_id,
                "title": case.title,
                "passed": bool(case.check()),
            }
        )
    passed = sum(1 for row in executed if row["passed"] is True)
    testable = [item for item in ACTION_ITEMS if item["type"] == "test"]
    converted = [item for item in testable if item["linked_case_id"] is not None]
    return {
        "chapter": "ch25",
        "title": "事故复盘",
        "synthetic_data": True,
        "seed": SEED,
        "template": REVIEW_TEMPLATE,
        "sample_postmortem": SAMPLE_POSTMORTEM,
        "action_items": {
            "total": len(ACTION_ITEMS),
            "converted_to_cases": len(converted),
            "process_items": len(ACTION_ITEMS) - len(testable),
            "conversion_rate": round(len(converted) / len(ACTION_ITEMS), 6),
            "testable_items": len(testable),
            "testable_conversion_rate": round(len(converted) / len(testable), 6),
            "items": [dict(item) for item in ACTION_ITEMS],
        },
        "regression_cases": {
            "total": len(REGRESSION_CASES),
            "passed": passed,
            "pass_rate": round(passed / len(REGRESSION_CASES), 6),
            "cases": executed,
        },
    }
