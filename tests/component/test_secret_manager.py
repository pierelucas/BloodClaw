import asyncio
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from integrations.secret_manager import (
    Binding,
    BitwardenCLI,
    SecretError,
    SecretManager,
)


class SecretTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        binary = self.root / "bw"
        binary.write_bytes(
            (Path(__file__).parents[1] / "support/fake_bw.py").read_bytes()
        )
        binary.chmod(0o700)
        self.mode = self.root / "mode"
        self.mode.write_text("ok")
        self.cli = BitwardenCLI(binary, self.root, lambda: "synthetic-session")
        self.binding = Binding("bitwarden", str(uuid4()), "search", "query", "brave", 1)
        self.manager = SecretManager(
            self.root, lambda name: self.binding if name == "key" else None, self.cli
        )

    async def read(self, manager: SecretManager) -> str:
        return await manager.resolve(
            "key", consumer="search", purpose="query", target="brave"
        )

    async def test_native(self) -> None:
        self.binding = replace(self.binding, backend="native", key="local")
        file = self.root / "local"
        file.write_text("synthetic")
        file.chmod(0o600)
        native = replace(self.manager, bitwarden=None)
        self.assertEqual(await self.read(native), "synthetic")
        file.chmod(0o644)
        with self.assertRaises(SecretError):
            await self.read(native)
        file.rename(self.root / "other")
        file.symlink_to(self.root / "other")
        with self.assertRaises(SecretError):
            await self.read(native)
        self.binding = replace(self.binding, key="../other")
        with self.assertRaises(SecretError):
            await self.read(native)

    async def test_cli_and_scope(self) -> None:
        with patch.dict(os.environ, {"UNRELATED": "blocked"}):
            self.assertEqual(await self.read(self.manager), "synthetic")
        self.binding = replace(self.binding, target="parallel")
        with self.assertRaisesRegex(SecretError, "access_denied"):
            await self.read(self.manager)

    async def test_fail_closed(self) -> None:
        for cli in (
            None,
            replace(self.cli, session=lambda: None),
            replace(self.cli, binary=self.root / "missing"),
        ):
            with self.assertRaises(SecretError):
                await self.read(replace(self.manager, bitwarden=cli))
        for mode, code in (("fail", "vault_unavailable"), ("wrong", "invalid_item")):
            self.mode.write_text(mode)
            with self.assertRaisesRegex(SecretError, "^" + code + "$"):
                await self.read(self.manager)

    async def test_revocation(self) -> None:
        changes = iter([self.binding, None])
        with self.assertRaisesRegex(SecretError, "access_revoked"):
            await self.read(replace(self.manager, authorize=lambda name: next(changes)))

    async def test_cancel_and_timeout(self) -> None:
        self.mode.write_text("slow")
        task = asyncio.create_task(self.read(self.manager))
        async with asyncio.timeout(4):
            while not (self.root / "started").exists():
                await asyncio.sleep(0.01)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        with self.assertRaisesRegex(SecretError, "secret_unavailable"):
            await self.read(
                replace(self.manager, bitwarden=replace(self.cli, timeout=0.1))
            )
