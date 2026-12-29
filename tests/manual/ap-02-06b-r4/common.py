"""Shared fail-closed validation for the unexecuted AP-2.6B r4 package."""

from __future__ import annotations

import grp
import hashlib
import os
import pwd
import re
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

RUNTIME_ROOT = Path("/run/bloodclaw-r4")
STATE_ROOT = Path("/var/lib/bloodclaw-r4")
DATA_ROOT = STATE_ROOT / "data"
OUTSIDE_ROOT = STATE_ROOT / "outside"
CONTROL_ROOT = STATE_ROOT / "control"
ACK_PATH = STATE_ROOT / ".monitor-ack"
RELEASE_PATH = STATE_ROOT / ".monitor-release"
CLOSED_PATH = STATE_ROOT / ".monitor-closed"
SOURCE_ROOT = Path("/opt/bloodclaw-r4/source")
WORKER_ROOT = Path("/opt/bloodclaw-r4/worker")
APPROVAL_ROOT = Path("/opt/bloodclaw-r4/approval")
EVIDENCE_ROOT = APPROVAL_ROOT / "evidence"
REVIEW_LOG_ROOT = APPROVAL_ROOT / "review-logs"
TEMP_ROOT = APPROVAL_ROOT / "tmp"
RETAINED_SOURCE_ROOT = APPROVAL_ROOT / "retained-source"
ROGUE_SOCKET_RECORD = APPROVAL_ROOT / "rogue-socket.json"
PACKAGE_RELATIVE = Path("tests/manual/ap-02-06b-r4")
USER_NAMES = {
    "gateway": "bc4gw",
    "storage": "bc4store",
    "wrong": "bc4wrong",
    "other": "bc4other",
}
GROUP_NAMES = {
    "gateway": "bc4gw",
    "ipc": "bc4ipc",
    "wrong": "bc4wrong",
    "other": "bc4other",
}
SOURCE_HASHES = {
    "pyproject.toml": (
        "e97011bbb05a6128c8652a1a54886984e89a707bc76d30048efe232716d7bbdf"
    ),
    "src/bloodclaw/__init__.py": (
        "3ac65f016e2d12bcca6fd0cda706926fdae6c233ffed6c447b57a8df86a8d2c5"
    ),
    "src/bloodclaw/config/__init__.py": (
        "8524486541933d4a081e593288a7945bf0afbafa3797544dee822da1655c0e4d"
    ),
    "src/bloodclaw/config/loader.py": (
        "56261592cac0b1d919d4d8cd817406b4c4d6ff02b30385182dffd044b58fd5b7"
    ),
    "src/bloodclaw/core/__init__.py": (
        "c5a7acfe80d6ce6590bfe076be422f6c85ad50d4b94c0baf27ef48e3223f1bfe"
    ),
    "src/bloodclaw/core/turn.py": (
        "66881873205f172836771a88e562eaa7309d618d0ca3f91717d1de06b287bc35"
    ),
    "src/bloodclaw/storage/__init__.py": (
        "47ffbb20b5fffe08d3efdb9a5d7c8e477320f32195f14f15bf70d56ad8b346fa"
    ),
    "src/bloodclaw/storage/boundary.py": (
        "1e6ac2eef2e1de4e6827b0fbacc4a912b72c0b542eed485bce324e0e9e7c6393"
    ),
    "src/bloodclaw/storage/listener.py": (
        "d2c87c559de2811d71db3064719d68c301f921be65ea8332245aa6f2ec1bd75e"
    ),
    "src/bloodclaw/storage/launcher.py": (
        "2efea4e98c7377d663c7e764347eeca5258a998a0bc04136f9c480d28cb91601"
    ),
    "src/bloodclaw/storage/migrations.py": (
        "228010b2679caad2639b3ae6dfa63567288c74af06789a553d25b8133fd6dbac"
    ),
    "src/bloodclaw/storage/worker.py": (
        "4151b88fcc7622d7ec74a36c28f662e1dbaa77bc9d1393dc8b3118cd3e9be881"
    ),
}
_ID_KEYS = {
    "R4_GATEWAY_UID",
    "R4_STORAGE_UID",
    "R4_WRONG_UID",
    "R4_OTHER_UID",
    "R4_IPC_GID",
    "R4_UNIT_NAME",
}
_NUMERIC_KEYS = _ID_KEYS - {"R4_UNIT_NAME"}
_HEX_256 = re.compile(r"[a-f0-9]{64}")


