# 功能清单（Function Tree）— 故障注入与回滚实验台

> **本仓唯一锚点。** 需求、设计、测试都引用这里的 ID。不在这里的 ID 是悬空引用。
> 本仓是 xr-know-030《FDE实战：从脏数据、翻车事故到 AI Agent 交付》第 22-26 章的教学实验台。
> 全部工作区、合成网关服务、故障清单、演练、复盘样例与受训 owner 记录均为合成数据（非真实客户/真实事故/真实公司系统），读数由 `scripts/make_reports.py` 重跑产出。

## 编号规则

| 层级 | 名称 | 格式 | 含义 |
|---|---|---|---|
| 一级 | 功能模块 | `M01` | 一章对应一个模块（ch22-ch26） |
| 二级 | 功能 | `M01.F01` | 一个完整闭环能力 |
| 三级 | 功能子项 | `M01.F01.I01` | 技术交付单元（一个模块/一组读数） |

**状态**：`规划` | `开发中` | `已上线` | `已废弃`
**子项类型**：`接口`（本仓为纯 Python 库 + CLI 报告生成实验台）
**交付**：`仅后端`

## 模块总览

| 模块 ID | 模块名称 | 说明 | 状态 |
|---|---|---|---|
| M01 | 故障注入（ch22） | 5 层×10 类故障清单 + 注入→检测→恢复→校验演练与恢复耗时读数 | 已上线 |
| M02 | 回滚演练（ch23） | 3 层回滚剧本（数据/配置/模型）+ 9 次演练成功率与数据丢失读数 | 已上线 |
| M03 | 降级与熔断（ch24） | 5 档降级策略 + 熔断器 CB-01 配置 + 过载期错误率与恢复曲线读数 | 已上线 |
| M04 | 事故复盘（ch25） | 6 段复盘模板与完整合成样例 + 行动项转回归用例与真实执行读数 | 已上线 |
| M05 | runbook 与受训 owner（ch26） | 7 段 runbook（日常/排障/升级）+ 10 题考核 + 3 位受训 owner 独立排障读数 | 已上线 |

---

## M01 故障注入（ch22）

| 功能 ID | 功能名称 | 说明 | 状态 |
|---|---|---|---|
| M01.F01 | 分层故障清单与注入演练 | 5 层×2=10 类故障（runtime/filesystem/data/config/model）+ 逐类注入检测恢复校验 | 已上线 |

### M01.F01 分层故障清单与注入演练

| 子项 ID | 名称 | 类型 | 交付 | 说明 | 状态 |
|---|---|---|---|---|---|
| M01.F01.I01 | 分层故障清单 | 接口 | 仅后端 | faults.FAULT_CATALOG：FI-01..FI-10（runtime crash/stale_lock、filesystem quota/config_truncate、data snapshot_corrupt/partial_write、config flag_misconfig/key_missing、model version_mismatch/artifact_missing），每项含层/目标/预期信号/恢复步骤 | 已上线 |
| M01.F01.I02 | 注入演练与恢复耗时读数 | 接口 | 仅后端 | faults.run_drill / fault_report：detected 10/10、recovered 10/10；recovery_time_s 由 time.perf_counter 真实计时（分段 detect_s/restore_s/verify_s；本报告实测 mean 0.032022s / max 0.110748s，每次重跑变动；timing 声明 measured=true/deterministic=false）；pandas 分层均值 + 10 行 parquet 往返回环；执行脚本 scripts/run_fault_drill.py（本地临时工作区真实注入→检测→恢复→校验，8 项健康检查） | 已上线 |

---

## M02 回滚演练（ch23）

| 功能 ID | 功能名称 | 说明 | 状态 |
|---|---|---|---|
| M02.F01 | 三层回滚剧本与演练 | 3 本回滚剧本（数据/配置/模型）与 9 次回滚演练（每层 3 次） | 已上线 |

### M02.F01 三层回滚剧本与演练

| 子项 ID | 名称 | 类型 | 交付 | 说明 | 状态 |
|---|---|---|---|---|---|
| M02.F01.I01 | 三层回滚剧本 | 接口 | 仅后端 | rollback.ROLLBACK_PLAYBOOKS：RB-DATA / RB-CONFIG / RB-MODEL（恢复步骤列表，无固定耗时），恢复源为工作区 backup/ 备份目录 | 已上线 |
| M02.F01.I02 | 回滚演练成功率与数据丢失读数 | 接口 | 仅后端 | rollback.run_rollback_drill / rollback_report：9 次演练 RBK-01..RBK-09 全部成功（success_rate 1.0）、rpo_rows 0、data_loss_rows 0、恢复后 240 行；recovery_time_s 由 time.perf_counter 真实计时（分段 detect_s/apply_s/verify_s；本报告实测 mean 0.042764s / max 0.251966s，每次重跑变动；timing 声明 measured=true/deterministic=false）；pandas 分层均值 + 9 行 parquet 往返回环 | 已上线 |

