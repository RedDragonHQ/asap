"""LangChain tools that expose ASAP deterministic core behavior to Band agents."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING
from uuid import uuid4

from langchain_core.tools import tool

from ..core.protocol import AgentTask, TaskScope
from .band_codec import encode_agent_task

if TYPE_CHECKING:
    from .band import BandAgentRuntime


_TARGET_RE = re.compile(
    r"(?P<target>https?://[^\s，。；;]+|(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}|(?:\d{1,3}\.){3}\d{1,3})"
)


def _extract_target(request: str) -> str | None:
    match = _TARGET_RE.search(request)
    if not match:
        return None
    target = match.group("target").strip().strip("`'\".,，。；;()[]{}")
    if target.startswith("http://") or target.startswith("https://"):
        target = target.split("//", 1)[1].split("/", 1)[0]
    return target or None


def make_asap_run_core_tool(runtime: "BandAgentRuntime"):
    """Create a role-bound tool for executing ASAP/1 protocol messages.

    The tool accepts the exact ASAP/1 fenced JSON block from Band room context. It
    runs the deterministic bridge for this runtime's agent and returns outbound
    ASAP/1 blocks that the online agent should send back to the Band room.
    """

    @tool("asap_run_core")
    async def asap_run_core(asap_message: str) -> str:
        """Run this agent's deterministic ASAP core on an ASAP/1 message.

        Use this when a Band room message contains an ASAP/1 JSON block addressed
        to your role. Pass the complete ASAP/1 block exactly as received. The
        result is one or more outbound ASAP/1 messages to send to Band. Return the
        tool output exactly; it already contains deterministic human-readable
        Summary lines and fenced ASAP/1 JSON blocks.
        """

        outbounds = await runtime.handle_room_message(asap_message)
        marker = f"ASAP-CORE-EXECUTED runtime_agent={runtime.core.name} tool=asap_run_core"
        if not outbounds:
            return f"{marker}\nNo ASAP/1 message addressed to this agent was processed."
        blocks = "\n\n--- ASAP OUTBOUND MESSAGE ---\n\n".join(outbound.text for outbound in outbounds)
        return f"{marker}\n\n{blocks}"

    return asap_run_core


def make_asap_prepare_start_case_tool(runtime: "BandAgentRuntime"):
    """Create a Leader-only tool that turns a human command into ASAP/1.

    The tool does not run the case. It creates a fenced ASAP/1 AgentTask template
    that the Leader agent should immediately pass to ``asap_run_core``.
    """

    @tool("asap_prepare_start_case")
    async def asap_prepare_start_case(request: str, target: str = "", case_id: str = "") -> str:
        """Convert a human security-review request into a fenced ASAP/1 AgentTask.

        Use this only as the Leader when a human writes a natural-language request
        to start a non-invasive ASAP review. If a target is obvious, pass it in the
        target argument; otherwise the tool will try to extract a domain, URL host,
        or IPv4 address from the request. After this returns an ASAP/1 block, call
        asap_run_core with the complete returned AgentTask block.
        """

        marker = f"ASAP-HUMAN-COMMAND-CONVERTED runtime_agent={runtime.core.name} tool=asap_prepare_start_case"
        if runtime.core.name != "leader":
            return f"{marker}\nBlocked: only the Leader may convert human start-case commands."

        resolved_target = target.strip() or _extract_target(request or "")
        if not resolved_target:
            return (
                f"{marker}\n"
                "Blocked: no domain, URL host, or IPv4 target was found. Ask the human for an explicit authorized target."
            )

        task = AgentTask(
            case_id=case_id.strip() or f"ASAP-LIVE-{uuid4().hex[:8]}",
            intent="start_case",
            sender="human",
            recipient="leader",
            scope=TaskScope(
                target=resolved_target,
                description="Non-invasive external security review demo; use safe fixture evidence unless explicit approval expands scope.",
                authorized=True,
                allowed_actions=["dns_lookup", "whois_lookup", "http_header_check"],
                forbidden_actions=["credential_testing", "data_extraction", "destructive_exploit"],
                approval_required_for=["tcp_connect_scan", "active_fingerprinting", "exploit_validation", "configuration_change", "auto_patch"],
                notes=(request or "Human requested an ASAP non-invasive security review.").strip(),
            ),
            inputs={"business_context": "Band hackathon demo, non-invasive authorized review"},
        )
        leader_handle = runtime.directory.handle_for("leader")
        return f"{marker}\n\n{encode_agent_task(task, mention=leader_handle)}"

    return asap_prepare_start_case
