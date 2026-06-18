from __future__ import annotations

import unittest

from dashboard.agent_roster import build_agent_roster


class DashboardAgentRosterTests(unittest.TestCase):
    def test_agent_roster_loads_from_manifest_and_core_cards(self) -> None:
        roster = build_agent_roster()
        names = {agent["name"] for agent in roster}

        self.assertIn("leader", names)
        self.assertIn("evidence_collector", names)
        evidence = next(agent for agent in roster if agent["name"] == "evidence_collector")
        capability_names = {capability["name"] for capability in evidence["capabilities"]}
        self.assertIn("governed_nmap_scan", capability_names)
        self.assertTrue(evidence["configured"])


if __name__ == "__main__":
    unittest.main()
