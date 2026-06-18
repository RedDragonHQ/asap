"""ASAP/1 structured message codec for Band chat rooms.

Band rooms are human-readable collaboration spaces, but ASAP agents need a stable
machine-readable protocol. This module encodes existing transport-agnostic ASAP
models into fenced JSON blocks that can be copied through Band and validated back
into Pydantic protocol objects.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import ValidationError

from ..core.protocol import (
    AgentTask,
    ApprovalDecision,
    ApprovalRequest,
    ASAPModel,
    MessageEnvelope,
    WorkerResult,
)

ASAP_BAND_SCHEMA = "asap.band.v1"
WireKind = Literal["AgentTask", "WorkerResult", "MessageEnvelope", "ApprovalRequest", "ApprovalDecision"]

_KIND_TO_MODEL: dict[str, type[ASAPModel]] = {
    "AgentTask": AgentTask,
    "WorkerResult": WorkerResult,
    "MessageEnvelope": MessageEnvelope,
    "ApprovalRequest": ApprovalRequest,
    "ApprovalDecision": ApprovalDecision,
}

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


@dataclass(frozen=True)
class BandWireMessage:
    """Validated ASAP payload extracted from a Band room message."""

    kind: WireKind
    payload: dict[str, Any]
    model: ASAPModel
    raw: dict[str, Any]


def _model_kind(model: ASAPModel) -> WireKind:
    if isinstance(model, AgentTask):
        return "AgentTask"
    if isinstance(model, WorkerResult):
        return "WorkerResult"
    if isinstance(model, MessageEnvelope):
        return "MessageEnvelope"
    if isinstance(model, ApprovalRequest):
        return "ApprovalRequest"
    if isinstance(model, ApprovalDecision):
        return "ApprovalDecision"
    raise TypeError(f"Unsupported ASAP model type: {type(model)!r}")


def _summary_parts(model: ASAPModel, kind: WireKind) -> str:
    data = model.to_dict()
    case_id = data.get("case_id", "unknown")
    sender = data.get("sender") or data.get("requested_by") or data.get("decided_by") or "unknown"
    recipient = data.get("recipient") or "leader"
    identifier = (
        data.get("task_id")
        or data.get("result_id")
        or data.get("message_id")
        or data.get("approval_id")
        or "unknown"
    )
    status = data.get("status")
    status_part = f" status={status}" if status else ""
    return f"ASAP/1 {kind} case={case_id} from={sender} to={recipient} id={identifier}{status_part}"


def encode_model(model: ASAPModel, *, mention: str | None = None) -> str:
    """Encode any supported ASAP protocol object as a Band-friendly text block."""

    kind = _model_kind(model)
    wire = {
        "schema": ASAP_BAND_SCHEMA,
        "kind": kind,
        "payload": model.to_dict(),
    }
    lines: list[str] = []
    if mention:
        lines.append(mention)
    lines.append(_summary_parts(model, kind))
    if isinstance(model, WorkerResult) and model.summary:
        lines.append(f"Summary: {model.summary}")
    lines.append("```json")
    lines.append(json.dumps(wire, indent=2, ensure_ascii=False))
    lines.append("```")
    return "\n".join(lines)


def encode_agent_task(task: AgentTask, *, mention: str | None = None) -> str:
    return encode_model(task, mention=mention)


def encode_worker_result(result: WorkerResult, *, mention: str | None = None) -> str:
    return encode_model(result, mention=mention)


def encode_message_envelope(message: MessageEnvelope, *, mention: str | None = None) -> str:
    return encode_model(message, mention=mention)


def encode_approval_request(request: ApprovalRequest, *, mention: str | None = None) -> str:
    return encode_model(request, mention=mention)


def encode_approval_decision(decision: ApprovalDecision, *, mention: str | None = None) -> str:
    return encode_model(decision, mention=mention)


def _candidate_json_strings(text: str) -> list[str]:
    """Return fenced JSON blocks only.

    ASAP/1 messages in Band must be visibly fenced so humans can distinguish
    machine-readable workflow records from natural-language chat or accidental
    model-authored JSON. CLI/debug callers should use the same fenced form.
    """

    return [match.group(1).strip() for match in _JSON_FENCE_RE.finditer(text)]


def _decode_wire_object(raw: dict[str, Any]) -> BandWireMessage | None:
    if raw.get("schema") != ASAP_BAND_SCHEMA:
        return None
    kind = raw.get("kind")
    if kind not in _KIND_TO_MODEL:
        return None
    payload = raw.get("payload")
    if not isinstance(payload, dict):
        return None
    model_class = _KIND_TO_MODEL[kind]
    try:
        model = model_class.model_validate(payload)
    except ValidationError:
        return None
    return BandWireMessage(kind=kind, payload=payload, model=model, raw=raw)  # type: ignore[arg-type]


def decode_band_messages(text: str) -> list[BandWireMessage]:
    """Extract all valid ASAP/1 wire messages from a Band room message."""

    decoded: list[BandWireMessage] = []
    for candidate in _candidate_json_strings(text):
        try:
            raw = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if not isinstance(raw, dict):
            continue
        message = _decode_wire_object(raw)
        if message is not None:
            decoded.append(message)
    return decoded


def _first_model(text: str, kind: WireKind) -> ASAPModel | None:
    for message in decode_band_messages(text):
        if message.kind == kind:
            return message.model
    return None


def parse_agent_task(text: str) -> AgentTask | None:
    model = _first_model(text, "AgentTask")
    return model if isinstance(model, AgentTask) else None


def parse_worker_result(text: str) -> WorkerResult | None:
    model = _first_model(text, "WorkerResult")
    return model if isinstance(model, WorkerResult) else None


def parse_message_envelope(text: str) -> MessageEnvelope | None:
    model = _first_model(text, "MessageEnvelope")
    return model if isinstance(model, MessageEnvelope) else None


def parse_approval_request(text: str) -> ApprovalRequest | None:
    model = _first_model(text, "ApprovalRequest")
    return model if isinstance(model, ApprovalRequest) else None


def parse_approval_decision(text: str) -> ApprovalDecision | None:
    model = _first_model(text, "ApprovalDecision")
    return model if isinstance(model, ApprovalDecision) else None
