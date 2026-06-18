"""Base classes for independently useful ASAP agents."""
from __future__ import annotations

import argparse
import asyncio
import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from ..core.protocol import AgentCard, AgentTask, Capability, WorkerResult
from ..core.policy import DEFAULT_POLICY, SafetyPolicy


class AgentCore(ABC):
    """Transport-agnostic capability module.

    Agent cores do not know whether they are invoked by a local test harness,
    Band, or a future enterprise runtime. They only consume `AgentTask` and
    return `WorkerResult`.
    """

    name: str
    handle: str
    description: str
    agent_class: str
    capabilities: list[Capability]

    def __init__(self, policy: SafetyPolicy | None = None) -> None:
        self.policy = policy or DEFAULT_POLICY

    @property
    def card(self) -> AgentCard:
        return AgentCard(
            agent_id=self.name,
            handle=self.handle,
            agent_class=self.agent_class,  # type: ignore[arg-type]
            description=self.description,
            capabilities=self.capabilities,
        )

    @abstractmethod
    async def run(self, task: AgentTask) -> WorkerResult:
        """Run this agent's independent capability for one task."""

    def _result(
        self,
        task: AgentTask,
        *,
        status: str,
        summary: str,
        **kwargs: Any,
    ) -> WorkerResult:
        return WorkerResult(
            case_id=task.case_id,
            task_id=task.task_id,
            sender=self.name,
            recipient="leader",
            status=status,  # type: ignore[arg-type]
            summary=summary,
            **kwargs,
        )


async def run_agent_from_task(agent: AgentCore, task_path: Path) -> WorkerResult:
    payload = json.loads(task_path.read_text(encoding="utf-8"))
    task = AgentTask.model_validate(payload)
    return await agent.run(task)


def cli_main(agent: AgentCore) -> None:
    parser = argparse.ArgumentParser(description=f"Run {agent.name} locally against a task JSON")
    parser.add_argument("--task", required=True, help="Path to AgentTask JSON")
    args = parser.parse_args()

    result = asyncio.run(run_agent_from_task(agent, Path(args.task)))
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