class EvidenceError(RuntimeError):
    """Stable evidence-package failure without operating-system payloads."""


class MissingEvidenceError(EvidenceError):
    """A confirmed absent leaf, distinct from every unsafe validation failure."""


def _validated_digest(value: str, error_code: str) -> str:
    if not _HEX_256.fullmatch(value):
        raise EvidenceError(error_code)
    return value


def _same_inode(first: os.stat_result, second: os.stat_result) -> bool:
    return (first.st_dev, first.st_ino) == (second.st_dev, second.st_ino)


def _same_file_metadata(first: os.stat_result, second: os.stat_result) -> bool:
    fields = (
        "st_dev",
        "st_ino",
        "st_mode",
        "st_uid",
        "st_gid",
        "st_nlink",
        "st_size",
        "st_mtime_ns",
        "st_ctime_ns",
    )
    return all(getattr(first, field) == getattr(second, field) for field in fields)


def _directory_flags(*, no_atime: bool = False) -> int:
    required = ("O_NOFOLLOW", "O_DIRECTORY", "O_CLOEXEC", "O_NOATIME")
    if any(not hasattr(os, name) for name in required):
        raise EvidenceError("unsafe_filesystem_features")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY | os.O_CLOEXEC
    return flags | (os.O_NOATIME if no_atime else 0)


def open_directory(
    path: Path,
    *,
    owner: int,
    mode: int | None = None,
    error_code: str = "unsafe_directory",
    no_atime: bool = False,
) -> int:
    """Open every component without links; no-atime is limited to the leaf."""
    if not path.is_absolute() or ".." in path.parts or "\x00" in str(path):
        raise EvidenceError(error_code)
    try:
        fd = os.open(
            Path("/"),
            _directory_flags(no_atime=no_atime and not path.parts[1:]),
        )
        try:
            components = path.parts[1:]
            for index, component in enumerate(components):
                final = index == len(components) - 1
                next_fd = os.open(
                    component,
                    _directory_flags(no_atime=no_atime and final),
                    dir_fd=fd,
                )
                try:
                    info = os.fstat(next_fd)
                    current = os.stat(
                        component, dir_fd=fd, follow_symlinks=False
                    )
                    if (
                        not stat.S_ISDIR(info.st_mode)
                        or info.st_uid not in ({0, owner} if not final else {owner})
                        or stat.S_IMODE(info.st_mode) & 0o022
                        or (
                            final
                            and mode is not None
                            and stat.S_IMODE(info.st_mode) != mode
                        )
                        or not _same_inode(info, current)
                    ):
                        raise EvidenceError(error_code)
                except BaseException:
                    os.close(next_fd)
                    raise
                os.close(fd)
                fd = next_fd
            return fd
        except BaseException:
            os.close(fd)
            raise
    except EvidenceError:
        raise
    except OSError:
        raise EvidenceError(error_code) from None


def read_regular(
    path: Path,
    *,
    owner: int,
    modes: set[int] | None,
    max_bytes: int,
    error_code: str,
    reject_writable: bool,
    gid: int | None = None,
    parent_owner: int | None = None,
) -> bytes:
    """Read a bounded regular file relative to a pinned parent directory."""
    from mount_guard import MountGuardError, assert_not_mounted_fd

    if path == Path("/") or not path.is_absolute() or ".." in path.parts:
        raise EvidenceError(error_code)
    parent_fd = -1
    fd = -1
    try:
        parent_fd = open_directory(
            path.parent,
            owner=owner if parent_owner is None else parent_owner,
            error_code=error_code,
        )
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
        if owner == os.geteuid() or os.geteuid() == 0:
            flags |= os.O_NOATIME
        fd = os.open(path.name, flags, dir_fd=parent_fd)
        assert_not_mounted_fd(fd)
        opened = os.fstat(fd)
        mode = stat.S_IMODE(opened.st_mode)
        if (
            not stat.S_ISREG(opened.st_mode)
            or opened.st_nlink != 1
            or opened.st_uid != owner
            or (gid is not None and opened.st_gid != gid)
            or (modes is not None and mode not in modes)
            or (reject_writable and mode & 0o022)
        ):
            raise EvidenceError(error_code)
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            payload = stream.read(max_bytes + 1)
            after = os.fstat(stream.fileno())
        current = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        if (
            len(payload) > max_bytes
            or not _same_file_metadata(opened, after)
            or not _same_file_metadata(opened, current)
        ):
            raise EvidenceError(error_code)
        return payload
    except EvidenceError:
        raise
    except FileNotFoundError:
        raise MissingEvidenceError(error_code) from None
    except (OSError, MountGuardError):
        raise EvidenceError(error_code) from None
    finally:
        if fd >= 0:
            os.close(fd)
        if parent_fd >= 0:
            os.close(parent_fd)


