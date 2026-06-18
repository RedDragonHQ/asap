"""Local transport for standalone capability tests and offline mesh smoke demos."""
from __future__ import annotations

from pathlib import Path

from ..agents import load_agent_classes
from ..agents.base import AgentCore
from ..core.protocol import AgentTask, AuditEvent, WorkerResult
from ..core.state import LocalTranscript


class LocalTransport:
    """In-process transport that exercises the same protocol without Band."""

    def __init__(self, transcript_path: Path):
        self.transcript = LocalTranscript(transcript_path)
        self.agents: dict[str, AgentCore] = {name: cls() for name, cls in load_agent_classes().items()}

    async def send(self, task: AgentTask) -> WorkerResult:
        agent = self.agents.get(task.recipient)
        if agent is None:
            raise KeyError(f"No local agent registered for {task.recipient!r}")
        self.transcript.append_event(
            AuditEvent(
                case_id=task.case_id,
                actor=task.sender,
                event_type="task_sent",
                summary=f"{task.sender} sent {task.intent} to {task.recipient}",
                payload=task.to_dict(),
            )
        )
        result = await agent.run(task)
        self.transcript.append_result(result)
        for message in result.messages:
            self.transcript.append({"record_type": "message", **message.to_dict()})
        return result
