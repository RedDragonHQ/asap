from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from asap.extension_kit.scaffold_agent import (
    ScaffoldError,
    build_spec,
    scaffold_agent,
)


class AgentExtensionKitTests(unittest.TestCase):
    def test_build_spec_normalizes_class_and_defaults(self) -> None:
        spec = build_spec(
            agent_class="evidence",
            name="http_header_collector",
            handle="@ASAP-HTTPHeaders",
        )

        self.assertEqual(spec.agent_class, "evidence_collector")
        self.assertEqual(spec.intent, "collect_evidence")
        self.assertEqual(spec.safety_level, "active")
        self.assertEqual(spec.class_name, "HttpHeaderCollectorAgent")

    def test_build_spec_rejects_non_standard_inputs(self) -> None:
        with self.assertRaises(ScaffoldError):
            build_spec(agent_class="unknown", name="x", handle="@ASAP-X")
        with self.assertRaises(ScaffoldError):
            build_spec(agent_class="evidence", name="BadName", handle="@ASAP-X")
        with self.assertRaises(ScaffoldError):
            build_spec(agent_class="evidence", name="good_name", handle="@Other-X")

    def test_dry_run_returns_registration_snippets_without_writing(self) -> None:
        spec = build_spec(
            agent_class="review_decision",
            name="privacy_reviewer",
            handle="@ASAP-PrivacyReview",
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = scaffold_agent(spec, root=root, dry_run=True)

            self.assertEqual(result.created_paths, [])
            self.assertFalse((root / "asap" / "agents" / "review" / "privacy_reviewer.py").exists())
            self.assertIn('"name": "privacy_reviewer"', result.manifest_snippet)
            self.assertIn("name: privacy_reviewer", result.route_snippet)
            self.assertIn("review_evidence", result.route_snippet or result.summary())

    def test_scaffold_writes_standard_files_and_snippets(self) -> None:
        spec = build_spec(
            agent_class="action_planner",
            name="jira_ticket_planner",
            handle="@ASAP-JiraPlanner",
            description="Plan advisory Jira ticket creation without executing changes.",
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = scaffold_agent(spec, root=root, write_snippets=True)

            agent_file = root / "asap" / "agents" / "remediation" / "jira_ticket_planner.py"
            prompt_file = root / "asap" / "agents" / "remediation" / "prompts" / "jira_ticket_planner.md"
            test_file = root / "asap" / "tests" / "tests_jira_ticket_planner.py"
            manifest_file = root / "asap" / "extension_kit" / "generated" / "jira_ticket_planner.manifest.json"
            route_file = root / "asap" / "extension_kit" / "generated" / "jira_ticket_planner.route.yaml"

            for path in [agent_file, prompt_file, test_file, manifest_file, route_file]:
                self.assertTrue(path.exists(), path)

            agent_source = agent_file.read_text(encoding="utf-8")
            self.assertIn("class JiraTicketPlannerAgent(AgentCore):", agent_source)
            self.assertIn('agent_class = "action_planner"', agent_source)
            self.assertIn('status="blocked"', agent_source)
            self.assertIn("Scaffold placeholder", agent_source)

            prompt_source = prompt_file.read_text(encoding="utf-8")
            self.assertIn("advisory plans only", prompt_source)
            self.assertIn("Do not bypass Leader approval gates", prompt_source)

            manifest_source = manifest_file.read_text(encoding="utf-8")
            self.assertIn('"band_api_key_env": "BAND_JIRA_TICKET_PLANNER_KEY"', manifest_source)

            route_source = route_file.read_text(encoding="utf-8")
            self.assertIn("safety_level: delivery", route_source)
            self.assertIn("requires_approval: false", route_source)
            self.assertIn(manifest_file, result.snippet_paths)

    def test_scaffold_refuses_to_overwrite_without_force(self) -> None:
        spec = build_spec(
            agent_class="delivery_reporter",
            name="sarif_reporter",
            handle="@ASAP-SARIF",
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scaffold_agent(spec, root=root)

            with self.assertRaises(ScaffoldError):
                scaffold_agent(spec, root=root)

            result = scaffold_agent(spec, root=root, force=True)
            self.assertTrue(result.created_paths)


if __name__ == "__main__":
    unittest.main()