def path_lstat(
    path: Path,
    *,
    parent_owner: int = 0,
    error_code: str = "unsafe_path",
) -> os.stat_result:
    """Return mount-checked lstat for an opened leaf relative to its parent."""
    from mount_guard import MountGuardError, assert_not_mounted_fd

    if not hasattr(os, "O_PATH"):
        raise EvidenceError(error_code)
    parent_fd = -1
    fd = -1
    try:
        parent_fd = open_directory(
            path.parent, owner=parent_owner, error_code=error_code
        )
        fd = os.open(
            path.name,
            os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=parent_fd,
        )
        assert_not_mounted_fd(fd)
        opened = os.fstat(fd)
        current = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        if not _same_inode(opened, current):
            raise EvidenceError(error_code)
        return opened
    except EvidenceError:
        raise
    except FileNotFoundError:
        raise MissingEvidenceError(error_code) from None
    except (OSError, MountGuardError):
        raise EvidenceError(error_code) from None
    finally:
        if fd >= 0:
            os.close(fd)
        if parent_fd >= 0:
            os.close(parent_fd)


def require_absent(path: Path, *, parent_owner: int = 0) -> None:
    """Require leaf absence relative to a pinned parent directory."""
    parent_fd = -1
    try:
        parent_fd = open_directory(
            path.parent, owner=parent_owner, error_code="unsafe_parent"
        )
        try:
            os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            return
        raise EvidenceError("target_conflict")
    except EvidenceError:
        raise
    except OSError:
        raise EvidenceError("target_check_unavailable") from None
    finally:
        if parent_fd >= 0:
            os.close(parent_fd)


def make_directory(path: Path, *, uid: int, gid: int, mode: int) -> None:
    """Create one directory below an existing root-owned parent."""
    parent_fd = -1
    fd = -1
    try:
        parent_fd = open_directory(path.parent, owner=0, error_code="unsafe_parent")
        os.mkdir(path.name, mode=mode, dir_fd=parent_fd)
        fd = os.open(path.name, _directory_flags(), dir_fd=parent_fd)
        os.fchown(fd, uid, gid)
        os.fchmod(fd, mode)
        info = os.fstat(fd)
        current = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        if (
            info.st_uid != uid
            or info.st_gid != gid
            or stat.S_IMODE(info.st_mode) != mode
            or not _same_inode(info, current)
        ):
            raise EvidenceError("directory_verification_failed")
    except EvidenceError:
        raise
    except OSError:
        raise EvidenceError("directory_creation_failed") from None
    finally:
        if fd >= 0:
            os.close(fd)
        if parent_fd >= 0:
            os.close(parent_fd)


def write_new(
    path: Path,
    payload: bytes,
    *,
    uid: int,
    gid: int,
    mode: int,
    parent_owner: int = 0,
) -> None:
    """Create and fsync one new single-link file below a pinned parent."""
    parent_fd = -1
    fd = -1
    try:
        parent_fd = open_directory(
            path.parent, owner=parent_owner, error_code="unsafe_parent"
        )
        fd = os.open(
            path.name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            mode,
            dir_fd=parent_fd,
        )
        os.fchown(fd, uid, gid)
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as stream:
            fd = -1
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
            info = os.fstat(stream.fileno())
        current = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != uid
            or info.st_gid != gid
            or stat.S_IMODE(info.st_mode) != mode
            or not _same_file_metadata(info, current)
        ):
            raise EvidenceError("file_verification_failed")
    except EvidenceError:
        raise
    except OSError:
        raise EvidenceError("file_creation_failed") from None
    finally:
        if fd >= 0:
            os.close(fd)
        if parent_fd >= 0:
            os.close(parent_fd)


