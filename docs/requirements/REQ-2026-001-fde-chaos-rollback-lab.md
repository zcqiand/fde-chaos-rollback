# REQ-2026-001 故障注入、回滚与韧性实验台（第 22-26 章读数）

| 项 | 值 |
|---|---|
| 提出人 | xr-knowledge-suite 建仓任务书（xr-know-030） |
| 提出日期 | 2026-12-19 |
| 优先级 | P0 |
| 状态 | 已验收 |
| 关联 ADR | — |

## 1. 需求描述

在 output/fde-chaos-rollback 建教学实验台：以本地合成网关工作区（config/data/model 文件 + 8 项健康检查，无外部服务、无 Docker）为对象，逐章产出可重跑读数到 reports/ch22-ch26 与 reports/summary.json；全部数据合成、固定种子 20261219、进程级+文件系统级+资源限额级隔离；故障与回滚恢复耗时为真实墙钟计时。

### 澄清记录

| 疑问 | 澄清结论 | 澄清人 | 日期 |
|---|---|---|---|
| 无 Docker/podman/WSL 下如何做故障注入 | 本地临时工作区（tempfile）+ 本地文件操作 + 8 项健康检查检测 + backup/ 恢复，不依赖容器 | 任务书 | 2026-12-19 |
| 恢复耗时口径 | 真实墙钟计时：`time.perf_counter()` 单次实测（探测/恢复/校验或检测/应用/校验分段），报告 `timing` 声明 measured=true/deterministic=false；数值随每次重跑变动，属预期（2026-12-20 去掉确定性步骤耗时降级） | 任务书 + 2026-12-20 升级 | 2026-12-20 |
| 技术栈 | Python 3.11+（去掉 3.10 降级）+ pandas/numpy/pyarrow；报告分层均值用 pandas、parquet 往返用 pyarrow | 实现侧 | 2026-12-20 |
| 故障与事故样例真实性 | 全部合成（合成网关、合成故障清单、合成复盘样例、合成 owner），声明在 README 与模块 docstring | 任务书 | 2026-12-19 |

## 2. 验收标准

| 编号 | 场景（给定） | 操作（当） | 预期（则） |
|---|---|---|---|
| AC-1 | 5 层各 2 类故障（共 10 类） | 逐类注入→健康检查检测→恢复→校验（真实计时）并 pyarrow parquet 往返 | detected 10/10、recovered 10/10；耗时由 time.perf_counter 实测（本次 mean 0.032022s / min 0.010555s / max 0.110748s / total 0.320218s）；parquet 10 行 roundtrip_equal=true |
| AC-2 | 3 层回滚剧本 + 9 次回滚演练 | 破坏工作区后按剧本回滚并校验行数/哈希/健康（真实计时）并 pyarrow parquet 往返 | 9/9 成功（success_rate 1.0）、rpo_rows 0、data_loss_rows 0、恢复后 240 行；耗时实测（本次 mean 0.042764s / min 0.010391s / max 0.251966s / total 0.384876s）；parquet 9 行 roundtrip_equal=true |
| AC-3 | 5 档降级策略 + 熔断器 CB-01 + 300 请求（baseline 60/overload 120/recovery 120） | 无保护与有保护各跑一遍 | 过载错误率 0.733333→0.175（error_rate_reduction 0.761364）、breaker_trips 3、degraded_requests 120（过载占比 0.8）、恢复至基线 22 请求 |
| AC-4 | 6 段复盘模板 + 样例 PM-001（8 条行动项） | 生成复盘并与回归用例互检 | 6 项 test 类型全部转回归用例（conversion_rate 0.75、testable_conversion_rate 1.0）、6 条回归用例真实执行 6/6 通过 |
| AC-5 | 7 段 runbook + 10 道考核题 + 3 位受训 owner | 考核 + 独立排障演练 | independent_pass 2/3=0.666667、exam_pass_rate 0.666667、drill_pass_rate 0.666667 |

## 3. 任务拆解

| 任务 ID | 任务描述 | 类型 | 负责人 | 预估 | 状态 |
|---|---|---|---|---|---|
| T-1 | ch22 故障清单与注入演练 | 新增 | agent | — | 已完成 |
| T-2 | ch23 三层回滚剧本与演练 | 新增 | agent | — | 已完成 |
| T-3 | ch24 降级策略与熔断器模拟 | 新增 | agent | — | 已完成 |
| T-4 | ch25 复盘模板与行动项回归化 | 新增 | agent | — | 已完成 |
| T-5 | ch26 runbook 与受训 owner 考核 | 新增 | agent | — | 已完成 |

## 4. 功能影响

| 功能 ID | 功能名称 | 影响类型 | 说明 | 关联任务 |
|---|---|---|---|---|
| M01.F01.I01 | 分层故障清单 | 新增 | 5 层×10 类故障 | T-1 |
| M01.F01.I02 | 注入演练与恢复耗时读数 | 新增 | 10/10 检出恢复、真实墙钟耗时（mean≈0.032s，每次重跑变动） | T-1 |
| M02.F01.I01 | 三层回滚剧本 | 新增 | RB-DATA/RB-CONFIG/RB-MODEL | T-2 |
| M02.F01.I02 | 回滚演练成功率与数据丢失读数 | 新增 | 9/9 成功、0 行丢失、真实墙钟耗时（mean≈0.043s，每次重跑变动） | T-2 |
| M03.F01.I01 | 降级策略表与熔断器配置 | 新增 | 5 档降级 + CB-01 | T-3 |
| M03.F01.I02 | 过载错误率与恢复曲线读数 | 新增 | 0.733333→0.175 | T-3 |
| M04.F01.I01 | 复盘模板与完整样例 | 新增 | 6 段模板 + PM-001 | T-4 |
| M04.F01.I02 | 行动项转回归用例与执行读数 | 新增 | 6/6 回归用例通过 | T-4 |
| M05.F01.I01 | Runbook 与考核题库 | 新增 | 7 段 runbook + 10 题 | T-5 |
| M05.F01.I02 | 受训 owner 独立排障读数 | 新增 | 2/3 独立通过 | T-5 |

## 5. 流程影响

引用 docs/design/flow-function-map.md 的 FLOW-01 步骤 S01-S05。

## 6. 风险与回滚

| 风险 | 影响面 | 缓解 | 回滚方式 |
|---|---|---|---|
| 本地临时工作区残留或被污染 | 演练读数 | 每类故障/每次演练独立 tempfile 工作区，用完即清理；测试断言工作区完备 | git revert 到上一 tag |
| 耗时读数受机器性能影响 | 读数可复现性 | 如实使用真实墙钟计时（time.perf_counter，单次实测）并在报告 timing/time_model 声明 measured=true/deterministic=false；不写墙钟时间戳；测试只断言耗时 > 0 与计时模型字段，不断言固定时长 | 接受 ch22/ch23 耗时数值随重跑变动 |
| 升级后 ch22/ch23 报告不再逐字节一致 | 报告哈希断言 | 除耗时外读数不变；文档与 session 不再宣称报告字节一致 | 回滚到旧 tag 可恢复确定性模型 |
| 沙箱隔离在 Windows 无 rlimit | 资源限额类故障 | 以工作区 quota 标记文件 + 健康检查模拟配额耗尽，进程级+文件系统级隔离 | 降级项在 README 如实声明 |
