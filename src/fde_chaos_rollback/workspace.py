"""合成实验工作区上的本地网关服务（仅本地文件/配置/数据/模型，不涉及外部服务）。"""

from __future__ import annotations

import hashlib
import json
import random
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from .constants import SEED

ORDER_ROWS: Final[int] = 240

CONFIG_REL: Final[str] = "config/service.json"
DATA_REL: Final[str] = "data/orders.jsonl"
SNAPSHOT_REL: Final[str] = "data/snapshot.json"
MODEL_REL: Final[str] = "models/registry.json"
MODEL_ARTIFACT_REL: Final[str] = "models/artifacts/m-2.1.0.bin"
LOCK_REL: Final[str] = "run/worker.lock"
QUOTA_REL: Final[str] = "run/quota.flag"
CRASH_REL: Final[str] = "run/crash.flag"
INFLIGHT_REL: Final[str] = "run/inflight.json"
REPLAYED_REL: Final[str] = "run/replayed.log"
BACKUP_DIR: Final[str] = "backup"

MODEL_VERSION: Final[str] = "m-2.1.0"
DEGRADE_MODES: Final[tuple[str, ...]] = ("normal", "light", "fallback", "readonly")
REQUIRED_CONFIG_KEYS: Final[tuple[str, ...]] = (
    "service",
    "model_version",
    "timeout_ms",
    "degrade_mode",
    "breaker",
    "api_key_ref",
    "max_rows",
)
SYNTHETIC_KEY_PREFIX: Final[str] = "SYNTHETIC-KEY"

DEFAULT_CONFIG: Final[dict[str, object]] = {
    "service": "synthetic-gateway",
    "model_version": MODEL_VERSION,
    "timeout_ms": 800,
    "degrade_mode": "normal",
    "breaker": {
        "breaker_id": "CB-01",
        "failure_rate_threshold": 0.5,
        "min_requests": 20,
        "cooldown_requests": 40,
        "half_open_probes": 5,
        "half_open_failure_threshold": 0.4,
    },
    "api_key_ref": "SYNTHETIC-KEY-REF",
    "max_rows": ORDER_ROWS,
}

BACKUP_PATHS: Final[tuple[str, ...]] = (
    CONFIG_REL,
    DATA_REL,
    SNAPSHOT_REL,
    MODEL_REL,
    MODEL_ARTIFACT_REL,
)

CHECK_ORDER: Final[tuple[str, ...]] = (
    "config_readable",
    "config_valid",
    "key_present",
    "quota_available",
    "no_stale_lock",
    "model_registry_ok",
    "data_integrity",
    "no_crash_marker",
)


class StateError(RuntimeError):
    """工作区状态不合法（fail-fast，禁止默认值兜底）。"""


@dataclass(frozen=True)
class HealthReport:
    healthy: bool
    failed_checks: tuple[str, ...]
    checks: dict[str, bool]


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _orders_payload(rows: int = ORDER_ROWS) -> str:
    rng = random.Random(SEED + 11)
    lines: list[str] = []
    for index in range(1, rows + 1):
        amount = rng.randint(1000, 90000)
        status = "paid" if rng.random() < 0.7 else "refunded"
        lines.append(
            json.dumps(
                {
                    "order_id": f"ORD-{index:04d}",
                    "amount_cents": amount,
                    "status": status,
                    "model_version": MODEL_VERSION,
                },
                ensure_ascii=False,
            )
        )
    return "\n".join(lines) + "\n"


def _artifact_bytes() -> bytes:
    return f"synthetic-model-artifact-{MODEL_VERSION}".encode()


def default_model_registry() -> dict[str, object]:
    return {
        "models": [
            {
                "name": "gateway-model",
                "version": MODEL_VERSION,
                "artifact": MODEL_ARTIFACT_REL,
                "sha256": sha256_bytes(_artifact_bytes()),
            }
        ],
        "active": MODEL_VERSION,
    }


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def init_workspace(ws: Path) -> None:
    """初始化合成网关工作区（配置/数据/快照/模型/运行目录）。"""
    ws.mkdir(parents=True, exist_ok=True)
    _write_text(ws / CONFIG_REL, json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2) + "\n")
    orders = _orders_payload()
    _write_text(ws / DATA_REL, orders)
    _write_text(
        ws / SNAPSHOT_REL,
        json.dumps(
            {"rows": ORDER_ROWS, "sha256": sha256_text(orders)}, ensure_ascii=False, indent=2
        )
        + "\n",
    )
    _write_text(
        ws / MODEL_REL, json.dumps(default_model_registry(), ensure_ascii=False, indent=2) + "\n"
    )
    artifact = ws / MODEL_ARTIFACT_REL
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_bytes(_artifact_bytes())


def create_backup(ws: Path) -> None:
    """把配置/数据/模型文件备份到工作区 backup/ 目录（回滚剧本的恢复源）。"""
    backup = ws / BACKUP_DIR
    if backup.exists():
        shutil.rmtree(backup)
    manifest: dict[str, str] = {}
    for rel in BACKUP_PATHS:
        src = ws / rel
        if not src.exists():
            raise StateError(f"备份源缺失: {rel}")
        dst = backup / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        manifest[rel] = sha256_bytes(src.read_bytes())
    _write_text(
        backup / "manifest.json",
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
    )


def _restore_rel(ws: Path, rel: str) -> None:
    src = ws / BACKUP_DIR / rel
    if not src.exists():
        raise StateError(f"备份缺失: {rel}")
    dst = ws / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def restore_config(ws: Path) -> None:
    """配置层回滚：从备份恢复 config/service.json。"""
    _restore_rel(ws, CONFIG_REL)


