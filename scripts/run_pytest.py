#!/usr/bin/env python3
"""gate 的 L4 / trace_cmd 入口：强制用 Python >=3.11 运行 pytest。

开发机默认 python 可能是 3.10；本仓 requires-python >=3.11。
解析顺序：FDE_PYTHON 环境变量 -> Windows py -3.11 启动器 -> PATH python3.11
-> 当前解释器（若 >=3.11）-> PATH python（若 >=3.11）。
找不到 Python >=3.11 时 exit 2（环境问题，不是测试失败）。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIN_VERSION = (3, 11)
_PROBE = "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"


def _candidates() -> list[list[str]]:
    out: list[list[str]] = []
    override = os.environ.get("FDE_PYTHON", "")
    if override:
        out.append([override])
    if os.name == "nt" and shutil.which("py"):
        out.append(["py", "-3.11"])
    found_311 = shutil.which("python3.11")
    if found_311:
        out.append([found_311])
    if sys.version_info >= MIN_VERSION:
        out.append([sys.executable])
    found_py = shutil.which("python")
    if found_py:
        out.append([found_py])
    unique: list[list[str]] = []
    for cand in out:
        if cand not in unique:
            unique.append(cand)
    return unique


def _pick_interpreter() -> list[str] | None:
    for cand in _candidates():
        try:
            probe = subprocess.run(
                [*cand, "-c", _PROBE],
                capture_output=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if probe.returncode == 0:
            return cand
    return None


def main() -> int:
    interpreter = _pick_interpreter()
    if interpreter is None:
        print(
            "未找到 Python 3.11+ 解释器（可用 FDE_PYTHON 指定路径）；"
            "本仓 requires-python >=3.11。",
            file=sys.stderr,
        )
        return 2
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    completed = subprocess.run(
        [*interpreter, "-m", "pytest", *sys.argv[1:]],
        cwd=str(ROOT),
        env=env,
        check=False,
    )
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
