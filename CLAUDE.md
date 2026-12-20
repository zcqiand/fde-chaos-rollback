# CLAUDE.md — 故障注入与回滚实验台

> 书稿配套仓 + harness 门禁仓双身份。入口，不是手册。L0 门强制上限 60 行。
> 本仓为 xr-know-030《FDE实战：从脏数据、翻车事故到 AI Agent 交付》第 22-26 章案例（fde-chaos-rollback）的可运行配套工程，是书稿代码块的 **source of truth**。
> 全部工作区、故障、演练、复盘与 owner 记录均为合成数据：**合成数据，非真实客户**；不模仿真实事故或公司系统；不连接共享/生产 PG 或任何外部服务。

## 1. 项目定位

故障注入与回滚实验台（`fde-chaos-rollback`，技术栈 `python`）：分层故障注入与恢复、三层回滚剧本演练、降级策略与熔断器、事故复盘与行动项回归化、runbook 与受训 owner 考核。读数由 `python scripts/make_reports.py` 产出到 `reports/`。

## 2. 铁律

- **TDD**：每个模块先写失败测试 → 跑确认失败 → 实现 → 跑确认绿 → commit
- **版本钉死**：依赖与 `version-lock.json` 的 `version_lock` 一致；运行期依赖 pandas/numpy/pyarrow（3.11+），测试需要 pytest
- **tag 即放行**：全量回归绿后打 `v<MAJOR>.<MINOR>.<PATCH>-<YYYYMMDD>`
- **mock-friendly**：无 Key、无网、无外部服务全绿；隔离仅用进程级 + 文件系统级 + 资源限额（quota 标记），开发机无 Docker
- **真实计时**：故障与回滚恢复耗时用 `time.perf_counter()` 单次实测（报告 `timing` 声明 `clock=time.perf_counter`、`measured=true`、`deterministic=false`），报告仍不写墙钟时间戳；除 ch22/ch23 耗时外其余读数固定种子可复现
- **功能清单是锚点**：改 `docs/functions/function-tree.md` 走 `/tree-change` 提案，由人批准；
  改功能与改功能清单必须同一个 commit；废弃只改状态，编号永不复用；禁止给 skip 的测试挂功能 ID

- 禁止 Any 与 type: ignore（除非附 ADR 说明）
- 禁止在未写测试的情况下提交实现代码
- 禁止使用可变默认参数

## 3. 技术栈与版本（钉死于 version-lock.json）

Python 3.11+（3.11.7 实测）/ pandas 2.3.3 + numpy 2.4.6 + pyarrow 26.0.1 / ruff 0.15.21 / mypy(strict) 1.20.2 / pytest 9.2.0。明细见 `version-lock.json` 与 README.md 技术栈表。

门禁命令见 `.harness/stack.json`。**不要改它来让门变松。**

## 4. 验收

- 在 **suite 根目录** 跑 `python scripts/gate.py -p fde-chaos-rollback`；exit 0 才算完成
- 本地报告重跑见 README.md「快速开始」

## 5. 指向别处

- 功能清单（唯一锚点） → `docs/functions/function-tree.md`
- 章节 ↔ fn-ID → `docs/chapter-map.md`
- 需求 → `docs/requirements/`
- 流程/设计 与功能对齐 → `docs/design/`
- 决策背景 → `docs/adr/`；编码细则 → `docs/conventions/`
- 读数报告 → `reports/summary.json` 与 `reports/ch22-ch26-*.json`

## 6. 工作循环

1. 读 `.state/session.json` 恢复上下文
2. 最小改动；先红后绿
3. 跑 `python scripts/gate.py -p fde-chaos-rollback`；exit 1 回到第 2 步；exit 2 停下问人
4. 重跑 `python scripts/make_reports.py` 并确认读数符合预期（ch22/ch23 耗时为真实计时，不要求两次字节一致）
