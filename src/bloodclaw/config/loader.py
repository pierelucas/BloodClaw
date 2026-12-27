"""Typed gateway configuration.

The canonical configuration is the single source of truth. It is validated
at load time; unknown keys, invalid values, and safety errors block startup
rather than silently falling back to defaults. Environment overrides apply
only at load time and are never written back to the file. Writes are atomic
(temp file + fsync + rename) and owner-only.
"""

from __future__ import annotations

import os
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ConfigError(ValueError):
    """Configuration is invalid; startup must be blocked."""


@dataclass(frozen=True)
class StorageConfig:
    """Storage settings for the gateway."""

    data_root: Path
    database_name: str = "gateway.sqlite"


@dataclass(frozen=True)
class GatewayConfig:
    """Root configuration for the gateway."""

    storage: StorageConfig
    paused: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


_KNOWN_TOP_LEVEL = frozenset({"storage", "paused"})
_KNOWN_STORAGE = frozenset({"data_root", "database_name"})


def _check_keys(obj: dict[str, Any], allowed: frozenset[str], context: str) -> None:
    unknown = set(obj) - allowed
    if unknown:
        raise ConfigError(f"{context}: unknown_keys:{sorted(unknown)}")


def _parse_storage(raw: Any) -> StorageConfig:
    if not isinstance(raw, dict):
        raise ConfigError("storage: not_an_object")
    _check_keys(raw, _KNOWN_STORAGE, "storage")
    data_root = raw.get("data_root")
    if not isinstance(data_root, str) or not data_root:
        raise ConfigError("storage.data_root: empty_or_missing")
    database_name = raw.get("database_name", "gateway.sqlite")
    if not isinstance(database_name, str) or not database_name:
        raise ConfigError("storage.database_name: empty_or_invalid")
    return StorageConfig(
        data_root=Path(data_root),
        database_name=database_name,
    )


def load_config(path: Path, env: dict[str, str] | None = None) -> GatewayConfig:
    """Load and validate configuration. Env overrides apply at load only.

    Raises ConfigError on any validation failure (fail closed).
    """
    env = env if env is not None else dict(os.environ)
    raw: dict[str, Any] = {}
    if path.exists():
        try:
            with path.open("rb") as stream:
                raw = tomllib.load(stream)
        except (tomllib.TOMLDecodeError, OSError) as exc:
            raise ConfigError(f"<file>: unreadable:{exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("<root>: not_an_object")
    _check_keys(raw, _KNOWN_TOP_LEVEL, "<root>")

    # Environment overrides (load-time only, never written back).
    env_root = env.get("BLOODCLAW_DATA_ROOT")
    if env_root and "storage" in raw and isinstance(raw["storage"], dict):
        raw["storage"] = {**raw["storage"], "data_root": env_root}
    elif env_root:
        raw["storage"] = {"data_root": env_root}

    if "storage" not in raw:
        raise ConfigError("storage: missing")
    storage = _parse_storage(raw["storage"])

    paused = raw.get("paused", False)
    if not isinstance(paused, bool):
        raise ConfigError("paused: not_a_bool")

    return GatewayConfig(storage=storage, paused=paused)


def save_config(path: Path, config: GatewayConfig) -> None:
    """Atomically write configuration. Owner-only, temp file + rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"paused = {str(config.paused).lower()}",
        "",
        "[storage]",
        f'data_root = "{config.storage.data_root}"',
        f'database_name = "{config.storage.database_name}"',
        "",
    ]
    content = "\n".join(lines)
    fd, tmp_path = tempfile.mkstemp(
        dir=path.parent, prefix=".tmp-config-", suffix=".toml"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.rename(tmp_path, path)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
