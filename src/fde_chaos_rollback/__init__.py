"""fde-chaos-rollback：故障注入、回滚演练、降级熔断、事故复盘与 runbook（第 22-26 章）。

合成数据声明：本仓的实验工作区、合成网关服务、故障清单、演练、复盘样例与受训 owner 记录
全部为合成数据，非真实客户、非真实事故、非真实公司系统；无 Docker、无外部服务，固定种子可重跑；
故障/回滚恢复耗时为真实墙钟计时（time.perf_counter，单次实测，非确定性）。
"""

from __future__ import annotations

__version__ = "0.2.0"
