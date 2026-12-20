# 章节 ↔ fn-ID 分组（fde-chaos-rollback）

> 供书侧 knowledge-planner 的 L3 分章对账参考；分章决定权在书侧。
> 本仓服务第 22-26 章（xr-know-030）。

| 章 | 主题 | 建议 fn-ID | 读数报告 | 读数类型 |
|---|---|---|---|---|
| ch22 | 故障注入 | M01.F01.I01, M01.F01.I02 | reports/ch22-fault-catalog.json | 分层故障清单（5 层×10 类）+ 注入演练真实墙钟耗时（detected 10/10、recovered 10/10；实测 mean 0.032022s / max 0.110748s，每次重跑变动）+ 10 行 parquet 往返 |
| ch23 | 回滚演练 | M02.F01.I01, M02.F01.I02 | reports/ch23-rollback.json | 3 层回滚剧本（RB-DATA/RB-CONFIG/RB-MODEL）+ 9 次回滚演练（success_rate 1.0、rpo_rows 0、data_loss_rows 0；真实墙钟实测 mean 0.042764s / max 0.251966s，每次重跑变动）+ 9 行 parquet 往返 |
| ch24 | 降级与熔断 | M03.F01.I01, M03.F01.I02 | reports/ch24-resilience.json | 5 档降级策略与熔断器 CB-01 配置 + 300 请求过载错误率对照（无保护 0.733333→有保护 0.175、降幅 0.761364、breaker_trips 3、degraded_requests 120、恢复至基线 22 请求、15 窗曲线） |
| ch25 | 事故复盘 | M04.F01.I01, M04.F01.I02 | reports/ch25-postmortem.json | 6 段复盘模板与样例 PM-001（7 条时间线、5 Whys、8 条行动项）+ 行动项转回归用例（6/8=0.75，可测项 1.0，6/6 回归用例真实执行通过） |
| ch26 | runbook 与受训 owner | M05.F01.I01, M05.F01.I02 | reports/ch26-runbook.json | 7 段 runbook（日常/排障/升级 4 级 + 5 条排障流程）与 10 道考核题 + 3 位受训 owner 独立排障（independent_pass 2/3=0.666667、exam_pass_rate 0.666667、drill_pass_rate 0.666667） |

## 汇总入口（第 27-28 章联合调用）

- 每仓统一提供 `reports/summary.json`（schema=1, repo, chapters[].report, chapters[].headline）。
- 重跑：`python scripts/make_reports.py`（无墙钟时间戳；ch22/ch23 恢复耗时为真实墙钟计时 `time.perf_counter`，重跑数值会变，其余读数固定种子可复现）。
- 现场注入演练脚本：`python scripts/run_fault_drill.py`（对本地临时工作区真实执行注入→检测→恢复→校验，不依赖 Docker/外部服务）。
