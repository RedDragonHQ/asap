from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from asap.tools.governed_nmap import build_nmap_evidence_cards, execute_scan_plan
from asap.tools.kali_tools import ToolResult
from asap.tools.nmap_planner import NmapCommand, deterministic_scan_intent, validate_and_compile, validate_compiled_nmap_args


NMAP_XML = """<nmaprun scanner="nmap"><host><status state="up"/><address addr="192.168.1.10"/><ports><port protocol="tcp" portid="22"><state state="open"/><service name="ssh" product="OpenSSH" version="8.9"/></port></ports></host></nmaprun>"""


class GovernedNmapTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.old_tool_mode = os.environ.get("ASAP_TOOL_MODE")
        self.old_exec = os.environ.get("ASAP_ENABLE_NMAP_EXECUTION")

    def tearDown(self) -> None:
        if self.old_tool_mode is None:
            os.environ.pop("ASAP_TOOL_MODE", None)
        else:
            os.environ["ASAP_TOOL_MODE"] = self.old_tool_mode
        if self.old_exec is None:
            os.environ.pop("ASAP_ENABLE_NMAP_EXECUTION", None)
        else:
            os.environ["ASAP_ENABLE_NMAP_EXECUTION"] = self.old_exec

    async def test_execution_disabled_skips_allowed_plan(self) -> None:
        os.environ["ASAP_TOOL_MODE"] = "mock"
        os.environ.pop("ASAP_ENABLE_NMAP_EXECUTION", None)
        plan = validate_and_compile(deterministic_scan_intent("scan 192.168.1.10"))

        result = await execute_scan_plan(plan)

        self.assertTrue(result.plan_allowed)
        self.assertFalse(result.executed)
        self.assertTrue(result.skipped_commands)

    async def test_public_plan_never_executes(self) -> None:
        os.environ["ASAP_TOOL_MODE"] = "http"
        os.environ["ASAP_ENABLE_NMAP_EXECUTION"] = "1"
        plan = validate_and_compile(deterministic_scan_intent("scan example.com"))

        result = await execute_scan_plan(plan)

        self.assertFalse(result.plan_allowed)
        self.assertFalse(result.executed)
        self.assertIn("RFC1918", result.blocked_reasons[0])

    def test_dangerous_args_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            validate_compiled_nmap_args(["-sT", "--script", "vuln", "-oX", "-"])
        with self.assertRaises(ValueError):
            validate_compiled_nmap_args(["-sT", "-p-", "-oX", "-"])
        with self.assertRaises(ValueError):
            validate_compiled_nmap_args(["-sT", "--top-ports", "-p-", "-oX", "-"])

    async def test_fake_xml_execution_becomes_evidence_cards(self) -> None:
        os.environ["ASAP_TOOL_MODE"] = "http"
        os.environ["ASAP_ENABLE_NMAP_EXECUTION"] = "1"
        plan = validate_and_compile(deterministic_scan_intent("scan 192.168.1.10"))

        class FakeRunner:
            async def run(self, command):
                return ToolResult(tool="fake_nmap", mode="http", ok=True, output=NMAP_XML)

        with patch("asap.tools.governed_nmap.get_nmap_runner", return_value=FakeRunner()):
            result = await execute_scan_plan(plan)

        self.assertTrue(result.executed)
        cards = build_nmap_evidence_cards(result, target="192.168.1.10")
        self.assertTrue(any(card.kind == "network_exposure" for card in cards))
        for card in cards:
            self.assertNotIn("confirmed_vulnerability", card.supports)
            if card.kind == "scan_governance":
                self.assertIn("vulnerability_presence", card.does_not_support)
                self.assertIn("authorized_scan_boundary", card.supports)

    async def test_placeholder_live_hosts_never_executes(self) -> None:
        os.environ["ASAP_TOOL_MODE"] = "http"
        os.environ["ASAP_ENABLE_NMAP_EXECUTION"] = "1"
        command = NmapCommand(
            stage="service_inventory",
            target="<live_hosts>",
            args=["-sT", "-sV", "--version-light", "-T3", "--top-ports", "200", "--open", "--max-retries", "2", "--host-timeout", "60s", "-oX", "-"],
            description="bad placeholder",
            requires_live_hosts=False,
        )
        plan = validate_and_compile(deterministic_scan_intent("scan 192.168.1.10"))
        plan = plan.model_copy(update={"commands": [command]})

        result = await execute_scan_plan(plan)

        self.assertFalse(result.executed)
        self.assertTrue(result.tool_errors)


if __name__ == "__main__":
    unittest.main()
