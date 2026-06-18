"""Band transport and structured bridge for ASAP agent instances.

The business logic lives in AgentCore classes. This module is the Band-facing
runtime adapter that connects those cores to Band's shared rooms and @mentions.

The SDK path (`run`) keeps the remote-agent integration. The bridge path
(`handle_room_message`) gives ASAP a deterministic structured contract that can be
used by tests, manual Band fallback, or future SDK callbacks.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..agents import load_agent_class
from ..agents.base import AgentCore
from ..config import (
    BAND_REST_URL,
    BAND_WS_URL,
    DEEPSEEK_API_KEY,
    DEEPSEEK_BASE_URL,
    AgentInstanceConfig,
    load_agent_instances,
)
from ..core.protocol import AgentTask, MessageEnvelope, TaskScope, WorkerResult
from .band_codec import (
    BandWireMessage,
    decode_band_messages,
    encode_agent_task,
    encode_approval_request,
    encode_message_envelope,
    encode_worker_result,
)
from .band_tools import _extract_target, make_asap_prepare_start_case_tool, make_asap_run_core_tool

PROMPT_PATHS = {
    "leader": "agents/leader/prompts/case_governor.md",
    "evidence_collector": "agents/evidence/prompts/kali_external_scanner.md",
    "review_decision": "agents/review/prompts/evidence_sufficiency_reviewer.md",
    "remediation_advisor": "agents/remediation/prompts/remediation_advisor.md",
    "compliance_reporter": "agents/reporting/prompts/compliance_reporter.md",
}

SUPPORTED_INTENTS = {
    "leader": {"start_case", "handle_worker_result"},
    "evidence_collector": {"collect_evidence", "collect_additional_evidence"},
    "review_decision": {"review_evidence", "peer_clarification"},
    "remediation_advisor": {"plan_remediation"},
    "compliance_reporter": {"generate_report"},
}

def _drop_unsupported_proxy_env() -> None:
    """Remove proxy env vars with schemes httpx/OpenAI clients reject.

    Some local shells export values like `socks://127.0.0.1:7890`. httpx accepts
    `socks5://` when SOCKS support is installed, but rejects the ambiguous
    `socks://` scheme during ChatOpenAI construction. DeepSeek does not require
    this proxy in the local Band demo, so dropping only the unsupported value is
    safer than failing startup.
    """

    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        value = os.environ.get(key, "")
        if value.lower().startswith("socks://"):
            os.environ.pop(key, None)


STRUCTURED_PROTOCOL_PROMPT = """

## ASAP structured collaboration protocol

When a Band room message contains an `ASAP/1` fenced JSON block, treat the JSON
as authoritative data. Do not rewrite IDs, case IDs, recipients, evidence IDs, or
status fields. The canonical transport objects are AgentTask, WorkerResult,
MessageEnvelope, ApprovalRequest, and ApprovalDecision with schema
`asap.band.v1`.

Remote agents should act only on messages addressed to their ASAP recipient name
or Band handle. When an addressed `ASAP/1` block appears, call the
`asap_run_core` tool with the complete block exactly as received, then send the
tool's outbound `ASAP/1` block(s) to the Band room so the shared transcript
remains auditable.