@dataclass(frozen=True)
class Ids:
    gateway_uid: int
    storage_uid: int
    wrong_uid: int
    other_uid: int
    ipc_gid: int
    unit_name: str

    @property
    def all_uids(self) -> tuple[int, int, int, int]:
        return self.gateway_uid, self.storage_uid, self.wrong_uid, self.other_uid

    @property
    def all_ids(self) -> tuple[int, int, int, int, int]:
        return (*self.all_uids, self.ipc_gid)

    def primary_gid(self, role: str) -> int:
        if role == "storage":
            return self.ipc_gid
        return {
            "gateway": self.gateway_uid,
            "wrong": self.wrong_uid,
            "other": self.other_uid,
        }[role]

    def supplementary_groups(self, role: str) -> tuple[int, ...]:
        return (self.ipc_gid,) if role in {"gateway", "wrong"} else ()


@dataclass(frozen=True)
class ProcessCredentials:
    pid: int
    uids: tuple[int, int, int, int]
    gids: tuple[int, int, int, int]
    groups: tuple[int, ...]
    start_time: int = 0


def _identity(value: str, key: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]*", value):
        raise EvidenceError(f"invalid_identity:{key}")
    number = int(value)
    if number > 2_147_483_647:
        raise EvidenceError(f"invalid_identity:{key}")
    return number


def load_ids(
    path: Path, *, expected_digest: str, expected_owner: int = 0
) -> Ids:
    """Parse an externally digest-approved root-owned data file."""
    _validated_digest(expected_digest, "invalid_ids_digest")
    payload = read_regular(
        path,
        owner=expected_owner,
        modes={0o600, 0o640},
        max_bytes=4096,
        error_code="unsafe_ids_file",
        reject_writable=False,
    )
    if hashlib.sha256(payload).hexdigest() != expected_digest:
        raise EvidenceError("ids_digest_mismatch")
    try:
        text = payload.decode("utf-8")
    except UnicodeError:
        raise EvidenceError("unreadable_ids_file") from None
    values: dict[str, str] = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator or key not in _ID_KEYS or key in values or not value:
            raise EvidenceError("invalid_ids_file")
        values[key] = value
    if set(values) != _ID_KEYS:
        raise EvidenceError("invalid_ids_file")
    numbers = {key: _identity(values[key], key) for key in _NUMERIC_KEYS}
    if len(set(numbers.values())) != len(_NUMERIC_KEYS):
        raise EvidenceError("identity_conflict")
    unit_name = values["R4_UNIT_NAME"]
    if not re.fullmatch(r"bc4-[a-f0-9]{24}", unit_name):
        raise EvidenceError("invalid_unit_name")
    return Ids(
        gateway_uid=numbers["R4_GATEWAY_UID"],
        storage_uid=numbers["R4_STORAGE_UID"],
        wrong_uid=numbers["R4_WRONG_UID"],
        other_uid=numbers["R4_OTHER_UID"],
        ipc_gid=numbers["R4_IPC_GID"],
        unit_name=unit_name,
    )


