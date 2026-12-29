"""External digest verifier and one-shot launcher for the r4 review package.

This file is deliberately outside MANIFEST.sha256. The owner must approve its
own SHA-256 separately. It imports no package module before verification.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import os
import re
import stat
from pathlib import Path

APPROVAL_ROOT = Path("/opt/bloodclaw-r4/approval")
TEMP_ROOT = APPROVAL_ROOT / "tmp"
BOOTSTRAP_PATH = APPROVAL_ROOT / "bootstrap.py"
WORKER_ROOT = Path("/opt/bloodclaw-r4/worker")
PACKAGE_RELATIVE = Path("tests/manual/ap-02-06b-r4")
SCRIPTS = {
    "preflight.py",
    "provision.py",
    "runtime.py",
    "snapshot.py",
    "client.py",
    "evidence.py",
    "cleanup.py",
    "test_harness.py",
}
HEX_256 = re.compile(r"[a-f0-9]{64}")
EXECUTION_NAME = re.compile(r"exec-[a-f0-9]{24}")


class VerificationError(RuntimeError):
    """Stable external-verification failure."""


def _same_metadata(first: os.stat_result, second: os.stat_result) -> bool:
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
    return all(getattr(first, name) == getattr(second, name) for name in fields)


def _directory_flags() -> int:
    return (
        os.O_RDONLY
        | os.O_NOFOLLOW
        | os.O_DIRECTORY
        | os.O_CLOEXEC
        | os.O_NOATIME
    )


def read_verified(
    path: Path, *, max_bytes: int, modes: set[int] | None = None
) -> bytes:
    """Read one root-owned file through pinned, non-followed components."""
    if not path.is_absolute() or ".." in path.parts or path == Path("/"):
        raise VerificationError("unsafe_path")
    parent_fd = -1
    fd = -1
    try:
        parent_fd = os.open(Path("/"), _directory_flags())
        parts = path.parent.parts[1:]
        for index, component in enumerate(parts):
            next_fd = os.open(component, _directory_flags(), dir_fd=parent_fd)
            info = os.fstat(next_fd)
            current = os.stat(component, dir_fd=parent_fd, follow_symlinks=False)
            if (
                not stat.S_ISDIR(info.st_mode)
                or info.st_uid != 0
                or stat.S_IMODE(info.st_mode) & 0o022
                or (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino)
            ):
                os.close(next_fd)
                raise VerificationError("unsafe_parent")
            os.close(parent_fd)
            parent_fd = next_fd
        fd = os.open(
            path.name,
            os.O_RDONLY
            | os.O_NOFOLLOW
            | os.O_NONBLOCK
            | os.O_CLOEXEC
            | os.O_NOATIME,
            dir_fd=parent_fd,
        )
        opened = os.fstat(fd)
        if (
            not stat.S_ISREG(opened.st_mode)
            or opened.st_uid != 0
            or opened.st_nlink != 1
            or stat.S_IMODE(opened.st_mode) & 0o022
            or (modes is not None and stat.S_IMODE(opened.st_mode) not in modes)
        ):
            raise VerificationError("unsafe_file")
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            payload = stream.read(max_bytes + 1)
            after = os.fstat(stream.fileno())
        current = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        if (
            len(payload) > max_bytes
            or not _same_metadata(opened, after)
            or not _same_metadata(opened, current)
        ):
            raise VerificationError("file_changed")
        return payload
    except VerificationError:
        raise
    except OSError:
        raise VerificationError("read_failed") from None
    finally:
        if fd >= 0:
            os.close(fd)
        if parent_fd >= 0:
            os.close(parent_fd)


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _require_digest(payload: bytes, expected: str, code: str) -> None:
    if not HEX_256.fullmatch(expected) or _digest(payload) != expected:
        raise VerificationError(code)


def _manifest(payload: bytes) -> dict[str, str]:
    try:
        lines = payload.decode("utf-8").splitlines()
    except UnicodeError:
        raise VerificationError("invalid_manifest") from None
    result: dict[str, str] = {}
    for line in lines:
        digest, separator, relative = line.partition("  ")
        path = Path(relative)
        if (
            not separator
            or not HEX_256.fullmatch(digest)
            or path.is_absolute()
            or path.as_posix() != relative
            or ".." in path.parts
            or relative in {"", ".", "MANIFEST.sha256"}
            or relative in result
        ):
            raise VerificationError("invalid_manifest")
        result[relative] = digest
    if not result:
        raise VerificationError("invalid_manifest")
    return result


def _source_hashes(common_payload: bytes) -> dict[str, str]:
    try:
        tree = ast.parse(common_payload, filename="common.py")
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "SOURCE_HASHES"
                for target in node.targets
            ):
                value = ast.literal_eval(node.value)
                if isinstance(value, dict) and all(
                    isinstance(key, str)
                    and isinstance(digest, str)
                    and HEX_256.fullmatch(digest)
                    for key, digest in value.items()
                ):
                    return value
    except (SyntaxError, ValueError, TypeError):
        pass
    raise VerificationError("invalid_source_register")


def _verified_files(
    args: argparse.Namespace,
) -> tuple[dict[str, bytes], dict[str, str]]:
    own = read_verified(BOOTSTRAP_PATH, max_bytes=131_072, modes={0o644})
    _require_digest(own, args.bootstrap_sha256, "bootstrap_digest_mismatch")
    ids = read_verified(args.ids, max_bytes=4096, modes={0o600, 0o640})
    _require_digest(ids, args.ids_sha256, "ids_digest_mismatch")
    package = args.source_root / PACKAGE_RELATIVE
    manifest_payload = read_verified(
        package / "MANIFEST.sha256", max_bytes=65_536, modes={0o644}
    )
    _require_digest(manifest_payload, args.manifest_sha256, "manifest_digest_mismatch")
    manifest = _manifest(manifest_payload)
    files: dict[str, bytes] = {
        (PACKAGE_RELATIVE / "MANIFEST.sha256").as_posix(): manifest_payload
    }
    package_hashes: dict[str, str] = {}
    for relative, expected in manifest.items():
        payload = read_verified(
            package / relative, max_bytes=2_097_152, modes={0o644}
        )
        _require_digest(payload, expected, "package_digest_mismatch")
        files[(PACKAGE_RELATIVE / relative).as_posix()] = payload
        package_hashes[relative] = expected
    common_payload = files[(PACKAGE_RELATIVE / "common.py").as_posix()]
    source_hashes = _source_hashes(common_payload)
    for relative, expected in source_hashes.items():
        payload = read_verified(
            args.source_root / relative, max_bytes=2_097_152, modes={0o644}
        )
        _require_digest(payload, expected, "source_digest_mismatch")
        files[relative] = payload
    if os.path.lexists(WORKER_ROOT):
        worker_expected = {
            relative: digest
            for relative, digest in source_hashes.items()
            if relative.startswith("src/")
        }
        worker_expected["sitecustomize.py"] = package_hashes["sitecustomize.py"]
        for relative, expected in worker_expected.items():
            payload = read_verified(
                WORKER_ROOT / relative, max_bytes=2_097_152, modes={0o644}
            )
            _require_digest(payload, expected, "worker_digest_mismatch")
    return files, package_hashes


def _create_execution_copy(execution_root: Path, files: dict[str, bytes]) -> None:
    if (
        execution_root.parent != APPROVAL_ROOT
        or not EXECUTION_NAME.fullmatch(execution_root.name)
        or os.path.lexists(execution_root)
    ):
        raise VerificationError("unsafe_execution_root")
    try:
        os.mkdir(execution_root, 0o755)
        root_fd = os.open(execution_root, _directory_flags())
    except OSError:
        raise VerificationError("execution_copy_failed") from None
    directory_fds: dict[str, int] = {".": root_fd}
    try:
        directories = {"."}
        for relative in files:
            parent = Path(relative).parent
            while parent != Path("."):
                directories.add(parent.as_posix())
                parent = parent.parent
        for relative in sorted(
            directories - {"."}, key=lambda value: (value.count("/"), value)
        ):
            parent_fd = directory_fds[Path(relative).parent.as_posix()]
            name = Path(relative).name
            os.mkdir(name, 0o755, dir_fd=parent_fd)
            directory_fds[relative] = os.open(
                name, _directory_flags(), dir_fd=parent_fd
            )
        for relative, payload in sorted(files.items()):
            path = Path(relative)
            parent_fd = directory_fds[path.parent.as_posix()]
            fd = os.open(
                path.name,
                os.O_WRONLY
                | os.O_CREAT
                | os.O_EXCL
                | os.O_NOFOLLOW
                | os.O_CLOEXEC,
                0o644,
                dir_fd=parent_fd,
            )
            try:
                with os.fdopen(fd, "wb") as stream:
                    fd = -1
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())
            finally:
                if fd >= 0:
                    os.close(fd)
    except OSError:
        raise VerificationError("execution_copy_failed") from None
    finally:
        for fd in directory_fds.values():
            os.close(fd)
    for relative, payload in files.items():
        copied = read_verified(
            execution_root / relative, max_bytes=2_097_152, modes={0o644}
        )
        if copied != payload:
            raise VerificationError("execution_copy_mismatch")


def _parse_groups(value: str) -> tuple[int, ...]:
    if value == "":
        return ()
    fields = value.split(",")
    if any(not field.isascii() or not field.isdecimal() for field in fields):
        raise VerificationError("invalid_groups")
    groups = tuple(int(field) for field in fields)
    if len(set(groups)) != len(groups) or any(
        group > 2_147_483_647 for group in groups
    ):
        raise VerificationError("invalid_groups")
    return tuple(sorted(groups))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bootstrap-sha256", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--ids-sha256", required=True)
    parser.add_argument("--ids", required=True, type=Path)
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--execution-root", required=True, type=Path)
    parser.add_argument("--script", required=True, choices=sorted(SCRIPTS))
    parser.add_argument("--uid", required=True, type=int)
    parser.add_argument("--gid", required=True, type=int)
    parser.add_argument("--groups", required=True)
    parser.add_argument("--approved-mount-test", action="store_true")
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        if os.geteuid() != 0:
            raise VerificationError("root_required")
        for directory, expected_mode, error in (
            (APPROVAL_ROOT, 0o755, "unsafe_approval_root"),
            (TEMP_ROOT, 0o700, "unsafe_temp_root"),
        ):
            directory_fd = os.open(directory, _directory_flags())
            try:
                info = os.fstat(directory_fd)
                if (
                    not stat.S_ISDIR(info.st_mode)
                    or info.st_uid != 0
                    or stat.S_IMODE(info.st_mode) != expected_mode
                ):
                    raise VerificationError(error)
            finally:
                os.close(directory_fd)
        if (
            not 0 <= args.uid <= 2_147_483_647
            or not 0 <= args.gid <= 2_147_483_647
        ):
            raise VerificationError("invalid_identity")
        groups = _parse_groups(args.groups)
        if args.approved_mount_test and (
            args.script != "test_harness.py" or args.uid != 0
        ):
            raise VerificationError("invalid_mount_test_approval")
        files, _ = _verified_files(args)
        _create_execution_copy(args.execution_root, files)
        script = args.execution_root / PACKAGE_RELATIVE / args.script
        arguments = args.arguments
        if arguments[:1] == ["--"]:
            arguments = arguments[1:]
        python = [
            "/usr/bin/python3",
            "-B",
            "-s",
            str(script),
            *arguments,
        ]
        if groups:
            credential = [f"--groups={','.join(str(group) for group in groups)}"]
        else:
            credential = ["--clear-groups"]
        argv = [
            "/usr/bin/setpriv",
            f"--reuid={args.uid}",
            f"--regid={args.gid}",
            *credential,
            "--no-new-privs",
            *python,
        ]
        environment = {
            "PATH": "/usr/bin:/bin",
            "LC_ALL": "C",
            "HOME": "/nonexistent",
            "TMPDIR": str(TEMP_ROOT),
            "PYTHONPATH": str(args.execution_root / "src"),
            "PYTHONNOUSERSITE": "1",
        }
        if args.approved_mount_test:
            environment["BLOODCLAW_R4_APPROVED_MOUNT_TEST"] = "1"
        os.execve(argv[0], argv, environment)
    except VerificationError as exc:
        print(f"r4_bootstrap_error:{exc}")
        return 1
    except OSError:
        print("r4_bootstrap_error:exec_failed")
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
