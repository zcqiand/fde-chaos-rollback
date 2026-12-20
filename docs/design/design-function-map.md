# 设计与功能对齐 — 故障注入与回滚实验台

> 人填、人评审。机器只检查功能 ID 存在性。

## 映射表

| 功能子项 ID | 页面/组件 | 接口 | 数据表 | 权限码 | 设计稿 | 状态 |
|---|---|---|---|---|---|---|
| M01.F01.I01 | — | faults.FAULT_CATALOG / FAULT_LAYERS / FaultSpec | 工作区文件（run/crash.flag、run/worker.lock、run/quota.flag、config/service.json、data/snapshot.json、models/registry.json 等） | — | src/fde_chaos_rollback/faults.py | 已上线 |
| M01.F01.I02 | — | faults.run_drill / faults.fault_report / _measured_seconds / tabular.parquet_roundtrip | 临时工作区（tempfile，每类故障独立副本）+ parquet 字节 | — | src/fde_chaos_rollback/faults.py, tabular.py | 已上线 |
| M02.F01.I01 | — | rollback.ROLLBACK_PLAYBOOKS / RollbackScript | 工作区 backup/（config/data/model 备份与 manifest） | — | src/fde_chaos_rollback/rollback.py | 已上线 |
| M02.F01.I02 | — | rollback.run_rollback_drill / rollback.rollback_report / _measured_seconds / tabular.parquet_roundtrip | 工作区 backup/ + 临时副本 + parquet 字节 | — | src/fde_chaos_rollback/rollback.py, tabular.py | 已上线 |
| M03.F01.I01 | — | resilience.DEGRADE_STRATEGIES / BREAKER_CONFIG | 内存策略与熔断配置 | — | src/fde_chaos_rollback/resilience.py | 已上线 |
| M03.F01.I02 | — | resilience.simulate_without_protection / simulate_with_protection / resilience_report | 内存请求序列（300 条确定性） | — | src/fde_chaos_rollback/resilience.py | 已上线 |
| M04.F01.I01 | — | postmortem.REVIEW_TEMPLATE / SAMPLE_POSTMORTEM / ACTION_ITEMS | 内存复盘样例 | — | src/fde_chaos_rollback/postmortem.py | 已上线 |
| M04.F01.I02 | — | postmortem.REGRESSION_CASES / postmortem_report | 内存回归用例（6 条真实执行） | — | src/fde_chaos_rollback/postmortem.py | 已上线 |
| M05.F01.I01 | — | runbook.RUNBOOK / EXAM_QUESTIONS / OwnerProfile | 内存 runbook 与题库 | — | src/fde_chaos_rollback/runbook.py | 已上线 |
| M05.F01.I02 | — | runbook.HANDOVER_DRILLS / _run_owner_drill / runbook_report | 内存 owner 考核记录 | — | src/fde_chaos_rollback/runbook.py | 已上线 |

## 约定

1. 本仓无 UI、无权限码，接口列填 Python 入口符号；被测对象为本地合成网关工作区，全部数据为合成，不连接共享/生产数据库或任何外部服务。
2. 状态列必须与功能清单一致，不一致以功能清单为准。