def restore_data(ws: Path) -> None:
    """数据层回滚：从备份恢复 orders.jsonl 与 snapshot.json。"""
    _restore_rel(ws, DATA_REL)
    _restore_rel(ws, SNAPSHOT_REL)


def restore_model(ws: Path) -> None:
    """模型层回滚：从备份恢复模型注册表与产物文件。"""
    _restore_rel(ws, MODEL_REL)
    _restore_rel(ws, MODEL_ARTIFACT_REL)


def count_rows(ws: Path) -> int:
    """统计数据文件非空行数（文件缺失返回 -1）。"""
    path = ws / DATA_REL
    if not path.exists():
        return -1
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def _num(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return float(value)
    if isinstance(value, float):
        return value
    return None


def _int_value(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


class GatewayService:
    """合成网关服务：健康检查覆盖配置/密钥/配额/锁/模型/数据/进程标记 8 项。"""

    def __init__(self, ws: Path) -> None:
        self.ws = ws

    def config(self) -> dict[str, object]:
        path = self.ws / CONFIG_REL
        if not path.exists():
            raise StateError("配置文件缺失")
        raw: object = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise StateError("配置顶层必须是对象")
        return raw

    def _check_config_readable(self) -> bool:
        try:
            cfg = self.config()
        except (StateError, ValueError):
            return False
        return all(key in cfg for key in REQUIRED_CONFIG_KEYS)

    def _check_config_valid(self) -> bool:
        try:
            cfg = self.config()
        except (StateError, ValueError):
            return False
        timeout = _int_value(cfg.get("timeout_ms"))
        if timeout is None or timeout <= 0:
            return False
        mode = cfg.get("degrade_mode")
        if not isinstance(mode, str) or mode not in DEGRADE_MODES:
            return False
        max_rows = _int_value(cfg.get("max_rows"))
        if max_rows is None or max_rows < ORDER_ROWS:
            return False
        breaker = cfg.get("breaker")
        if not isinstance(breaker, dict):
            return False
        threshold = _num(breaker.get("failure_rate_threshold"))
        if threshold is None or not 0 < threshold <= 1:
            return False
        min_requests = _int_value(breaker.get("min_requests"))
        if min_requests is None or min_requests < 1:
            return False
        cooldown = _int_value(breaker.get("cooldown_requests"))
        if cooldown is None or cooldown < 1:
            return False
        probes = _int_value(breaker.get("half_open_probes"))
        if probes is None or probes < 1:
            return False
        half_open_threshold = _num(breaker.get("half_open_failure_threshold"))
        return half_open_threshold is not None and 0 < half_open_threshold <= 1

    def _check_key_present(self) -> bool:
        try:
            cfg = self.config()
        except (StateError, ValueError):
            return False
        key_ref = cfg.get("api_key_ref")
        return (
            isinstance(key_ref, str)
            and key_ref.startswith(SYNTHETIC_KEY_PREFIX)
            and len(key_ref) > len(SYNTHETIC_KEY_PREFIX)
        )

    def _check_quota_available(self) -> bool:
        return not (self.ws / QUOTA_REL).exists()

    def _check_no_stale_lock(self) -> bool:
        return not (self.ws / LOCK_REL).exists()

    def _check_model_registry_ok(self) -> bool:
        try:
            cfg = self.config()
            registry_raw: object = json.loads((self.ws / MODEL_REL).read_text(encoding="utf-8"))
        except (StateError, OSError, ValueError):
            return False
        if not isinstance(registry_raw, dict):
            return False
        active = registry_raw.get("active")
        models = registry_raw.get("models")
        if not isinstance(active, str) or not isinstance(models, list):
            return False
        if active != cfg.get("model_version"):
            return False
        for entry in models:
            if not isinstance(entry, dict):
                continue
            if entry.get("version") != active:
                continue
            artifact_rel = entry.get("artifact")
            expected_sha = entry.get("sha256")
            if not isinstance(artifact_rel, str) or not isinstance(expected_sha, str):
                return False
            artifact = self.ws / artifact_rel
            if not artifact.exists():
                return False
            return sha256_bytes(artifact.read_bytes()) == expected_sha
        return False

    def _check_data_integrity(self) -> bool:
        try:
            snapshot_raw: object = json.loads((self.ws / SNAPSHOT_REL).read_text(encoding="utf-8"))
            orders_text = (self.ws / DATA_REL).read_text(encoding="utf-8")
        except (OSError, ValueError):
            return False
        if not isinstance(snapshot_raw, dict):
            return False
        rows = _int_value(snapshot_raw.get("rows"))
        expected_sha = snapshot_raw.get("sha256")
        if rows is None or not isinstance(expected_sha, str):
            return False
        actual_rows = sum(1 for line in orders_text.splitlines() if line.strip())
        if actual_rows != rows:
            return False
        return sha256_text(orders_text) == expected_sha

    def _check_no_crash_marker(self) -> bool:
        if (self.ws / CRASH_REL).exists():
            return False
        inflight = self.ws / INFLIGHT_REL
        return not (inflight.exists() and inflight.read_text(encoding="utf-8").strip())

    def health(self) -> HealthReport:
        checks = {
            "config_readable": self._check_config_readable(),
            "config_valid": self._check_config_valid(),
            "key_present": self._check_key_present(),
            "quota_available": self._check_quota_available(),
            "no_stale_lock": self._check_no_stale_lock(),
            "model_registry_ok": self._check_model_registry_ok(),
            "data_integrity": self._check_data_integrity(),
            "no_crash_marker": self._check_no_crash_marker(),
        }
        failed = tuple(name for name in CHECK_ORDER if not checks[name])
        return HealthReport(healthy=not failed, failed_checks=failed, checks=checks)
