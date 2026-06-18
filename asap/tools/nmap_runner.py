"""Execution backends for governed nmap commands.

This module contains adapter code only. Policy and command compilation stay in
nmap_planner.py / governed_nmap.py, and raw user or LLM flags never reach these
runners.
"""
from __future__ import annotations

import asyncio
import os
from typing import Protocol

from .kali_tools import ToolResult, _call_kali
from .nmap_planner import NmapCommand, split_target_list, validate_compiled_nmap_args


class NmapRunner(Protocol):
    """Backend capable of running one already-validated compiled command."""

    async def run(self, command: NmapCommand) -> ToolResult:
        ...


def nmap_tool_mode() -> str:
    """Return the configured tool mode normalized for runner selection."""

    return os.getenv("ASAP_TOOL_MODE", "mock").strip().lower() or "mock"


def _flags_for_mcp(command: NmapCommand) -> str:
    validate_compiled_nmap_args(command.args)
    return " ".join(command.args)


class KaliHttpNmapRunner:
    """Run nmap through the configured Kali MCP/HTTP bridge."""

    async def run(self, command: NmapCommand) -> ToolResult:
        return await _call_kali("kali_nmap", target=command.target, flags=_flags_for_mcp(command))


class LocalNmapRunner:
    """Run a locally installed nmap binary with compiler-produced args only."""

    def __init__(self, binary: str | None = None, timeout_seconds: float | None = None) -> None:
        self.binary = binary or os.getenv("ASAP_NMAP_BIN", "nmap")
        self.timeout_seconds = timeout_seconds or float(os.getenv("ASAP_NMAP_TIMEOUT", "180"))

    async def run(self, command: NmapCommand) -> ToolResult:
        validate_compiled_nmap_args(command.args)
        target_args = split_target_list(command.target) or [command.target]
        argv = [self.binary, *command.args, *target_args]
        try:
            process = await asyncio.create_subprocess_exec(
                *argv,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            return ToolResult(
                tool="local_nmap",
                mode="local",
                ok=False,
                output=f"Local nmap binary not found: {self.binary!r}. Install nmap or set ASAP_NMAP_BIN. {exc}",
            )
        except Exception as exc:
            return ToolResult(
                tool="local_nmap",
                mode="local",
                ok=False,
                output=f"Local nmap failed to start: {type(exc).__name__}: {exc}",
            )

        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=self.timeout_seconds)
        except TimeoutError:
            process.kill()
            await process.communicate()
            return ToolResult(
                tool="local_nmap",
                mode="local",
                ok=False,
                output=f"Local nmap timed out after {self.timeout_seconds:g}s: {' '.join(argv)}",
            )

        stdout_text = stdout.decode(errors="replace")
        stderr_text = stderr.decode(errors="replace")
        output = stdout_text
        if stderr_text:
            output = f"{stdout_text}\n[stderr]\n{stderr_text}" if stdout_text else stderr_text
        return ToolResult(
            tool="local_nmap",
            mode="local",
            ok=process.returncode == 0,
            output=output,
        )


class MockNmapRunner:
    """Non-executing runner used only for direct runner tests."""

    async def run(self, command: NmapCommand) -> ToolResult:
        return ToolResult(
            tool="mock_nmap",
            mode="mock",
            ok=True,
            output=f"[mock:nmap] {command.display}",
        )


def get_nmap_runner(mode: str | None = None) -> NmapRunner:
    selected = (mode or nmap_tool_mode()).strip().lower()
    if selected == "local":
        return LocalNmapRunner()
    if selected == "http":
        return KaliHttpNmapRunner()
    return MockNmapRunner()
