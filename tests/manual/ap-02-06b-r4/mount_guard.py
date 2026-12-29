"""Fail-closed mount checks pinned to opened files and private namespaces."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Protocol


class MountGuardError(RuntimeError):
    """Mount state is mounted, ambiguous, or unavailable."""


class Runner(Protocol):
    def __call__(self, argv: list[str]) -> subprocess.CompletedProcess[str]: ...


def default_runner(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
        timeout=10,
        check=False,
    )


def _same_inode(first: os.stat_result, second: os.stat_result) -> bool:
    return (first.st_dev, first.st_ino) == (second.st_dev, second.st_ino)


def _validated_target(target: str) -> str:
    path = Path(target)
    if (
        not path.is_absolute()
        or ".." in path.parts
        or "\x00" in target
        or target.endswith(" (deleted)")
        or any(character.isspace() for character in target)
    ):
        raise MountGuardError("unsafe_mount_path")
    return target


def _mount_status_target(target: str, *, runner: Runner) -> bool:
    target = _validated_target(target)
    try:
        result = runner(
            ["/usr/bin/findmnt", "-M", target, "-n", "-o", "TARGET"]
        )
    except (OSError, subprocess.TimeoutExpired):
        raise MountGuardError("mount_check_unavailable") from None
    output = result.stdout
    if result.returncode == 0 and output in {target, f"{target}\n"}:
        return True
    if result.returncode == 1 and output == "":
        return False
    raise MountGuardError("mount_check_conflict")


def mount_status(path: Path, *, runner: Runner = default_runner) -> bool:
    """Return True only for an exact mount target; False only for no match."""
    return _mount_status_target(str(path), runner=runner)


def mount_status_fd(fd: int, *, runner: Runner = default_runner) -> bool:
    """Check the opened inode's current path, then revalidate that inode."""
    try:
        opened = os.fstat(fd)
        target = _validated_target(os.readlink(f"/proc/self/fd/{fd}"))
        mounted = _mount_status_target(target, runner=runner)
        current = os.stat(target, follow_symlinks=False)
        reopened = os.fstat(fd)
    except MountGuardError:
        raise
    except OSError:
        raise MountGuardError("mount_check_unavailable") from None
    if not _same_inode(opened, current) or not _same_inode(opened, reopened):
        raise MountGuardError("mount_inode_changed")
    return mounted


def assert_not_mounted(path: Path, *, runner: Runner = default_runner) -> None:
    if mount_status(path, runner=runner):
        raise MountGuardError("mount_conflict")


def assert_not_mounted_fd(fd: int, *, runner: Runner = default_runner) -> None:
    """Refuse a mount before a caller descends into or removes an opened node."""
    if mount_status_fd(fd, runner=runner):
        raise MountGuardError("mount_conflict")


def assert_private_mount_namespace() -> tuple[int, int]:
    """Require a distinct, non-shared mount namespace and return its identity."""
    try:
        own = os.stat("/proc/self/ns/mnt")
        init = os.stat("/proc/1/ns/mnt")
        fd = os.open(
            "/proc/self/mountinfo",
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
        )
        try:
            with os.fdopen(fd, "rb") as stream:
                fd = -1
                payload = stream.read(1_048_577)
        finally:
            if fd >= 0:
                os.close(fd)
    except OSError:
        raise MountGuardError("mount_namespace_unavailable") from None
    if len(payload) > 1_048_576 or _same_inode(own, init):
        raise MountGuardError("mount_namespace_not_private")
    try:
        lines = payload.decode("utf-8").splitlines()
    except UnicodeError:
        raise MountGuardError("mount_namespace_unavailable") from None
    if not lines:
        raise MountGuardError("mount_namespace_unavailable")
    for line in lines:
        fields = line.split()
        if "-" not in fields:
            raise MountGuardError("mount_namespace_unavailable")
        separator = fields.index("-")
        optional = fields[6:separator]
        if any(field.startswith("shared:") for field in optional):
            raise MountGuardError("mount_namespace_shared")
    return own.st_dev, own.st_ino
