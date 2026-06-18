from __future__ import annotations

import os
import unittest
from unittest.mock import AsyncMock, patch

from asap.tools.nmap_planner import NmapCommand
from asap.tools.nmap_runner import KaliHttpNmapRunner, LocalNmapRunner, MockNmapRunner, get_nmap_runner


class NmapRunnerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.old_mode = os.environ.get("ASAP_TOOL_MODE")
        self.old_bin = os.environ.get("ASAP_NMAP_BIN")

    def tearDown(self) -> None:
        self._restore("ASAP_TOOL_MODE", self.old_mode)
        self._restore("ASAP_NMAP_BIN", self.old_bin)

    def _restore(self, key: str, value: str | None) -> None:
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value

    def command(self) -> NmapCommand:
        return NmapCommand(
            stage="single_host_service_review",
            target="192.168.1.10",
            args=["-sT", "-sV", "--version-light", "-T3", "--top-ports", "1000", "--open", "--max-retries", "2", "--host-timeout", "60s", "-oX", "-"],
            description="test command",
        )

    def test_runner_selection(self) -> None:
        self.assertIsInstance(get_nmap_runner("mock"), MockNmapRunner)
        self.assertIsInstance(get_nmap_runner("local"), LocalNmapRunner)
        self.assertIsInstance(get_nmap_runner("http"), KaliHttpNmapRunner)
        self.assertIsInstance(get_nmap_runner("unknown"), MockNmapRunner)

    async def test_http_runner_calls_kali_bridge(self) -> None:
        async def fake_call(tool_name: str, **kwargs):
            self.assertEqual(tool_name, "kali_nmap")
            self.assertEqual(kwargs["target"], "192.168.1.10")
            self.assertIn("--top-ports 1000", kwargs["flags"])
            from asap.tools.kali_tools import ToolResult

            return ToolResult(tool=tool_name, mode="http", ok=True, output="<nmaprun></nmaprun>")

        with patch("asap.tools.nmap_runner._call_kali", fake_call):
            result = await KaliHttpNmapRunner().run(self.command())

        self.assertTrue(result.ok)
        self.assertEqual(result.mode, "http")

    async def test_local_runner_uses_exec_argv_not_shell(self) -> None:
        process = AsyncMock()
        process.communicate.return_value = (b"<nmaprun></nmaprun>", b"")
        process.returncode = 0
        captured: dict[str, tuple[str, ...]] = {}

        async def fake_create_subprocess_exec(*argv, **kwargs):
            captured["argv"] = argv
            return process

        with patch("asyncio.create_subprocess_exec", fake_create_subprocess_exec):
            result = await LocalNmapRunner(binary="/usr/bin/nmap", timeout_seconds=1).run(self.command())

        self.assertTrue(result.ok)
        self.assertEqual(captured["argv"][0], "/usr/bin/nmap")
        self.assertIn("-oX", captured["argv"])
        self.assertEqual(captured["argv"][-1], "192.168.1.10")

    async def test_local_runner_reports_missing_binary(self) -> None:
        async def fake_create_subprocess_exec(*argv, **kwargs):
            raise FileNotFoundError("missing")

        with patch("asyncio.create_subprocess_exec", fake_create_subprocess_exec):
            result = await LocalNmapRunner(binary="/missing/nmap", timeout_seconds=1).run(self.command())

        self.assertFalse(result.ok)
        self.assertEqual(result.mode, "local")
        self.assertIn("not found", result.output)

    async def test_local_runner_rejects_unsafe_compiled_args(self) -> None:
        command = self.command().model_copy(update={"args": ["-sT", "--script", "vuln", "-oX", "-"]})

        with self.assertRaises(ValueError):
            await LocalNmapRunner(binary="nmap", timeout_seconds=1).run(command)


if __name__ == "__main__":
    unittest.main()
