"""Build UI-friendly ASAP dashboard snapshots from Band room data."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any

from asap.core.protocol import AgentTask, ApprovalDecision, ApprovalRequest, MessageEnvelope, WorkerResult
from asap.transports.band_codec import BandWireMessage, decode_band_messages

STAGES = [
    {"key": "created", "label": "Case Created", "agent": "Leader"},
    {"key": "evidence", "label": "Evidence", "agent": "Evidence"},
    {"key": "review", "label": "Review", "agent": "Risk Reviewer"},
    {"key": "remediation", "label": "Remediation", "agent": "Remediation"},
    {"key": "report", "label": "Report", "agent": "Reporter"},
]

AGENT_LABELS = {
    "leader": "Leader",
    "evidence_collector": "Evidence",
    "review_decision": "Risk Reviewer",
    "remediation_advisor": "Remediation",
    "compliance_reporter": "Reporter",
}

RECIPIENT_TO_STAGE = {
    "leader": "created",
    "evidence_collector": "evidence",
    "review_decision": "review",
    "remediation_advisor": "remediation",
    "compliance_reporter": "report",
}

SENDER_TO_STAGE = RECIPIENT_TO_STAGE


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def model_to_dict(value: Any) -> dict[str, Any]:
    if hasattr(value, "to_dict"):
        return value.to_dict()
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", exclude_none=True)
    if isinstance(value, dict):
        return value
    return {}


def obj_get(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def normalize_room(room: Any) -> dict[str, Any]:
    data = model_to_dict(room)
    return {
        "id": data.get("id") or obj_get(room, "id"),
        "title": data.get("title") or data.get("task_id") or data.get("id") or "Untitled Band room",
        "task_id": data.get("task_id"),
        "inserted_at": data.get("inserted_at"),
        "updated_at": data.get("updated_at"),
    }


def normalize_participant(participant: Any) -> dict[str, Any]:
    data = model_to_dict(participant)
    return {
        "id": data.get("id"),
        "name": data.get("name") or data.get("handle") or data.get("id"),
        "handle": data.get("handle"),
        "type": data.get("type"),
        "role": data.get("role"),
        "status": data.get("status"),
    }


def normalize_message(message: Any) -> dict[str, Any]:
    data = model_to_dict(message)
    return {
        "id": data.get("id"),
        "content": data.get("content") or "",
        "message_type": data.get("message_type"),
        "sender_id": data.get("sender_id"),
        "sender_name": data.get("sender_name") or data.get("sender_id") or "unknown",
        "sender_type": data.get("sender_type"),
        "inserted_at": data.get("inserted_at"),
        "updated_at": data.get("updated_at"),
        "metadata": data.get("metadata") or {},
    }


def room_list_snapshot(rooms: Iterable[Any]) -> list[dict[str, Any]]:
    return [normalize_room(room) for room in rooms]


class SnapshotBuilder:
    def __init__(self, room: Any, participants: Iterable[Any], messages: Iterable[Any], *, mode: str = "local_readonly") -> None:
        self.room = normalize_room(room)
        self.participants = [normalize_participant(item) for item in participants]
        self.messages = [normalize_message(item) for item in messages]
        self.mode = mode
        self.case_id = self.room.get("task_id") or self.room.get("id") or "unknown"
        self.target: str | None = None
        self.status = "waiting"
        self.stage = "created"
        self.timeline = [{**stage, "status": "pending", "summary": "Waiting for ASAP/1 activity."} for stage in STAGES]
        self.evidence: list[dict[str, Any]] = []
        self.finding_dossiers: list[dict[str, Any]] = []
        self.review_decisions: list[dict[str, Any]] = []
        self.findings: list[dict[str, Any]] = []
        self.risk_decision: dict[str, Any] | None = None
        self.remediation_plan: dict[str, Any] | None = None
        self.report_claims: list[dict[str, Any]] = []
        self.report_path: str | None = None
        self.approvals: list[dict[str, Any]] = []
        self.transcript: list[dict[str, Any]] = []
        self.traceability: list[dict[str, Any]] = []
        self.cards: list[dict[str, Any]] = []

    def build(self) -> dict[str, Any]:
        for message in self.messages:
            decoded = decode_band_messages(message["content"])
            self.transcript.append(self._transcript_item(message, decoded))
            for wire in decoded:
                self._apply_wire(wire)

        self._build_traceability()
        self._finalize_timeline()
        return {
            "project": "ASAP",
            "mode": self.mode,
            "console": {
                "name": "Case Review Console",
                "safety_mode": "static_snapshot" if self.mode == "sample" else "local_readonly",
                "capabilities": [
                    "Band ASAP/1 transcript parsing",
                    "Governed ScanIntent/nmap evidence",
                    "Adversarial review decisions",
                    "Evidence-to-report traceability",
                ],
            },
            "generated_at": utc_now(),
            "source": {
                "kind": "band_rest_snapshot" if self.mode != "sample" else "sample_fixture",
                "chat_id": self.room.get("id"),
                "room_title": self.room.get("title"),
                "task_id": self.room.get("task_id"),
            },
            "case": {
                "case_id": self.case_id,
                "target": self.target or "unknown",
                "status": self.status,
                "stage": self.stage,
            },
            "participants": self.participants,
            "timeline": self.timeline,
            "evidence": self.evidence,
            "review": {
                "finding_dossiers": self.finding_dossiers,
                "review_decisions": self.review_decisions,
                "findings": self.findings,
                "risk_decision": self.risk_decision,
            },
            "remediation": self.remediation_plan or {"items": [], "notes": "No remediation plan captured yet."},
            "report": {
                "claims": self.report_claims,
                "report_path": self.report_path,
            },
            "approvals": self.approvals,
            "traceability": self.traceability,
            "cards": self.cards,
            "transcript": self.transcript,
        }

    def _transcript_item(self, message: dict[str, Any], decoded: list[BandWireMessage]) -> dict[str, Any]:
        return {
            "id": message.get("id"),
            "sender": message.get("sender_name"),
            "sender_type": message.get("sender_type"),
            "message_type": message.get("message_type"),
            "inserted_at": message.get("inserted_at"),
            "content": message.get("content"),
            "asap": [
                {
                    "kind": wire.kind,
                    "case_id": wire.payload.get("case_id"),
                    "sender": wire.payload.get("sender") or wire.payload.get("requested_by") or wire.payload.get("decided_by"),
                    "recipient": wire.payload.get("recipient") or "leader",
                    "status": wire.payload.get("status"),
                    "summary": wire.payload.get("summary"),
                    "payload": wire.payload,
                }
                for wire in decoded
            ],
        }

    def _apply_wire(self, wire: BandWireMessage) -> None:
        payload = wire.payload
        case_id = payload.get("case_id")
        if case_id:
            self.case_id = case_id

        if isinstance(wire.model, AgentTask):
            self._apply_task(wire.model)
            self._add_task_card(wire.model)
        elif isinstance(wire.model, WorkerResult):
            self._apply_result(wire.model)
            self._add_result_cards(wire.model)
        elif isinstance(wire.model, MessageEnvelope):
            self._set_stage_status(RECIPIENT_TO_STAGE.get(wire.model.recipient, "created"), "active", f"Peer message: {wire.model.intent}")
            self._add_peer_message_card(wire.model)
        elif isinstance(wire.model, ApprovalRequest):
            self.approvals.append(model_to_dict(wire.model))
            self._set_status("needs_approval", "created")
            self._add_approval_card(wire.model)
        elif isinstance(wire.model, ApprovalDecision):
            self.approvals.append(model_to_dict(wire.model))
            self._add_approval_card(wire.model)

    def _append_card(
        self,
        *,
        card_type: str,
        title: str,
        agent: str,
        summary: str,
        chips: list[str] | None = None,
        details: dict[str, Any] | None = None,
        supports: list[str] | None = None,
        does_not_support: list[str] | None = None,
        raw_excerpt: str | None = None,
        items: list[dict[str, Any]] | None = None,
    ) -> None:
        self.cards.append(
            {
                "id": f"card-{len(self.cards) + 1}",
                "type": card_type,
                "title": title,
                "agent": agent,
                "summary": summary,
                "chips": chips or [],
                "details": details or {},
                "supports": supports or [],
                "does_not_support": does_not_support or [],
                "raw_excerpt": raw_excerpt,
                "items": items or [],
            }
        )

    def _add_task_card(self, task: AgentTask) -> None:
        recipient = AGENT_LABELS.get(task.recipient, task.recipient)
        sender = AGENT_LABELS.get(task.sender, task.sender)
        if task.intent == "start_case":
            title = "Human start request accepted"
            summary = f"Leader opened case {task.case_id} for {task.scope.target}."
        else:
            title = f"{sender} assigned {recipient}"
            summary = f"Task intent `{task.intent}` was routed to {recipient}."
        self._append_card(
            card_type="task",
            title=title,
            agent=sender,
            summary=summary,
            chips=[task.intent, task.recipient],
            details={
                "case_id": task.case_id,
                "target": task.scope.target,
                "scope": task.scope.description,
                "allowed_actions": ", ".join(task.scope.allowed_actions),
            },
        )

    def _add_peer_message_card(self, message: MessageEnvelope) -> None:
        self._append_card(
            card_type="message",
            title="Peer clarification message",
            agent=AGENT_LABELS.get(message.sender, message.sender),
            summary=f"{AGENT_LABELS.get(message.sender, message.sender)} sent `{message.intent}` to {AGENT_LABELS.get(message.recipient, message.recipient)}.",
            chips=[message.intent],
            details={"recipient": message.recipient, "requires_leader_ack": message.requires_leader_ack},
        )

    def _add_approval_card(self, approval: ApprovalRequest | ApprovalDecision) -> None:
        data = model_to_dict(approval)
        title = "Approval requested" if isinstance(approval, ApprovalRequest) else "Approval decision recorded"
        self._append_card(
            card_type="approval",
            title=title,
            agent=data.get("requested_by") or data.get("decided_by") or "leader",
            summary=data.get("reason") or data.get("rationale") or data.get("status") or "Approval event recorded.",
            chips=[data.get("status") or data.get("decision") or "approval"],
            details=data,
        )

    def _add_result_cards(self, result: WorkerResult) -> None:
        agent = AGENT_LABELS.get(result.sender, result.sender)
        if result.sender == "evidence_collector":
            self._append_card(
                card_type="result",
                title="Evidence collection completed",
                agent=agent,
                summary=result.summary,
                chips=[result.status, f"{len(result.evidence)} evidence cards"],
            )
            for evidence in result.evidence:
                item = evidence.to_dict()
                title = {
                    "scan_governance": "Governed scan policy decision",
                    "network_exposure": "Network exposure observed",
                    "target_scope": "Target scope confirmed",
                    "tool_execution_status": "Tool execution status",
                    "scanner_limitations": "Scanner limitation recorded",
                }.get(evidence.kind, evidence.kind.replace("_", " ").title())
                self._append_card(
                    card_type="evidence",
                    title=title,
                    agent=agent,
                    summary=evidence.observation,
                    chips=[evidence.evidence_id, evidence.kind, evidence.source_quality, evidence.confidence],
                    details={"source": evidence.source, "risk_claim": evidence.risk_claim},
                    supports=list(evidence.supports),
                    does_not_support=list(evidence.does_not_support),
                    raw_excerpt=evidence.raw_excerpt,
                )
            return

        if result.sender == "review_decision":
            if result.risk_decision:
                self._append_card(
                    card_type="review",
                    title="Overall risk decision",
                    agent=agent,
                    summary=result.risk_decision.rationale,
                    chips=[result.risk_decision.overall_risk, result.status],
                    details={
                        "confirmed_findings": len(result.risk_decision.confirmed_findings),
                        "disputed_findings": len(result.risk_decision.disputed_findings),
                    },
                )
            for decision in result.review_decisions:
                self._append_card(
                    card_type="review",
                    title=f"Review decision for {decision.finding_id}",
                    agent=agent,
                    summary=decision.rationale,
                    chips=[decision.outcome, decision.final_severity, decision.final_confidence],
                    details={"next_action": decision.next_action, "evidence_ids": ", ".join(decision.evidence_ids)},
                )
            return

        if result.sender == "remediation_advisor" and result.remediation_plan:
            items = [item.to_dict() for item in result.remediation_plan.items]
            self._append_card(
                card_type="remediation",
                title="Advisory remediation plan",
                agent=agent,
                summary=result.remediation_plan.notes,
                chips=[result.status, f"{len(items)} items"],
                items=items,
            )
            return

        if result.sender == "compliance_reporter":
            self._append_card(
                card_type="report",
                title="Report generated",
                agent=agent,
                summary=result.summary,
                chips=[result.status, f"{len(result.report_claims)} traceable claims"],
                details={"report_path": result.report_path},
                items=[claim.to_dict() for claim in result.report_claims],
            )
            return

        if result.sender == "leader" and result.recipient == "human":
            self._append_card(
                card_type="closeout",
                title="Case closed by Leader",
                agent=agent,
                summary=result.summary,
                chips=[result.status, "closeout"],
                details={"report_path": result.report_path},
            )
            return

        self._append_card(
            card_type="result",
            title=f"{agent} completed {result.status}",
            agent=agent,
            summary=result.summary,
            chips=[result.status],
        )

    def _apply_task(self, task: AgentTask) -> None:
        if task.scope and task.scope.target:
            self.target = task.scope.target
        stage = RECIPIENT_TO_STAGE.get(task.recipient, "created")
        self._set_stage_status(stage, "active", f"{AGENT_LABELS.get(task.recipient, task.recipient)} assigned: {task.intent}")
        if task.intent == "start_case":
            self._set_stage_status("created", "complete", "Leader accepted scope and started the case.")
            self._set_status("running", "evidence")

    def _apply_result(self, result: WorkerResult) -> None:
        stage = SENDER_TO_STAGE.get(result.sender, "created")
        stage_status = "error" if result.status in {"failed", "rejected"} else "blocked" if result.status in {"blocked", "needs_approval", "needs_more_evidence"} else "complete"
        self._set_stage_status(stage, stage_status, result.summary)

        if result.status in {"failed", "rejected"}:
            self._set_status("failed", stage)
        elif result.status in {"blocked", "needs_approval", "needs_more_evidence"}:
            self._set_status(result.status, stage)
        else:
            self._set_status("running", stage)

        self.evidence.extend(item.to_dict() for item in result.evidence)
        self.finding_dossiers = [item.to_dict() for item in result.finding_dossiers] or self.finding_dossiers
        self.review_decisions = [item.to_dict() for item in result.review_decisions] or self.review_decisions
        self.findings = [item.to_dict() for item in result.findings] or self.findings
        if result.risk_decision:
            self.risk_decision = result.risk_decision.to_dict()
        if result.remediation_plan:
            self.remediation_plan = result.remediation_plan.to_dict()
        if result.report_claims:
            self.report_claims = [item.to_dict() for item in result.report_claims]
        if result.report_path:
            self.report_path = result.report_path
            self._set_status("report_completed", "report")

        if result.approval_request:
            self.approvals.append(result.approval_request.to_dict())
            self._set_status("needs_approval", stage)

    def _set_status(self, status: str, stage: str) -> None:
        if self.status != "failed" or status == "failed":
            self.status = status
        self.stage = stage

    def _set_stage_status(self, key: str, status: str, summary: str) -> None:
        for item in self.timeline:
            if item["key"] == key:
                priority = {"pending": 0, "active": 1, "complete": 2, "blocked": 3, "error": 4}
                if priority[status] >= priority.get(item.get("status", "pending"), 0):
                    item["status"] = status
                    item["summary"] = summary
                return

    def _finalize_timeline(self) -> None:
        if self.evidence:
            self._set_stage_status("evidence", "complete", f"Captured {len(self.evidence)} evidence card(s).")
        if self.review_decisions or self.risk_decision:
            self._set_stage_status("review", "complete", f"Captured {len(self.review_decisions)} review decision(s).")
        if self.remediation_plan and self.remediation_plan.get("items"):
            self._set_stage_status("remediation", "complete", f"Planned {len(self.remediation_plan.get('items', []))} remediation item(s).")
        if self.report_claims or self.report_path:
            self._set_stage_status("report", "complete", f"Generated {len(self.report_claims)} report claim(s).")
            self.status = "report_completed"
            self.stage = "report"

    def _build_traceability(self) -> None:
        evidence_by_id = {item.get("evidence_id"): item for item in self.evidence}
        review_by_finding = {item.get("finding_id"): item for item in self.review_decisions}
        remediation_by_finding = {
            item.get("finding_id"): item for item in (self.remediation_plan or {}).get("items", [])
        }
        self.traceability = []
        for claim in self.report_claims:
            finding_id = claim.get("finding_id")
            self.traceability.append(
                {
                    "claim_id": claim.get("claim_id"),
                    "finding_id": finding_id,
                    "statement": claim.get("statement"),
                    "evidence": [evidence_by_id.get(eid, {"evidence_id": eid}) for eid in claim.get("evidence_ids", [])],
                    "review_decision": review_by_finding.get(finding_id) or {"decision_id": claim.get("review_decision_id")},
                    "remediation": remediation_by_finding.get(finding_id),
                }
            )


def build_case_snapshot(room: Any, participants: Iterable[Any], messages: Iterable[Any], *, mode: str = "local_readonly") -> dict[str, Any]:
    return SnapshotBuilder(room, participants, messages, mode=mode).build()
