from __future__ import annotations

import os
import unittest

from asap.agents.evidence.kali_external_scanner import EvidenceCollectorAgent
from asap.core.protocol import AgentTask, TaskScope
from asap.tools import kali_tools


class EvidenceAgentTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.old_llm_mode = os.environ.get("ASAP_LLM_MODE")
        self.old_tool_mode = os.environ.get("ASAP_TOOL_MODE")
        self.old_exec = os.environ.get("ASAP_ENABLE_NMAP_EXECUTION")

    def tearDown(self) -> None:
        self._restore("ASAP_LLM_MODE", self.old_llm_mode)
        self._restore("ASAP_TOOL_MODE", self.old_tool_mode)
        self._restore("ASAP_ENABLE_NMAP_EXECUTION", self.old_exec)

    def _restore(self, key: str, value: str | None) -> None:
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value

    def test_agent_card_advertises_governed_nmap_capability(self) -> None:
        names = {capability.name for capability in EvidenceCollectorAgent().card.capabilities}

        self.assertIn("scan_intent_planning", names)
        self.assertIn("governed_nmap_scan", names)
        self.assertNotIn("tcp_connect_scan", names)

    def test_raw_nmap_wrapper_is_not_exposed_as_agent_tool(self) -> None:
        exposed_tools = {func for _, func in kali_tools.ALL_TOOLS}

        self.assertNotIn(kali_tools.nmap_scan, exposed_tools)
        self.assertNotIn(kali_tools.nmap_scan, {func for _, func in kali_tools.EVIDENCE_TOOLS})

    async def test_mock_private_target_returns_governed_scan_context_without_execution(self) -> None:
        os.environ["ASAP_LLM_MODE"] = "mock"
        os.environ["ASAP_TOOL_MODE"] = "mock"
        os.environ.pop("ASAP_ENABLE_NMAP_EXECUTION", None)
        task = AgentTask(
            case_id="ASAP-EVIDENCE-TEST",
            intent="collect_evidence",
            sender="leader",
            recipient="evidence_collector",
            scope=TaskScope(target="192.168.1.10", notes="safe intranet inventory using governed nmap"),
        )

        result = await EvidenceCollectorAgent().run(task)

        self.assertEqual(result.status, "completed")
        governance_cards = [card for card in result.evidence if card.kind == "scan_governance"]
        self.assertTrue(governance_cards)
        self.assertIn("authorized_scan_boundary", governance_cards[0].supports)
        self.assertIn("- executed: False", governance_cards[0].raw_excerpt or "")

    async def test_public_target_returns_policy_block_context(self) -> None:
        os.environ["ASAP_LLM_MODE"] = "mock"
        os.environ["ASAP_TOOL_MODE"] = "mock"
        task = AgentTask(
            case_id="ASAP-EVIDENCE-PUBLIC",
            intent="collect_evidence",
            sender="leader",
            recipient="evidence_collector",
            scope=TaskScope(target="scanme.nmap.org", notes="non-invasive public review"),
        )

        result = await EvidenceCollectorAgent().run(task)

        governance_cards = [card for card in result.evidence if card.kind == "scan_governance"]
        self.assertTrue(governance_cards)
        self.assertIn("scan_blocked_by_policy", governance_cards[0].supports)
        self.assertIn("vulnerability_presence", governance_cards[0].does_not_support)


if __name__ == "__main__":
    unittest.main()
