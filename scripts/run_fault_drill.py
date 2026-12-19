#!/usr/bin/env python3
"""故障注入执行脚本（ch22）：对本地临时工作区逐条执行 注入->检测->恢复->校验。

用法：python scripts/run_fault_drill.py [--workspace <目录>]
不带 --workspace 时使用系统临时目录（用完自动清理），不连接任何外部服务。
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fde_chaos_rollback import faults  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="执行 ch22 分层故障注入演练")
    parser.add_argument("--workspace", default=None, help="工作区目录（默认系统临时目录）")
    args = parser.parse_args()
    if args.workspace:
        base = Path(args.workspace)
        base.mkdir(parents=True, exist_ok=True)
        all_ok = True
        for spec in faults.FAULT_CATALOG:
            row = faults.run_drill(spec)
            ok = row["detected"] is True and row["recovered"] is True
            all_ok = all_ok and ok
            print(
                f"{row['fault_id']} [{row['layer']}] {row['title']} "
                f"detected={row['detected']} recovered={row['recovered']} "
                f"recovery_time_s={row['recovery_time_s']}"
            )
        return 0 if all_ok else 1
    with tempfile.TemporaryDirectory() as tmp:
        all_ok = True
        for spec in faults.FAULT_CATALOG:
            row = faults.run_drill(spec)
            ok = row["detected"] is True and row["recovered"] is True
            all_ok = all_ok and ok
            print(
                f"{row['fault_id']} [{row['layer']}] {row['title']} "
                f"detected={row['detected']} recovered={row['recovered']} "
                f"recovery_time_s={row['recovery_time_s']}"
            )
        print(f"workspace={tmp}")
        return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
