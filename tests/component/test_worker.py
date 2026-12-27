"""Component tests for the isolated worker."""

from __future__ import annotations

import unittest

from bloodclaw.worker.isolation import (
    IsolatedWorker,
    WorkerConfig,
    WorkerError,
    build_minimal_env,
)


class WorkerEnvTests(unittest.TestCase):
    def test_minimal_env_only_allowed(self) -> None:
        env = build_minimal_env(
            ("PATH", "HOME"),
            {"PATH": "/usr/bin", "HOME": "/root", "SECRET": "x"},
        )
        self.assertIn("PATH", env)
        self.assertIn("HOME", env)
        self.assertNotIn("SECRET", env)

    def test_secret_env_rejected(self) -> None:
        with self.assertRaises(WorkerError) as ctx:
            build_minimal_env(("API_KEY",), {"API_KEY": "secret"})
        self.assertIn("secret_env_not_allowed", str(ctx.exception))

    def test_token_env_rejected(self) -> None:
        with self.assertRaises(WorkerError):
            build_minimal_env(("MY_TOKEN",), {"MY_TOKEN": "secret"})

    def test_password_env_rejected(self) -> None:
        with self.assertRaises(WorkerError):
            build_minimal_env(("DB_PASSWORD",), {"DB_PASSWORD": "secret"})


class WorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_successful_command(self) -> None:
        worker = IsolatedWorker(WorkerConfig(max_runtime_seconds=5.0))
        result = await worker.execute(["/bin/echo", "hello"])
        self.assertTrue(result.success)
        self.assertIn("hello", result.output)
        self.assertEqual(result.exit_code, 0)

    async def test_failed_command(self) -> None:
        worker = IsolatedWorker(WorkerConfig(max_runtime_seconds=5.0))
        result = await worker.execute(["/bin/false"])
        self.assertFalse(result.success)
        self.assertNotEqual(result.exit_code, 0)

    async def test_timeout_aborts(self) -> None:
        worker = IsolatedWorker(WorkerConfig(max_runtime_seconds=0.5))
        result = await worker.execute(["/bin/sleep", "10"])
        self.assertFalse(result.success)
        self.assertTrue(result.timed_out)
        self.assertEqual(result.error, "timeout")

    async def test_nonexistent_command(self) -> None:
        worker = IsolatedWorker(WorkerConfig(max_runtime_seconds=5.0))
        result = await worker.execute(["/nonexistent/binary"])
        self.assertFalse(result.success)
        self.assertIn("spawn_failed", result.error or "")

    async def test_empty_command_rejected(self) -> None:
        worker = IsolatedWorker(WorkerConfig())
        with self.assertRaises(WorkerError):
            await worker.execute([])

    async def test_output_limit_enforced(self) -> None:
        worker = IsolatedWorker(
            WorkerConfig(max_runtime_seconds=5.0, max_output_bytes=10)
        )
        result = await worker.execute(["/bin/echo", "AAAAABBBBBCCCCCDDDDD"])
        self.assertTrue(result.success)
        self.assertLessEqual(len(result.output), 20)

    async def test_minimal_environment(self) -> None:
        """Worker receives only explicitly allowed env vars."""
        worker = IsolatedWorker(
            WorkerConfig(
                max_runtime_seconds=5.0,
                allowed_env_vars=("PATH",),
            )
        )
        result = await worker.execute(["/usr/bin/env"])
        self.assertTrue(result.success)
        self.assertIn("PATH", result.output)
        self.assertNotIn("SECRET", result.output)
        self.assertNotIn("API_KEY", result.output)


if __name__ == "__main__":
    unittest.main()
