"""Gateway-interne Auflösung für geschützte Dateien und optional Bitwarden."""

import asyncio
import json
import os
import re
import stat
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from uuid import UUID


class SecretError(RuntimeError):
    """Stabiler Fehlercode ohne Ausgabe des Backends."""


@dataclass(frozen=True, repr=False)
class Binding:
    backend: Literal["native", "bitwarden"]
    key: str
    consumer: str
    purpose: str
    target: str
    revision: int


def _check_path(path: Path, *, executable: bool = False) -> None:
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise SecretError("unsafe_path")
    for parent in path.parents:
        info = parent.stat()
        if info.st_uid not in (0, os.geteuid()) or info.st_mode & 0o022:
            if info.st_uid == 0 and info.st_mode & stat.S_ISVTX:
                continue
            raise SecretError("unsafe_parent")
    info = path.lstat()
    if executable:
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid not in (0, os.geteuid())
            or info.st_mode & 0o6022
            or not os.access(path, os.X_OK)
        ):
            raise SecretError("unsafe_executable")
    elif (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.geteuid()
        or info.st_mode & 0o077
    ):
        raise SecretError("unsafe_directory")


def _read_file(root: Path, key: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}", key):
        raise SecretError("invalid_key")
    _check_path(root)
    directory = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(key, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or info.st_uid != os.geteuid()
                or info.st_mode & 0o077
            ):
                raise SecretError("unsafe_file")
            return stream.read(65537).decode().removesuffix("\n")
    finally:
        os.close(directory)


@dataclass(frozen=True)
class BitwardenCLI:
    binary: Path
    profile: Path
    session: Callable[[], str | None] = field(repr=False)
    timeout: float = 15

    async def _run(self, *args: str) -> bytes:
        await asyncio.to_thread(_check_path, self.binary, executable=True)
        await asyncio.to_thread(_check_path, self.profile)
        session = self.session()
        if not session:
            raise SecretError("vault_locked")
        proc = await asyncio.create_subprocess_exec(
            str(self.binary),
            *args,
            "--nointeraction",
            cwd=self.profile,
            env={
                "PATH": "/usr/bin:/bin",
                "HOME": str(self.profile),
                "BITWARDENCLI_APPDATA_DIR": str(self.profile),
                "BW_SESSION": session,
            },
            stdin=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            limit=65536,
        )
        try:
            if proc.stdout is None:
                raise SecretError("missing_pipe")
            data = bytearray()
            while chunk := await proc.stdout.read(8192):
                data.extend(chunk)
                if len(data) > 262144:
                    raise SecretError("response_too_large")
            if await proc.wait() != 0:
                raise SecretError("vault_unavailable")
            return bytes(data)
        finally:
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass  # Prozess hat sich zwischen Statusprüfung und Kill beendet.
                if proc.stdout is not None:
                    while await proc.stdout.read(8192):
                        continue
                await proc.wait()

    async def read(self, key: str) -> str:
        if str(UUID(key)) != key:
            raise SecretError("invalid_item")
        async with asyncio.timeout(self.timeout):
            await self._run("sync")
            item = json.loads(await self._run("get", "item", key))
        if (
            not isinstance(item, dict)
            or item.get("id") != key
            or item.get("type") != 1
            or item.get("deletedDate")
            or item.get("reprompt", 0) != 0
        ):
            raise SecretError("invalid_item")
        login = item.get("login")
        if not isinstance(login, dict) or not isinstance(login.get("password"), str):
            raise SecretError("missing_field")
        return str(login["password"])


@dataclass(frozen=True)
class SecretManager:
    native_root: Path
    authorize: Callable[[str], Binding | None] = field(repr=False)
    bitwarden: BitwardenCLI | None = None

    async def resolve(
        self, handle: str, *, consumer: str, purpose: str, target: str
    ) -> str:
        """authorize liefert die aktuell freigegebene Bindung im aktiven Owner-Scope."""
        binding = self.authorize(handle)
        if (
            not binding
            or not all((consumer, purpose, target))
            or (binding.consumer, binding.purpose, binding.target)
            != (consumer, purpose, target)
        ):
            raise SecretError("access_denied")
        try:
            if binding.backend == "native":
                value = await asyncio.to_thread(
                    _read_file, self.native_root, binding.key
                )
            elif binding.backend == "bitwarden" and self.bitwarden:
                value = await self.bitwarden.read(binding.key)
            else:
                raise SecretError("backend_disabled")
        except (OSError, ValueError, RecursionError):
            raise SecretError("secret_unavailable") from None
        if not value or len(value.encode()) > 65536 or "\x00" in value:
            raise SecretError("invalid_secret")
        if self.authorize(handle) != binding:
            raise SecretError("access_revoked")
        return value
