#!/usr/bin/env python3
"""一键重跑全部章节读数报告：python scripts/make_reports.py"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fde_chaos_rollback import reports  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(reports.main())
