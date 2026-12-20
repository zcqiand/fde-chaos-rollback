# 故障注入与回滚实验台（fde-chaos-rollback）

**合成数据声明：本仓的实验工作区、合成网关服务、故障清单、回滚演练、降级熔断请求序列、复盘样例与受训 owner 记录全部为合成数据，非真实客户、非真实事故、非真实公司系统；无外部服务、无共享/生产数据库、无 Docker。故障与回滚恢复耗时为真实墙钟计时（`time.perf_counter()` 单次实测），报告 `timing` 声明 `measured=true / deterministic=false`，每次重跑数值会变。**

本仓是 xr-know-030《FDE实战：从脏数据、翻车事故到 AI Agent 交付》第 22-26 章的教学实验台与唯一实测数字来源：固定种子 20261219、无 Docker、无外网、无 API key 可重跑，每章读数写到 `reports/`；ch22/ch23 恢复耗时为真实墙钟计时，其余读数固定种子可复现。

## 快速开始

要求：Python 3.11+（3.11.7 实测）、无外网、无 API key。运行期依赖 pandas==2.3.3、numpy==2.4.6、pyarrow==26.0.1，测试需要 pytest==9.2.0。开发机无 Docker/podman/WSL，隔离采用进程级 + 文件系统级 + 资源限额。

```bash
# 在仓根（output/fde-chaos-rollback）执行
python -m pip install -r requirements.txt   # 运行期 pandas/numpy/pyarrow + 测试 pytest==9.2.0
python -m pytest -q                         # 全量测试（22 条，强制 Python 3.11 可经 scripts/run_pytest.py）
python scripts/make_reports.py              # 重跑 ch22-ch26 读数到 reports/ 与 reports/summary.json
# 可选：现场跑一遍故障注入→检测→恢复→校验（本地临时工作区，用完即清理）
python scripts/run_fault_drill.py
```

```bash
# 在 suite 根（xr-code-suite）执行门禁
python scripts/gate.py -p fde-chaos-rollback   # exit 0 为全绿
```

沙箱与隔离说明：本机无 Docker/podman/WSL，故采用进程级（独立 tempfile 工作区、每类故障/每次演练独立副本）+ 文件系统级（config/data/model/run/backup 文件与 sha256/行数校验）+ 资源限额级（quota 标记与健康检查模拟配额耗尽）；不连接共享 PG 或生产 PG，默认离线可跑。

## 逐章读数清单（reports/）

| 章 | 主题 | 读数类型（书侧引用口径） | 报告文件 |
|---|---|---|---|
| ch22 | 故障注入 | 5 层×10 类故障清单（runtime/filesystem/data/config/model 各 2 类）+ 注入演练真实墙钟耗时（detected 10/10、recovered 10/10；本报告实测 mean 0.032022s、min 0.010555s、max 0.110748s、total 0.320218s，每次重跑变动）+ 10 行 parquet 往返 | reports/ch22-fault-catalog.json |
| ch23 | 回滚演练 | 3 本回滚剧本 RB-DATA/RB-CONFIG/RB-MODEL + 9 次演练全部成功（success_rate 1.0、rpo_rows 0、data_loss_rows 0、恢复后 240 行；真实墙钟实测 mean 0.042764s、min 0.010391s、max 0.251966s、total 0.384876s，分层均值 data 0.106441s / config 0.010986s / model 0.010864s，每次重跑变动）+ 9 行 parquet 往返 | reports/ch23-rollback.json |
| ch24 | 降级与熔断 | 5 档降级策略 DG-01..DG-05 + 熔断器 CB-01 配置 + 300 请求有/无保护对照（过载错误率 0.733333→0.175，error_rate_reduction 0.761364；breaker_trips 3、half_open_probes 15、degraded_requests 120、过载占比 0.8、strategies_used DG-01/DG-03、recovery_requests_to_baseline 22、15 窗曲线） | reports/ch24-resilience.json |
| ch25 | 事故复盘 | 6 段复盘模板 + 完整合成样例 PM-001（7 条时间线、5 Whys、8 条行动项 AI-01..AI-08）+ 行动项转回归用例（8 项中 6 项 test 类型全部转化，conversion_rate 0.75、testable_conversion_rate 1.0，2 条 process 转 runbook/巡检）+ 6 条回归用例 RT-01..RT-06 真实执行 6/6 通过 | reports/ch25-postmortem.json |
| ch26 | runbook 与受训 owner | 7 段 runbook R-01..R-07（日常操作/排障/升级路径）+ 4 级升级 L1..L4 + 5 条排障流程 + 10 道考核题 EX-01..EX-10（通过线 8/10）+ 3 位受训 owner 独立排障（OW-01 9/10+3/3 通过、OW-02 9/10+3/3 通过、OW-03 4/10+0/3 未通过；independent_pass 2/3=0.666667、exam_pass_rate 0.666667、drill_pass_rate 0.666667） | reports/ch26-runbook.json |
| 汇总 | 第 27-28 章联合调用入口 | 各章 headline 指标索引 | reports/summary.json |

