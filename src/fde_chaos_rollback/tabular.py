"""pandas / pyarrow 表格处理与 Parquet 读写回环校验。"""

from __future__ import annotations

import hashlib
import io
from collections.abc import Mapping, Sequence
from typing import Final, Literal

import pandas as pd

ENGINE: Final[Literal["pyarrow"]] = "pyarrow"
FORMAT: Final[str] = "parquet"


def rows_frame(
    rows: Sequence[Mapping[str, object]],
    columns: Sequence[str],
) -> pd.DataFrame:
    """把行字典列表转成 pandas DataFrame（按指定列顺序）。"""
    cols = list(columns)
    data = [{col: row.get(col) for col in cols} for row in rows]
    return pd.DataFrame(data, columns=cols)


def parquet_roundtrip(
    rows: Sequence[Mapping[str, object]],
    columns: Sequence[str],
) -> dict[str, object]:
    """把行写入 pyarrow Parquet 再读回，返回行数/列/一致性/规范化 sha256。"""
    frame = rows_frame(rows, columns)
    buffer = io.BytesIO()
    frame.to_parquet(buffer, engine=ENGINE, index=False)
    buffer.seek(0)
    loaded = pd.read_parquet(buffer, engine=ENGINE)
    before_csv = frame.to_csv(index=False, lineterminator="\n")
    after_csv = loaded.to_csv(index=False, lineterminator="\n")
    return {
        "engine": ENGINE,
        "format": FORMAT,
        "rows": int(loaded.shape[0]),
        "columns": list(columns),
        "roundtrip_equal": before_csv == after_csv,
        "sha256": hashlib.sha256(after_csv.encode("utf-8")).hexdigest(),
    }