def run_checked(
    argv: list[str], *, action: str, timeout: float = 30
) -> subprocess.CompletedProcess[str]:
    """Run one fixed argv with a clean environment and type-only failure."""
    try:
        result = subprocess.run(  # noqa: S603
            argv,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LC_ALL": "C"},
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise EvidenceError(f"{action}_unavailable") from None
    if result.returncode != 0:
        raise EvidenceError(f"{action}_failed:{result.returncode}")
    return result


def _proc_file(pid: int, name: str, *, maximum: int) -> bytes:
    if pid <= 0 or name not in {"status", "stat", "cmdline"}:
        raise EvidenceError("invalid_process_path")
    proc_fd = -1
    pid_fd = -1
    fd = -1
    try:
        proc_fd = os.open(
            "/proc", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        pid_fd = os.open(
            str(pid),
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=proc_fd,
        )
        fd = os.open(
            name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=pid_fd,
        )
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode):
            raise EvidenceError("invalid_process_status")
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            payload = stream.read(maximum + 1)
            after = os.fstat(stream.fileno())
        current = os.stat(name, dir_fd=pid_fd, follow_symlinks=False)
        if (
            len(payload) > maximum
            or not _same_file_metadata(opened, after)
            or not _same_file_metadata(opened, current)
        ):
            raise EvidenceError("invalid_process_status")
        return payload
    except (FileNotFoundError, ProcessLookupError):
        raise
    except EvidenceError:
        raise
    except OSError:
        raise EvidenceError("process_scan_unavailable") from None
    finally:
        if fd >= 0:
            os.close(fd)
        if pid_fd >= 0:
            os.close(pid_fd)
        if proc_fd >= 0:
            os.close(proc_fd)


def _proc_status(pid: int) -> bytes:
    return _proc_file(pid, "status", maximum=65_536)


def process_start_time(pid: int) -> int:
    """Return procfs field 22, binding evidence to one PID instance."""
    payload = _proc_file(pid, "stat", maximum=4096)
    try:
        text = payload.decode("utf-8")
        closing = text.rfind(") ")
        if closing < 0:
            raise ValueError
        fields = text[closing + 2 :].split()
        value = fields[19]
        if not value.isascii() or not value.isdecimal():
            raise ValueError
        start_time = int(value)
    except (UnicodeError, ValueError, IndexError):
        raise EvidenceError("invalid_process_stat") from None
    if start_time <= 0:
        raise EvidenceError("invalid_process_stat")
    return start_time


def process_command(pid: int, *, expected_start_time: int) -> list[str]:
    """Read one exact PID instance's bounded, NUL-separated command line."""
    if process_start_time(pid) != expected_start_time:
        raise EvidenceError("process_instance_changed")
    payload = _proc_file(pid, "cmdline", maximum=4096)
    if process_start_time(pid) != expected_start_time:
        raise EvidenceError("process_instance_changed")
    if not payload.endswith(b"\x00"):
        raise EvidenceError("invalid_process_command")
    try:
        return [part.decode("utf-8") for part in payload[:-1].split(b"\x00")]
    except UnicodeError:
        raise EvidenceError("invalid_process_command") from None


def _credential_fields(lines: list[str], key: str, *, fixed: bool) -> tuple[int, ...]:
    matching = [line for line in lines if line.startswith(f"{key}:")]
    if len(matching) != 1:
        raise EvidenceError("invalid_process_status")
    fields = matching[0].split()
    values = fields[1:]
    if (fixed and len(values) != 4) or any(
        not value.isascii() or not value.isdecimal() for value in values
    ):
        raise EvidenceError("invalid_process_status")
    return tuple(int(value) for value in values)


def _parse_credentials(
    pid: int, payload: bytes, *, start_time: int = 0
) -> ProcessCredentials:
    try:
        lines = payload.decode("utf-8").splitlines()
    except UnicodeError:
        raise EvidenceError("invalid_process_status") from None
    uids = _credential_fields(lines, "Uid", fixed=True)
    gids = _credential_fields(lines, "Gid", fixed=True)
    groups = _credential_fields(lines, "Groups", fixed=False)
    if len(set(groups)) != len(groups):
        raise EvidenceError("invalid_process_status")
    return ProcessCredentials(pid, uids, gids, tuple(sorted(groups)), start_time)


def process_credentials(pid: int) -> ProcessCredentials:
    first_start = process_start_time(pid)
    row = _parse_credentials(pid, _proc_status(pid), start_time=first_start)
    if process_start_time(pid) != first_start:
        raise EvidenceError("process_instance_changed")
    return row


def process_rows() -> list[ProcessCredentials]:
    """Return full real/effective/saved/fs UID, GID, and group credentials."""
    rows: list[ProcessCredentials] = []
    try:
        names = os.listdir("/proc")
    except OSError:
        raise EvidenceError("process_scan_unavailable") from None
    for name in names:
        if not name.isascii() or not name.isdecimal() or int(name) <= 0:
            continue
        try:
            rows.append(process_credentials(int(name)))
        except (FileNotFoundError, ProcessLookupError):
            continue
    return sorted(rows, key=lambda row: row.pid)


def assert_process_identity(
    pid: int, *, uid: int, gid: int, groups: tuple[int, ...]
) -> ProcessCredentials:
    row = process_credentials(pid)
    if (
        row.uids != (uid, uid, uid, uid)
        or row.gids != (gid, gid, gid, gid)
        or row.groups != tuple(sorted(groups))
    ):
        raise EvidenceError("process_identity_conflict")
    return row


def assert_identities_absent(ids: Ids) -> None:
    for uid in ids.all_uids:
        try:
            pwd.getpwuid(uid)
        except KeyError:
            pass
        else:
            raise EvidenceError("identity_conflict")
    for gid in ids.all_ids:
        try:
            grp.getgrgid(gid)
        except KeyError:
            pass
        else:
            raise EvidenceError("identity_conflict")
    for name in USER_NAMES.values():
        try:
            pwd.getpwnam(name)
        except KeyError:
            pass
        else:
            raise EvidenceError("identity_conflict")
    for name in GROUP_NAMES.values():
        try:
            grp.getgrnam(name)
        except KeyError:
            pass
        else:
            raise EvidenceError("identity_conflict")
    allowed = set(ids.all_ids)
    for row in process_rows():
        credentials = {*row.uids, *row.gids, *row.groups}
        if credentials & allowed:
            raise EvidenceError("process_conflict")


@dataclass(frozen=True)
class TreeEntries:
    files: dict[str, os.stat_result]
    directories: dict[str, os.stat_result]


def scan_tree(
    root: Path,
    *,
    owner: int = 0,
    mode: int | None = 0o755,
    reject_writable: bool = True,
    error_code: str = "unsafe_source_tree",
) -> TreeEntries:
    """Walk by dirfd, checking each opened node for mounts before descent."""
    from mount_guard import MountGuardError, assert_not_mounted_fd

    files: dict[str, os.stat_result] = {}
    directories: dict[str, os.stat_result] = {}

    def walk(fd: int, prefix: str) -> None:
        try:
            names = os.listdir(fd)
        except OSError:
            raise EvidenceError(error_code) from None
        for name in names:
            if name in {"", ".", ".."} or "/" in name or "\x00" in name:
                raise EvidenceError(error_code)
            relative = f"{prefix}/{name}" if prefix else name
            try:
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except OSError:
                raise EvidenceError(error_code) from None
            if (
                stat.S_ISLNK(info.st_mode)
                or info.st_uid != owner
                or (reject_writable and stat.S_IMODE(info.st_mode) & 0o022)
            ):
                raise EvidenceError(error_code)
            if stat.S_ISREG(info.st_mode):
                if info.st_nlink != 1 or (
                    reject_writable and stat.S_IMODE(info.st_mode) != 0o644
                ):
                    raise EvidenceError(error_code)
                try:
                    child = os.open(
                        name,
                        os.O_RDONLY
                        | os.O_NOFOLLOW
                        | os.O_NONBLOCK
                        | os.O_CLOEXEC
                        | os.O_NOATIME,
                        dir_fd=fd,
                    )
                    try:
                        assert_not_mounted_fd(child)
                        if not _same_inode(info, os.fstat(child)):
                            raise EvidenceError(error_code)
                    finally:
                        os.close(child)
                except EvidenceError:
                    raise
                except (OSError, MountGuardError):
                    raise EvidenceError(error_code) from None
                files[relative] = info
            elif stat.S_ISDIR(info.st_mode):
                if reject_writable and stat.S_IMODE(info.st_mode) != 0o755:
                    raise EvidenceError(error_code)
                try:
                    child = os.open(
                        name, _directory_flags(no_atime=True), dir_fd=fd
                    )
                    try:
                        assert_not_mounted_fd(child)
                        if not _same_inode(info, os.fstat(child)):
                            raise EvidenceError(error_code)
                        walk(child, relative)
                        current = os.stat(name, dir_fd=fd, follow_symlinks=False)
                        if not _same_inode(info, current):
                            raise EvidenceError(error_code)
                    finally:
                        os.close(child)
                except EvidenceError:
                    raise
                except (OSError, MountGuardError):
                    raise EvidenceError(error_code) from None
                directories[relative] = info
            else:
                raise EvidenceError(error_code)

    root_fd = -1
    try:
        root_fd = open_directory(
            root,
            owner=owner,
            mode=mode,
            error_code=error_code,
            no_atime=True,
        )
        assert_not_mounted_fd(root_fd)
        directories["."] = os.fstat(root_fd)
        walk(root_fd, "")
    except EvidenceError:
        raise
    except (OSError, MountGuardError):
        raise EvidenceError(error_code) from None
    finally:
        if root_fd >= 0:
            os.close(root_fd)
    return TreeEntries(files, directories)


def _expected_directories(files: set[str]) -> set[str]:
    result = {"."}
    for relative in files:
        parent = Path(relative).parent
        while parent != Path("."):
            result.add(parent.as_posix())
            parent = parent.parent
    return result


def _parse_manifest(payload: bytes) -> dict[str, str]:
    try:
        lines = payload.decode("utf-8").splitlines()
    except UnicodeError:
        raise EvidenceError("invalid_package_manifest") from None
    listed: dict[str, str] = {}
    for line in lines:
        digest, separator, relative = line.partition("  ")
        path = Path(relative)
        if (
            not separator
            or not _HEX_256.fullmatch(digest)
            or path.is_absolute()
            or path.as_posix() != relative
            or ".." in path.parts
            or relative in {"", ".", "MANIFEST.sha256"}
            or relative in listed
        ):
            raise EvidenceError("invalid_package_manifest")
        listed[relative] = digest
    if not listed:
        raise EvidenceError("invalid_package_manifest")
    return listed


def verify_source(
    source_root: Path,
    *,
    expected_manifest_digest: str,
    expected_owner: int = 0,
    reject_writable: bool = True,
    exact: bool = True,
) -> dict[str, str]:
    """Verify external manifest approval, complete runtime closure, and exact files."""
    _validated_digest(expected_manifest_digest, "invalid_manifest_digest")
    for relative, expected in SOURCE_HASHES.items():
        payload = read_regular(
            source_root / relative,
            owner=expected_owner,
            modes={0o644} if reject_writable else None,
            max_bytes=2_097_152,
            error_code="unsafe_source_file",
            reject_writable=reject_writable,
        )
        if hashlib.sha256(payload).hexdigest() != expected:
            raise EvidenceError("source_digest_mismatch")
    package = source_root / PACKAGE_RELATIVE
    manifest = package / "MANIFEST.sha256"
    payload = read_regular(
        manifest,
        owner=expected_owner,
        modes={0o644} if reject_writable else None,
        max_bytes=65_536,
        error_code="package_manifest_unavailable",
        reject_writable=reject_writable,
    )
    if hashlib.sha256(payload).hexdigest() != expected_manifest_digest:
        raise EvidenceError("package_manifest_digest_mismatch")
    listed = _parse_manifest(payload)
    for relative, expected in listed.items():
        candidate = read_regular(
            package / relative,
            owner=expected_owner,
            modes={0o644} if reject_writable else None,
            max_bytes=2_097_152,
            error_code="unsafe_package_file",
            reject_writable=reject_writable,
        )
        if hashlib.sha256(candidate).hexdigest() != expected:
            raise EvidenceError("package_digest_mismatch")
    package_tree = scan_tree(
        package,
        owner=expected_owner,
        mode=0o755 if reject_writable else None,
        reject_writable=reject_writable,
        error_code="unsafe_package_file",
    )
    if set(package_tree.files) != {*listed, "MANIFEST.sha256"}:
        raise EvidenceError("package_file_set_mismatch")
    if set(package_tree.directories) != _expected_directories(set(package_tree.files)):
        raise EvidenceError("package_file_set_mismatch")
    if exact:
        source_tree = scan_tree(
            source_root,
            owner=expected_owner,
            mode=0o755 if reject_writable else None,
            reject_writable=reject_writable,
        )
        allowed = {*SOURCE_HASHES}
        allowed |= {
            (PACKAGE_RELATIVE / relative).as_posix()
            for relative in {*listed, "MANIFEST.sha256"}
        }
        if set(source_tree.files) != allowed:
            raise EvidenceError("source_file_set_mismatch")
        if set(source_tree.directories) != _expected_directories(allowed):
            raise EvidenceError("source_file_set_mismatch")
    return listed


def verify_worker(worker_root: Path, package_hashes: dict[str, str]) -> None:
    """Pin the actual worker copy, including monitor and full import closure."""
    expected = {
        relative: digest
        for relative, digest in SOURCE_HASHES.items()
        if relative.startswith("src/")
    }
    expected["sitecustomize.py"] = package_hashes["sitecustomize.py"]
    for relative, digest in expected.items():
        payload = read_regular(
            worker_root / relative,
            owner=0,
            modes={0o644},
            max_bytes=2_097_152,
            error_code="unsafe_worker_file",
            reject_writable=True,
        )
        if hashlib.sha256(payload).hexdigest() != digest:
            raise EvidenceError("worker_digest_mismatch")
    tree = scan_tree(worker_root, owner=0, mode=0o755, reject_writable=True)
    if set(tree.files) != set(expected):
        raise EvidenceError("worker_file_set_mismatch")
    if set(tree.directories) != _expected_directories(set(expected)):
        raise EvidenceError("worker_file_set_mismatch")


def quarantine_path(root: Path, ids: Ids) -> Path:
    """Return a same-parent, same-filesystem retention path for one root."""
    return root.with_name(f"{root.name}.quarantine-{ids.unit_name}")