每份报告字段含义见生成源码与测试断言；`reports/summary.json` 采用四仓统一 schema。

## 功能特性

- 工作区 `workspace.py`：初始化合成网关工作区（`config/service.json`、`data/orders.jsonl` 240 行、`data/snapshot.json`、`models/registry.json` + 产物、`run/*` 运行标记、`backup/` 备份），8 项健康检查（config_readable/config_valid/key_present/quota_available/no_stale_lock/model_registry_ok/data_integrity/no_crash_marker）。
- ch22：5 层×2=10 类故障（FI-01..FI-10），每类在独立临时工作区真实执行注入→健康检查检测→恢复→校验，恢复耗时由 `time.perf_counter()` 真实计时（探测/恢复/校验分段）；结果经 pyarrow 写读 parquet 往返校验（10 行）；分层均值用 pandas 聚合。
- ch23：数据/配置/模型 3 层回滚剧本与 9 次演练（含数据多写一行、产物被篡改等破坏），全部恢复并校验 240 行、快照哈希、健康状态，RPO/数据丢失为 0；耗时由 `time.perf_counter()` 真实计时（检测/应用/校验分段）；结果 parquet 往返 9 行；分层均值用 pandas 聚合。
- ch24：确定性请求序列 300 条（baseline 60 / overload 120 / recovery 120，失败率 0.04/0.75/0.05），熔断器状态机按请求序号计数（closed→open→half_open→closed/open），有保护侧叠加 5 档降级策略与降级回退路径。
- ch25：6 段复盘模板（摘要/影响/时间线/根因 5 Whys/改进项/经验教训）+ 合成样例 PM-001 + 8 条行动项转 6 条真实可执行回归用例并执行校验；process 类 2 条转 runbook/巡检。
- ch26：7 段 runbook、4 级升级路径、5 条排障流程、10 道考核题（通过线 8/10）、3 位合成受训 owner 的考核与 3 道独立排障演练（HD-01..HD-03 对应 FI-05/FI-09/FI-10）。

## 技术栈

| 技术 | 版本 | 说明 |
|---|---|---|
| Python | >=3.11（3.11.7 实测） | 已去掉 3.10 降级；测试经 scripts/run_pytest.py 固定用 3.11 |
| 运行期依赖 | pandas==2.3.3 / numpy==2.4.6 / pyarrow==26.0.1 | 报告分层均值与汇总用 pandas，结果 parquet 往返用 pyarrow；工作区操作仍用标准库 |
| pytest | 9.2.0 | 测试 + trace 标记采集（requirements.txt 与 version-lock.json 钉版本） |
| ruff / mypy | 0.15.21 / 1.20.2 | suite 门禁 L1/L2/L3（见 .harness/stack.json） |

> 依赖版本与 `version-lock.json` 的 `version_lock` 一致，不引入 lock 外的库。

## 配套书籍及章节映射

| 章 | 主题 | 对应源文件 | 读数报告 |
|---|---|---|---|
| ch22 | 故障注入 | src/fde_chaos_rollback/faults.py, tabular.py | reports/ch22-fault-catalog.json |
| ch23 | 回滚演练 | src/fde_chaos_rollback/rollback.py, tabular.py | reports/ch23-rollback.json |
| ch24 | 降级与熔断 | src/fde_chaos_rollback/resilience.py | reports/ch24-resilience.json |
| ch25 | 事故复盘 | src/fde_chaos_rollback/postmortem.py | reports/ch25-postmortem.json |
| ch26 | runbook 与受训 owner | src/fde_chaos_rollback/runbook.py | reports/ch26-runbook.json |

建议的「章节 ↔ fn-ID」分组见 [docs/chapter-map.md](docs/chapter-map.md)。

## 快速链接

- [CLAUDE.md](CLAUDE.md) — 开发约定与编码规范
- [功能清单](docs/functions/function-tree.md) — 功能名称、ID 与状态
- [章节映射](docs/chapter-map.md) — 章节 ↔ fn-ID ↔ 读数报告
- [需求文档](docs/requirements/REQ-2026-001-fde-chaos-rollback-lab.md)
- [设计对齐](docs/design/design-function-map.md) / [流程对齐](docs/design/flow-function-map.md)
- [读数汇总](reports/summary.json)