Output rules:
- Plain final text does not reach Band users. To communicate, call the Band platform tool `band_send_message`.
- When you call `asap_run_core`, send exactly the tool result through `band_send_message` and add nothing else. The tool result already contains deterministic Summary lines and fenced ASAP/1 JSON blocks.
- Preserve the `ASAP-CORE-EXECUTED ...` marker returned by `asap_run_core`.
- Never write free-form natural language as workflow output. Human-readable text must come from AgentCore/codec-generated fields such as `Summary:`.
- Never hand-write ASAP/1 JSON. If you did not call `asap_run_core`, do not emit an ASAP/1 JSON payload.
- If you cannot process a message because it lacks a valid fenced ASAP/1 block addressed to your role, use `band_send_message` to ask for a valid fenced ASAP/1 AgentTask and do not include JSON.
- Leader exception: for a human natural-language start request, call `asap_prepare_start_case`, then pass the returned AgentTask block to `asap_run_core`, then send exactly the `asap_run_core` result through `band_send_message`.
"""


def load_prompt(agent_name: str) -> str:
    project_root = Path(__file__).resolve().parents[1]
    rel = PROMPT_PATHS.get(agent_name)
    prompt_path = project_root / rel if rel else None
    if prompt_path and prompt_path.exists():
        return prompt_path.read_text(encoding="utf-8") + STRUCTURED_PROTOCOL_PROMPT
    return (
        "You are an ASAP agent. Follow the structured protocol and return critical state to the Leader."
        + STRUCTURED_PROTOCOL_PROMPT
    )


@dataclass(frozen=True)
class BandOutboundMessage:
    """A Band room message the runtime wants to publish or copy into Band."""

    recipient: str
    recipient_handle: str | None
    kind: str
    text: str
    case_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "recipient": self.recipient,
            "recipient_handle": self.recipient_handle,
            "kind": self.kind,
            "case_id": self.case_id,
            "text": self.text,
        }


@dataclass(frozen=True)
class BandDirectory:
    """Map ASAP agent names to Band handles from the manifest."""

    handles_by_name: dict[str, str]

    @classmethod
    def from_instances(cls, instances: list[AgentInstanceConfig]) -> "BandDirectory":
        return cls({instance.name: instance.handle for instance in instances})

    @classmethod
    def load(cls, manifest_path: Path | None = None) -> "BandDirectory":
        return cls.from_instances(load_agent_instances(manifest_path))

    def handle_for(self, agent_name: str) -> str | None:
        return self.handles_by_name.get(agent_name)


@dataclass
class BandCaseRecord:
    scope: TaskScope | None = None
    tasks: dict[str, dict[str, Any]] = field(default_factory=dict)
    results: list[dict[str, Any]] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    finding_dossiers: list[dict[str, Any]] = field(default_factory=list)
    review_decisions: list[dict[str, Any]] = field(default_factory=list)
    findings: list[dict[str, Any]] = field(default_factory=list)
    risk_decision: dict[str, Any] | None = None
    remediation_plan: dict[str, Any] | None = None
    report_claims: list[dict[str, Any]] = field(default_factory=list)
    report_path: str | None = None
    transcript: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class BandCaseStore:
    """Small in-memory case context store for bridge-mode routing."""

    records: dict[str, BandCaseRecord] = field(default_factory=dict)

    def _record(self, case_id: str) -> BandCaseRecord:
        return self.records.setdefault(case_id, BandCaseRecord())

    def remember_task(self, task: AgentTask) -> None:
        record = self._record(task.case_id)
        record.scope = task.scope
        record.tasks[task.task_id] = task.to_dict()
        record.transcript.append(
            {
                "record_type": "task",
                "case_id": task.case_id,
                "task_id": task.task_id,
                "sender": task.sender,
                "recipient": task.recipient,
                "intent": task.intent,
            }
        )

    def remember_result(self, result: WorkerResult) -> None:
        record = self._record(result.case_id)
        result_dict = result.to_dict()
        record.results.append(result_dict)
        if result.evidence:
            record.evidence.extend(item.to_dict() for item in result.evidence)
        if result.finding_dossiers:
            record.finding_dossiers = [item.to_dict() for item in result.finding_dossiers]
        if result.review_decisions:
            record.review_decisions = [item.to_dict() for item in result.review_decisions]
        if result.findings:
            record.findings = [item.to_dict() for item in result.findings]
        if result.risk_decision:
            record.risk_decision = result.risk_decision.to_dict()
        if result.remediation_plan:
            record.remediation_plan = result.remediation_plan.to_dict()
        if result.report_claims:
            record.report_claims = [item.to_dict() for item in result.report_claims]
        if result.report_path:
            record.report_path = result.report_path
        record.transcript.append(
            {
                "record_type": "worker_result",
                "case_id": result.case_id,
                "task_id": result.task_id,
                "sender": result.sender,
                "recipient": result.recipient,
                "status": result.status,
                "summary": result.summary,
            }
        )

    def scope_for(self, case_id: str) -> TaskScope:
        record = self._record(case_id)
        if record.scope is not None:
            return record.scope
        return TaskScope(target=f"case:{case_id}", notes="Scope recovered from a Band worker result without original task context.")

    def context_for(self, case_id: str) -> dict[str, Any]:
        record = self._record(case_id)
        return {
            "scope": record.scope.to_dict() if record.scope else None,
            "tasks": record.tasks,
            "results": record.results,
            "evidence": record.evidence,
            "finding_dossiers": record.finding_dossiers,
            "review_decisions": record.review_decisions,
            "findings": record.findings,
            "risk_decision": record.risk_decision,
            "remediation_plan": record.remediation_plan,
            "report_claims": record.report_claims,
            "report_path": record.report_path,
            "transcript": record.transcript,
        }


class DeterministicASAPAdapter:
    """Band SDK adapter that routes messages directly to ASAP AgentCore.

    This avoids the live-demo failure mode where an online LLM agent roleplays a
    protocol message instead of calling the deterministic core. Human-readable
    output still exists, but it is generated by the core/codec and sent through
    Band's platform tool.
    """

    def __init__(self, runtime: Any) -> None:
        self.runtime = runtime
        self.agent_name = ""
        self.agent_description = ""

    async def on_started(self, agent_name: str, agent_description: str) -> None:
        self.agent_name = agent_name
        self.agent_description = agent_description

    async def on_cleanup(self, room_id: str) -> None:
        del room_id

    async def on_event(self, inp: Any) -> None:
        await self.on_message(
            msg=inp.msg,
            tools=inp.tools,
            history=inp.history,
            participants_msg=inp.participants_msg,
            contacts_msg=inp.contacts_msg,
            is_session_bootstrap=inp.is_session_bootstrap,
            room_id=inp.room_id,
        )

    async def on_message(
        self,
        msg: Any,
        tools: Any,
        history: Any,
        participants_msg: str | None,
        contacts_msg: str | None,
        *,
        is_session_bootstrap: bool,
        room_id: str,
    ) -> None:
        del history, participants_msg, contacts_msg, is_session_bootstrap
        text = msg.content or ""
        outbounds = await self.runtime.handle_room_message(text, sender_handle=msg.sender_id, room_id=room_id)

        if not outbounds and self.runtime.core.name == "leader" and msg.sender_type != "Agent":
            outbounds = await self.runtime.handle_human_start_request(text)

        own_handle = self.runtime.directory.handle_for(self.runtime.core.name)
        for outbound in outbounds:
            if outbound.recipient == self.runtime.core.name or outbound.recipient_handle == own_handle:
                continue
            mentions = [outbound.recipient_handle] if outbound.recipient_handle else None
            await tools.send_message(outbound.text, mentions=mentions)


class LockedLLMASAPAdapter(DeterministicASAPAdapter):
    """Locked LLM shell around deterministic ASAP core.

    The LLM is used only at the human Leader entry boundary for narrow intent and
    target extraction. ASAP/1 protocol messages still bypass the LLM and go
    directly to AgentCore.
    """

    async def on_message(
        self,
        msg: Any,
        tools: Any,
        history: Any,
        participants_msg: str | None,
        contacts_msg: str | None,
        *,
        is_session_bootstrap: bool,
        room_id: str,
    ) -> None:
        del history, participants_msg, contacts_msg, is_session_bootstrap
        text = msg.content or ""
        outbounds = await self.runtime.handle_room_message(text, sender_handle=msg.sender_id, room_id=room_id)

        if not outbounds and self.runtime.core.name == "leader" and msg.sender_type != "Agent":
            outbounds = await self.runtime.handle_human_start_request_with_llm(text)

        await self._send_outbounds(outbounds, tools)

    async def _send_outbounds(self, outbounds: list[BandOutboundMessage], tools: Any) -> None:
        own_handle = self.runtime.directory.handle_for(self.runtime.core.name)
        for outbound in outbounds:
            if outbound.recipient == self.runtime.core.name or outbound.recipient_handle == own_handle:
                continue
            mentions = [outbound.recipient_handle] if outbound.recipient_handle else None
            await tools.send_message(outbound.text, mentions=mentions)


class BandAgentRuntime:
    """Create a Band SDK runtime for one configured ASAP agent instance."""

    def __init__(
        self,
        instance: AgentInstanceConfig,
        *,
        directory: BandDirectory | None = None,
        case_store: BandCaseStore | None = None,
    ):
        self.instance = instance
        self.core: AgentCore = load_agent_class(instance.name)()
        self.directory = directory or BandDirectory.load()
        self.case_store = case_store or BandCaseStore()

    def langchain_tools(self) -> list[Any]:
        tools = [make_asap_run_core_tool(self)]
        if self.core.name == "leader":
            tools.append(make_asap_prepare_start_case_tool(self))
        return tools

    def create_sdk_agent(self) -> Any:
        """Create the Band SDK Agent.

        Imports are intentionally lazy so local tests do not require the Band SDK.
        The online runtime uses a deterministic adapter rather than an LLM adapter:
        AgentCore owns protocol execution; Band is the transport.
        """
        if not self.instance.band_agent_id or not self.instance.band_api_key:
            raise RuntimeError(
                f"Missing Band credentials for {self.instance.name}. "
                f"Set {self.instance.band_agent_id_env} and {self.instance.band_api_key_env}."
            )

        try:
            from band import Agent
        except ModuleNotFoundError:  # pragma: no cover - compatibility with older SDK docs
            from thenvoi import Agent

        _drop_unsupported_proxy_env()
        adapter_name = os.getenv("ASAP_BAND_ADAPTER", "locked_llm").strip().lower()
        adapter = DeterministicASAPAdapter(self) if adapter_name == "deterministic" else LockedLLMASAPAdapter(self)
        return Agent.create(
            adapter=adapter,
            agent_id=self.instance.band_agent_id,
            api_key=self.instance.band_api_key,
            ws_url=BAND_WS_URL,
            rest_url=BAND_REST_URL,
        )

    async def run(self) -> None:
        agent = self.create_sdk_agent()
        await agent.run()

    async def run_core_from_json(self, payload: str) -> str:
        """Utility for custom integrations: run core protocol from a JSON payload."""
        task = AgentTask.model_validate(json.loads(payload))
        result = await self.core.run(task)
        return json.dumps(result.to_dict(), ensure_ascii=False)

    async def handle_human_start_request_with_llm(self, text: str) -> list[BandOutboundMessage]:
        """Use a locked LLM shell to parse human intent, then run deterministic core."""

        if self.core.name != "leader":
            return []
        target = await self._locked_llm_extract_start_target(text)
        if not target:
            target = _extract_target(text)
        return await self.handle_human_start_request(text, target_override=target)

    async def _locked_llm_extract_start_target(self, text: str) -> str | None:
        """Extract only a target for a start_case request; never author workflow output."""

        if not DEEPSEEK_API_KEY:
            return None
        try:
            from langchain_openai import ChatOpenAI

            _drop_unsupported_proxy_env()
            llm = ChatOpenAI(
                model="deepseek-chat",
                base_url=DEEPSEEK_BASE_URL,
                api_key=DEEPSEEK_API_KEY,
                temperature=0,
            )
            response = await llm.ainvoke(
                [
                    (
                        "system",
                        "You are a locked ASAP intent parser. Return only compact JSON. "
                        "Do not write ASAP/1, evidence, review, remediation, report claims, or prose. "
                        "Schema: {\"intent\":\"start_case\"|\"other\",\"target\":string|null}.",
                    ),
                    ("user", text),
                ]
            )
            content = str(getattr(response, "content", "") or "").strip()
            start = content.find("{")
            end = content.rfind("}")
            if start < 0 or end < start:
                return None
            data = json.loads(content[start : end + 1])
            if data.get("intent") != "start_case":
                return None
            target = data.get("target")
            return str(target).strip() if target else None
        except Exception:
            return None

    async def handle_human_start_request(self, text: str, *, target_override: str | None = None) -> list[BandOutboundMessage]:
        """Convert a human Leader mention into a deterministic start_case task."""

        if self.core.name != "leader":
            return []
        target = target_override or _extract_target(text)
        if not target:
            return [
                BandOutboundMessage(
                    recipient="human",
                    recipient_handle=None,
                    kind="Clarification",
                    text="Please provide an explicit authorized domain, URL host, or IPv4 target for the ASAP review.",
                )
            ]
        task = AgentTask(
            case_id=f"ASAP-LIVE-{uuid4().hex[:8]}",
            intent="start_case",
            sender="human",
            recipient="leader",
            scope=TaskScope(
                target=target,
                description="Non-invasive external security review demo; use safe fixture evidence unless explicit approval expands scope.",
                authorized=True,
                allowed_actions=["dns_lookup", "whois_lookup", "http_header_check"],
                forbidden_actions=["credential_testing", "data_extraction", "destructive_exploit"],
                approval_required_for=["tcp_connect_scan", "active_fingerprinting", "exploit_validation", "configuration_change", "auto_patch"],
                notes=text.strip() or "Human requested an ASAP non-invasive security review.",
            ),
            inputs={"business_context": "Band hackathon demo, non-invasive authorized review"},
        )
        return await self.handle_agent_task(task)

    async def handle_room_message(
        self,
        text: str,
        *,
        sender_handle: str | None = None,
        room_id: str | None = None,
    ) -> list[BandOutboundMessage]:
        """Process one Band room message and return outbound Band messages.

        This pure-Python bridge is the deterministic core used by tests and by
        manual/stdio fallback modes. Future SDK callbacks can call this method
        directly after extracting the room message text.
        """

        del sender_handle, room_id  # Reserved for future SDK callback metadata.
        outbounds: list[BandOutboundMessage] = []
        for wire in decode_band_messages(text):
            outbounds.extend(await self._handle_wire_message(wire))
        return outbounds

    async def _handle_wire_message(self, wire: BandWireMessage) -> list[BandOutboundMessage]:
        if isinstance(wire.model, AgentTask):
            if wire.model.recipient != self.core.name:
                return []
            return await self.handle_agent_task(wire.model)
        if isinstance(wire.model, WorkerResult):
            if self.core.name != "leader" and wire.model.recipient != self.core.name:
                return []
            return await self.handle_worker_result(wire.model)
        if isinstance(wire.model, MessageEnvelope):
            if wire.model.recipient != self.core.name:
                return []
            return await self.handle_message_envelope(wire.model)
        return []

    async def handle_agent_task(self, task: AgentTask) -> list[BandOutboundMessage]:
        self.case_store.remember_task(task)
        supported = SUPPORTED_INTENTS.get(self.core.name)
        if supported is not None and task.intent not in supported:
            result = WorkerResult(
                case_id=task.case_id,
                task_id=task.task_id,
                sender=self.core.name,
                recipient="leader",
                status="blocked",
                summary=f"{self.core.name} does not support Band intent {task.intent!r}.",
                blocker="Unsupported Band bridge intent",
            )
            self.case_store.remember_result(result)
            return self.format_result_outbounds(result)
        try:
            result = await self.core.run(task)
        except Exception as exc:  # pragma: no cover - defensive bridge guard
            result = WorkerResult(
                case_id=task.case_id,
                task_id=task.task_id,
                sender=self.core.name,
                recipient="leader",
                status="failed",
                summary=f"{self.core.name} failed while handling {task.intent}: {exc}",
                blocker=type(exc).__name__,
            )
        self.case_store.remember_result(result)
        return self.format_result_outbounds(result)

    async def handle_worker_result(self, result: WorkerResult) -> list[BandOutboundMessage]:
        self.case_store.remember_result(result)
        if self.core.name != "leader":
            return []
        leader_task = AgentTask(
            case_id=result.case_id,
            intent="handle_worker_result",
            sender=result.sender,
            recipient="leader",
            scope=self.case_store.scope_for(result.case_id),
            inputs={
                "worker_result": result.to_dict(),
                "status": result.status,
                "case_context": self.case_store.context_for(result.case_id),
            },
            context_refs=[result.result_id],
        )
        return await self.handle_agent_task(leader_task)

    async def handle_message_envelope(self, message: MessageEnvelope) -> list[BandOutboundMessage]:
        scope = self.case_store.scope_for(message.case_id)
        task = AgentTask(
            case_id=message.case_id,
            intent=message.intent,
            sender=message.sender,
            recipient=message.recipient,
            scope=scope,
            inputs=message.payload,
            context_refs=[message.message_id],
        )
        return await self.handle_agent_task(task)

    def format_result_outbounds(self, result: WorkerResult) -> list[BandOutboundMessage]:
        outbounds: list[BandOutboundMessage] = []
        result_recipient = result.recipient or "leader"
        result_handle = self.directory.handle_for(result_recipient)
        outbounds.append(
            BandOutboundMessage(
                recipient=result_recipient,
                recipient_handle=result_handle,
                kind="WorkerResult",
                case_id=result.case_id,
                text=encode_worker_result(result, mention=result_handle),
            )
        )
        for task in result.next_tasks:
            self.case_store.remember_task(task)
            handle = self.directory.handle_for(task.recipient)
            outbounds.append(
                BandOutboundMessage(
                    recipient=task.recipient,
                    recipient_handle=handle,
                    kind="AgentTask",
                    case_id=task.case_id,
                    text=encode_agent_task(task, mention=handle),
                )
            )
        for message in result.messages:
            handle = self.directory.handle_for(message.recipient)
            outbounds.append(
                BandOutboundMessage(
                    recipient=message.recipient,
                    recipient_handle=handle,
                    kind="MessageEnvelope",
                    case_id=message.case_id,
                    text=encode_message_envelope(message, mention=handle),
                )
            )
        if result.approval_request:
            handle = self.directory.handle_for("leader")
            outbounds.append(
                BandOutboundMessage(
                    recipient="leader",
                    recipient_handle=handle,
                    kind="ApprovalRequest",
                    case_id=result.case_id,
                    text=encode_approval_request(result.approval_request, mention=handle),
                )
            )
        return outbounds