---

## M03 降级与熔断（ch24）

| 功能 ID | 功能名称 | 说明 | 状态 |
|---|---|---|---|
| M03.F01 | 降级策略与熔断器保护 | 5 档降级策略 + 熔断器 CB-01 状态机 + 300 请求有/无保护对照 | 已上线 |

### M03.F01 降级策略与熔断器保护

| 子项 ID | 名称 | 类型 | 交付 | 说明 | 状态 |
|---|---|---|---|---|---|
| M03.F01.I01 | 降级策略表与熔断器配置 | 接口 | 仅后端 | resilience.DEGRADE_STRATEGIES（DG-01..DG-05）/ BREAKER_CONFIG：CB-01 失败率阈值 0.5、最小请求 20、窗口 20、冷却 40、半开探测 5、半开失败阈值 0.4、降级阈值 0.35 | 已上线 |
| M03.F01.I02 | 过载错误率与恢复曲线读数 | 接口 | 仅后端 | resilience.resilience_report：300 请求（baseline 60/overload 120/recovery 120）；过载错误率 0.733333→0.175（error_rate_reduction 0.761364）；breaker_trips 3、half_open_probes 15、degraded_requests 120（过载占比 0.8）、recovery_requests_to_baseline 22；15 窗错误率曲线 | 已上线 |

---

## M04 事故复盘（ch25）

| 功能 ID | 功能名称 | 说明 | 状态 |
|---|---|---|---|
| M04.F01 | 复盘模板与行动项回归化 | 6 段复盘模板 + 完整合成样例 PM-001 + 行动项转回归用例并执行 | 已上线 |

### M04.F01 复盘模板与行动项回归化

| 子项 ID | 名称 | 类型 | 交付 | 说明 | 状态 |
|---|---|---|---|---|---|
| M04.F01.I01 | 复盘模板与完整样例 | 接口 | 仅后端 | postmortem.REVIEW_TEMPLATE / SAMPLE_POSTMORTEM / ACTION_ITEMS：6 段模板 + 合成样例 PM-001（7 条时间线、5 Whys、8 条行动项 AI-01..AI-08） | 已上线 |
| M04.F01.I02 | 行动项转回归用例与执行读数 | 接口 | 仅后端 | postmortem.postmortem_report：8 项中 6 项 test 类型全部转回归用例（conversion_rate 0.75、testable_conversion_rate 1.0，2 条 process 转 runbook/巡检）；6 条回归用例 RT-01..RT-06 真实执行 6/6 通过 | 已上线 |

---

## M05 runbook 与受训 owner（ch26）

| 功能 ID | 功能名称 | 说明 | 状态 |
|---|---|---|---|
| M05.F01 | Runbook、考核题与 owner 独立排障 | 7 段 runbook + 4 级升级 + 5 条排障流程 + 10 道考核题 + 3 位受训 owner | 已上线 |

### M05.F01 Runbook、考核题与 owner 独立排障

| 子项 ID | 名称 | 类型 | 交付 | 说明 | 状态 |
|---|---|---|---|---|---|
| M05.F01.I01 | Runbook 与考核题库 | 接口 | 仅后端 | runbook.RUNBOOK / EXAM_QUESTIONS：7 段 R-01..R-07（日常操作/排障/升级路径）、4 级升级 L1..L4、5 条排障流程；10 道考核题 EX-01..EX-10（通过线 8/10） | 已上线 |
| M05.F01.I02 | 受训 owner 独立排障读数 | 接口 | 仅后端 | runbook.runbook_report：OW-01（9/10、3/3 通过）、OW-02（9/10、3/3 通过）、OW-03（4/10、0/3 未通过）；independent_pass 2/3=0.666667、exam_pass_rate 0.666667、drill_pass_rate 0.666667 | 已上线 |

---

## 维护约定

- 谁改功能，谁改表，同一个 commit。
- `规划` → `开发中`：必须先有需求文档引用它。
- `开发中` → `已上线`：L5 会警告它缺设计映射与测试引用。警告不阻断，由人裁量。
- 改功能清单走 `/tree-change` 提案，由人批准；废弃只改状态，编号永不复用。
