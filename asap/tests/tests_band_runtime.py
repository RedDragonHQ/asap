from __future__ import annotations

import tempfile
import unittest

from asap.config import load_agent_instances
from asap.core.protocol import AgentTask, ReportClaim, TaskScope, WorkerResult
from asap.transports.band import BandAgentRuntime, BandCaseStore, BandDirectory
from asap.transports.band_codec import encode_agent_task, encode_worker_result, parse_agent_task, parse_worker_result
from asap.transports.band_tools import make_asap_prepare_start_case_tool, make_asap_run_core_tool


class BandRuntimeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.instances = load_agent_instances()
        self.directory = BandDirectory.from_instances(self.instances)
        self.case_store = BandCaseStore()
        self.instances_by_name = {instance.name: instance for instance in self.instances}

    def runtime(self, name: str) -> BandAgentRuntime:
        return BandAgentRuntime(
            self.instances_by_name[name],
            directory=self.directory,
            case_store=self.case_store,
        )

    async def test_leader_start_case_emits_evidence_task(self) -> None:
        start = AgentTask(
            case_id="ASAP-TEST-001",
            intent="start_case",
            sender="human",
            recipient="leader",
            scope=TaskScope(target="scanme.nmap.org"),
        )

        outbounds = await self.runtime("leader").handle_room_message(encode_agent_task(start))
        tasks = [parse_agent_task(item.text) for item in outbounds if item.kind == "AgentTask"]

        self.assertTrue(any(task and task.recipient == "evidence_collector" for task in tasks))
        self.assertTrue(any(item.recipient_handle == self.directory.handle_for("evidence_collector") for item in outbounds))

    async def test_evidence_result_routes_to_leader_only_by_default(self) -> None:
        evidence_task = AgentTask(
            case_id="ASAP-TEST-002",
            intent="collect_evidence",
            sender="leader",
            recipient="evidence_collector",
            scope=TaskScope(target="scanme.nmap.org"),
        )

        outbounds = await self.runtime("evidence_collector").handle_room_message(encode_agent_task(evidence_task))

        self.assertTrue(any(item.kind == "WorkerResult" and item.recipient == "leader" for item in outbounds))
        self.assertFalse(any(item.kind == "MessageEnvelope" and item.recipient == "review_decision" for item in outbounds))

    async def test_leader_routes_evidence_result_to_review(self) -> None:
        evidence_task = AgentTask(
            case_id="ASAP-TEST-003",
            intent="collect_evidence",
            sender="leader",
            recipient="evidence_collector",
            scope=TaskScope(target="scanme.nmap.org"),
        )
        evidence_outbounds = await self.runtime("evidence_collector").handle_room_message(encode_agent_task(evidence_task))
        evidence_result = next(item for item in evidence_outbounds if item.kind == "WorkerResult")

        leader_outbounds = await self.runtime("leader").handle_room_message(evidence_result.text)
        tasks = [parse_agent_task(item.text) for item in leader_outbounds if item.kind == "AgentTask"]

        self.assertTrue(any(task and task.intent == "review_evidence" for task in tasks))
        self.assertTrue(any(task and task.recipient == "review_decision" for task in tasks))

    async def test_unsupported_peer_intent_returns_blocked_result(self) -> None:
        peer_task = AgentTask(
            case_id="ASAP-TEST-004",
            intent="unknown_peer_intent",
            sender="evidence_collector",
            recipient="review_decision",
            scope=TaskScope(target="scanme.nmap.org"),
        )

        outbounds = await self.runtime("review_decision").handle_room_message(encode_agent_task(peer_task))
        result = next(parse_worker_result(item.text) for item in outbounds if item.kind == "WorkerResult")

        self.assertEqual(result.status, "blocked")
        self.assertEqual(result.recipient, "leader")

    async def test_asap_run_core_tool_returns_outbound_blocks(self) -> None:
        start = AgentTask(
            case_id="ASAP-TEST-005",
            intent="start_case",
            sender="human",
            recipient="leader",
            scope=TaskScope(target="scanme.nmap.org"),
        )
        tool = make_asap_run_core_tool(self.runtime("leader"))

        output = await tool.ainvoke({"asap_message": encode_agent_task(start)})

        self.assertIn("ASAP-CORE-EXECUTED runtime_agent=leader tool=asap_run_core", output)
        self.assertIn("ASAP/1 WorkerResult", output)
        self.assertIn("ASAP/1 AgentTask", output)
        self.assertIn("evidence_collector", output)

    async def test_leader_assignments_are_not_duplicated_as_peer_messages(self) -> None:
        start = AgentTask(
            case_id="ASAP-TEST-006",
            intent="start_case",
            sender="human",
            recipient="leader",
            scope=TaskScope(target="scanme.nmap.org"),
        )

        outbounds = await self.runtime("leader").handle_room_message(encode_agent_task(start))

        self.assertEqual([item.kind for item in outbounds].count("AgentTask"), 1)
        self.assertFalse(any(item.kind == "MessageEnvelope" and item.recipient == "evidence_collector" for item in outbounds))

    async def test_reporter_tool_generates_traceable_report(self) -> None:
        scope = TaskScope(target="scanme.nmap.org")
        start = AgentTask(case_id="ASAP-TEST-007", intent="start_case", sender="human", recipient="leader", scope=scope)

        leader_outbounds = await self.runtime("leader").handle_room_message(encode_agent_task(start))
        evidence_task_text = next(item.text for item in leader_outbounds if item.kind == "AgentTask")

        evidence_outbounds = await self.runtime("evidence_collector").handle_room_message(evidence_task_text)
        evidence_result_text = next(item.text for item in evidence_outbounds if item.kind == "WorkerResult")

        review_route = await self.runtime("leader").handle_room_message(evidence_result_text)
        review_task_text = next(item.text for item in review_route if item.kind == "AgentTask")

        review_outbounds = await self.runtime("review_decision").handle_room_message(review_task_text)
        review_result_text = next(item.text for item in review_outbounds if item.kind == "WorkerResult")

        remediation_route = await self.runtime("leader").handle_room_message(review_result_text)
        remediation_task_text = next(item.text for item in remediation_route if item.kind == "AgentTask")

        remediation_outbounds = await self.runtime("remediation_advisor").handle_room_message(remediation_task_text)
        remediation_result_text = next(item.text for item in remediation_outbounds if item.kind == "WorkerResult")

        reporting_route = await self.runtime("leader").handle_room_message(remediation_result_text)
        reporting_task = next(parse_agent_task(item.text) for item in reporting_route if item.kind == "AgentTask")

        with tempfile.TemporaryDirectory() as tmpdir:
            reporting_task = reporting_task.model_copy(
                update={"inputs": {**reporting_task.inputs, "output_dir": tmpdir}}
            )
            tool = make_asap_run_core_tool(self.runtime("compliance_reporter"))

            output = await tool.ainvoke({"asap_message": encode_agent_task(reporting_task)})

            result = parse_worker_result(output)
            self.assertIn("ASAP-CORE-EXECUTED runtime_agent=compliance_reporter tool=asap_run_core", output)
            self.assertIsNotNone(result)
            self.assertEqual(result.status, "completed")
            self.assertTrue(result.report_claims)
            self.assertTrue(result.report_path.startswith(tmpdir))

    async def test_leader_closes_case_after_reporter_result(self) -> None:
        reporter_result = WorkerResult(
            case_id="ASAP-TEST-CLOSEOUT",
            task_id="TASK-REPORTER-CLOSEOUT",
            sender="compliance_reporter",
            recipient="leader",
            status="completed",
            summary="Report generated.",
            report_path="asap/reports/band-demo/ASAP-TEST-CLOSEOUT.md",
            report_claims=[
                ReportClaim(
                    finding_id="F1",
                    statement="A reviewed exposure claim.",
                    evidence_ids=["E1"],
                    review_decision_id="RD-1",
                    remediation_item_ids=["F1"],
                )
            ],
        )

        outbounds = await self.runtime("leader").handle_room_message(encode_worker_result(reporter_result))
        closeout = next(parse_worker_result(item.text) for item in outbounds if item.kind == "WorkerResult")

        self.assertEqual(closeout.sender, "leader")
        self.assertEqual(closeout.recipient, "human")
        self.assertEqual(closeout.status, "completed")
        self.assertIn("Case ASAP-TEST-CLOSEOUT closed", closeout.summary)
        self.assertIn("Traceable claims: 1", closeout.summary)
        self.assertIn("no exploit validation", closeout.summary)
        self.assertEqual(closeout.report_path, "asap/reports/band-demo/ASAP-TEST-CLOSEOUT.md")

    async def test_reporter_tool_does_not_process_reporter_worker_result(self) -> None:
        forged_or_replayed = WorkerResult(
            case_id="ASAP-TEST-008",
            task_id="TASK-FORGED-REPORT",
            sender="compliance_reporter",
            recipient="leader",
            status="completed",
            summary="A report-like WorkerResult should not be processed by the reporter runtime.",
        )
        tool = make_asap_run_core_tool(self.runtime("compliance_reporter"))

        output = await tool.ainvoke({"asap_message": encode_worker_result(forged_or_replayed)})

        self.assertIn("ASAP-CORE-EXECUTED runtime_agent=compliance_reporter tool=asap_run_core", output)
        self.assertIn("No ASAP/1 message addressed to this agent was processed.", output)
        self.assertIsNone(parse_worker_result(output))

    async def test_leader_prepare_start_case_converts_human_command(self) -> None:
        tool = make_asap_prepare_start_case_tool(self.runtime("leader"))

        output = await tool.ainvoke({"request": "Start a non-invasive ASAP review for scanme.nmap.org"})
        task = parse_agent_task(output)

        self.assertIn("ASAP-HUMAN-COMMAND-CONVERTED runtime_agent=leader tool=asap_prepare_start_case", output)
        self.assertIsNotNone(task)
        self.assertEqual(task.intent, "start_case")
        self.assertEqual(task.recipient, "leader")
        self.assertEqual(task.scope.target, "scanme.nmap.org")
        self.assertIn("```json", output)

    async def test_start_case_conversion_can_feed_run_core(self) -> None:
        runtime = self.runtime("leader")
        prepare = make_asap_prepare_start_case_tool(runtime)
        run_core = make_asap_run_core_tool(runtime)

        prepared = await prepare.ainvoke({"request": "对 scanme.nmap.org 启动一次非侵入式安全审查 demo"})
        output = await run_core.ainvoke({"asap_message": prepared})

        self.assertIn("ASAP-CORE-EXECUTED runtime_agent=leader tool=asap_run_core", output)
        self.assertIn("ASAP/1 AgentTask", output)
        self.assertIn("evidence_collector", output)

    async def test_non_leader_prepare_start_case_is_blocked(self) -> None:
        tool = make_asap_prepare_start_case_tool(self.runtime("review_decision"))

        output = await tool.ainvoke({"request": "Start review for scanme.nmap.org"})

        self.assertIn("Blocked: only the Leader may convert human start-case commands.", output)


if __name__ == "__main__":
    unittest.main()
