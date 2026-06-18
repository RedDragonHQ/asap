from __future__ import annotations

import unittest

from asap.core.protocol import AgentTask, ApprovalRequest, MessageEnvelope, TaskScope, WorkerResult
from asap.transports.band_codec import (
    decode_band_messages,
    encode_agent_task,
    encode_approval_request,
    encode_message_envelope,
    encode_worker_result,
    parse_agent_task,
    parse_message_envelope,
    parse_worker_result,
)


class BandCodecTests(unittest.TestCase):
    def test_agent_task_round_trip(self) -> None:
        task = AgentTask(
            case_id="ASAP-TEST-001",
            intent="collect_evidence",
            sender="leader",
            recipient="evidence_collector",
            scope=TaskScope(target="scanme.nmap.org"),
            inputs={"requested_evidence": ["dns"]},
        )

        text = encode_agent_task(task, mention="@ASAP-Evidence")
        parsed = parse_agent_task(text)

        self.assertIsNotNone(parsed)
        self.assertEqual(parsed.to_dict(), task.to_dict())

    def test_worker_result_round_trip(self) -> None:
        result = WorkerResult(
            case_id="ASAP-TEST-001",
            task_id="TASK-1",
            sender="evidence_collector",
            recipient="leader",
            status="completed",
            summary="done",
        )

        text = encode_worker_result(result, mention="@ASAP-Leader")
        parsed = parse_worker_result(text)

        self.assertIsNotNone(parsed)
        self.assertEqual(parsed.to_dict(), result.to_dict())

    def test_message_envelope_round_trip(self) -> None:
        message = MessageEnvelope(
            case_id="ASAP-TEST-001",
            sender="evidence_collector",
            recipient="review_decision",
            intent="peer_clarification",
            payload={"question": "Is E3 enough?"},
        )

        text = encode_message_envelope(message, mention="@ASAP-RiskReviewer")
        parsed = parse_message_envelope(text)

        self.assertIsNotNone(parsed)
        self.assertEqual(parsed.to_dict(), message.to_dict())

    def test_approval_request_is_decodable(self) -> None:
        request = ApprovalRequest(
            case_id="ASAP-TEST-001",
            requested_by="review_decision",
            action="exploit_validation",
            reason="High-impact validation requires human approval.",
        )

        text = encode_approval_request(request, mention="@ASAP-Leader")
        messages = decode_band_messages(text)

        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0].kind, "ApprovalRequest")
        self.assertEqual(messages[0].payload, request.to_dict())

    def test_invalid_json_is_ignored(self) -> None:
        self.assertEqual(decode_band_messages("```json\n{not valid}\n```"), [])

    def test_bare_json_is_ignored(self) -> None:
        task = AgentTask(
            case_id="ASAP-TEST-BARE",
            intent="collect_evidence",
            sender="leader",
            recipient="evidence_collector",
            scope=TaskScope(target="scanme.nmap.org"),
        )
        bare = '{"schema":"asap.band.v1","kind":"AgentTask","payload":' + task.model_dump_json() + "}"

        self.assertEqual(decode_band_messages(bare), [])


if __name__ == "__main__":
    unittest.main()
