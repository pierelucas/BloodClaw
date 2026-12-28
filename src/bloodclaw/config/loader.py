"""Typed gateway configuration.

The canonical configuration is the single source of truth. It is validated
at load time; unknown keys, invalid values, and safety errors block startup
rather than silently falling back to defaults. Environment overrides apply
only at load time and are never written back to the file. Writes are atomic
(temp file + fsync + replace + directory fsync) and owner-only.
"""

from __future__ import annotations

import hashlib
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
    paused_legacy: bool | None = None
    extra: dict[str, Any] = field(default_factory=dict)


_KNOWN_TOP_LEVEL = frozenset({"storage", "paused"})
_KNOWN_STORAGE = frozenset({"data_root", "database_name"})


def _check_keys(obj: dict[str, Any], allowed: frozenset[str], context: str) -> None:
    unknown = set(obj) - allowed
    if unknown:
        raise ConfigError(f"{context}: unknown_keys:{sorted(unknown)}")


def _validate_unicode(value: str) -> None:
    if any(0xD800 <= ord(character) <= 0xDFFF for character in value):
        raise ConfigError("config:string_encoding")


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
    _validate_unicode(data_root)
    _validate_unicode(database_name)
    return StorageConfig(
        data_root=Path(data_root),
        database_name=database_name,
    )


def _parse_config(raw: dict[str, Any], env: dict[str, str]) -> GatewayConfig:
    """Validate one raw document and apply load-time-only overrides."""
    if not isinstance(raw, dict):
        raise ConfigError("<root>: not_an_object")
    _check_keys(raw, _KNOWN_TOP_LEVEL, "<root>")
    raw = dict(raw)

    env_root = env.get("BLOODCLAW_DATA_ROOT")
    if env_root and "storage" in raw and isinstance(raw["storage"], dict):
        raw["storage"] = {**raw["storage"], "data_root": env_root}
    elif env_root:
        raw["storage"] = {"data_root": env_root}

    if "storage" not in raw:
        raise ConfigError("storage: missing")
    storage = _parse_storage(raw["storage"])

    paused_legacy = raw.get("paused") if "paused" in raw else None
    if paused_legacy is not None and not isinstance(paused_legacy, bool):
        raise ConfigError("paused: not_a_bool")
    return GatewayConfig(storage=storage, paused_legacy=paused_legacy)


def _load_bytes(content: bytes) -> dict[str, Any]:
    try:
        raw = tomllib.loads(content.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ConfigError(f"<file>: unreadable:{exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("<root>: not_an_object")
    return raw


def load_config(path: Path, env: dict[str, str] | None = None) -> GatewayConfig:
    """Load and validate configuration. Env overrides apply at load only.

    Raises ConfigError on any validation failure (fail closed).
    """
    env = env if env is not None else dict(os.environ)
    try:
        content = path.read_bytes() if path.exists() else b""
    except OSError as exc:
        raise ConfigError(f"<file>: unreadable:{exc}") from exc
    raw = _load_bytes(content) if content else {}
    return _parse_config(raw, env)


def _toml_string(value: str) -> str:
    """Encode one TOML basic string without changing its value."""
    _validate_unicode(value)
    escapes = {
        '"': '\\"',
        "\\": "\\\\",
        "\b": "\\b",
        "\t": "\\t",
        "\n": "\\n",
        "\f": "\\f",
        "\r": "\\r",
    }
    encoded = ['"']
    for character in value:
        codepoint = ord(character)
        if character in escapes:
            encoded.append(escapes[character])
        elif codepoint <= 0x1F or 0x7F <= codepoint <= 0x9F:
            encoded.append(f"\\u{codepoint:04X}")
        else:
            encoded.append(character)
    encoded.append('"')
    return "".join(encoded)


def render_config(config: GatewayConfig) -> bytes:
    """Return the canonical cleaned configuration bytes, without legacy pause."""
    lines = [
        "[storage]",
        f"data_root = {_toml_string(str(config.storage.data_root))}",
        f"database_name = {_toml_string(config.storage.database_name)}",
        "",
    ]
    return "\n".join(lines).encode("utf-8")


def prepare_config_cleanup(path: Path) -> tuple[bytes, bytes, GatewayConfig]:
    """Read once and return original bytes, cleaned bytes, and disk config.

    No environment override is accepted here: cleanup must never publish a
    load-time data-root override into the canonical file.
    """
    original = path.read_bytes()
    config = _parse_config(_load_bytes(original), {})
    if config.paused_legacy is None:
        raise ConfigError("legacy_pause_conflict")
    return original, render_config(config), config


def _verify_digest(path: Path, expected_sha256: str) -> None:
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected_sha256:
        raise ConfigError("legacy_pause_conflict")


def write_config_bytes(
    path: Path,
    content: bytes,
    *,
    expected_sha256: str | None = None,
) -> None:
    """Atomically replace config bytes and fsync file and parent directory."""
    if expected_sha256 is not None:
        _verify_digest(path, expected_sha256)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        dir=path.parent, prefix=".tmp-config-", suffix=".toml"
    )
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if expected_sha256 is not None:
            _verify_digest(path, expected_sha256)
        os.replace(tmp_path, path)
        dir_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def save_config(path: Path, config: GatewayConfig) -> None:
    """Atomically write canonical configuration without the legacy pause key."""
    write_config_bytes(path, render_config(config))
