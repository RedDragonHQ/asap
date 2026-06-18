"""Representative Evidence / Data Collection agent: Kali External Scanner.

LLM-driven: DeepSeek analyzes the target and generates evidence cards.
DNS/WHOIS plus governed ScanIntent/nmap context provide real observations when available.
Falls back to safe fixtures when LLM or tools are unavailable.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from pydantic import BaseModel

from ...core.llm import is_llm_enabled, structured_completion
from ...core.protocol import AgentTask, Capability, EvidenceCard
from ...tools.governed_nmap import build_nmap_evidence_cards, execute_scan_plan
from ...tools.nmap_planner import validate_and_compile
from ...tools.scan_intent_llm import plan_scan_intent
from ..base import AgentCore, cli_main

logger = logging.getLogger(__name__)

EVIDENCE_SYSTEM_PROMPT = """\
You are an evidence collector for a security review workflow. Your role is to \
analyze a target and generate structured EvidenceCards — atomic observations, \
not findings or vulnerability claims.

Rules:
- Observation is not a finding. Never claim a vulnerability.
- Each EvidenceCard must state what it supports and what it does NOT support.
- source_quality must be one of: direct_observation, authenticated_config, \
tool_output, banner, heuristic, llm_inference.
- confidence must be one of: low, medium, high.
- Generic banners cannot support exact_version or cve_applicability.
- Tool output supports service_family_hint, not exploitability.
- ScanIntent/nmap dry-run plans are governance context. Do not invent scan results from a dry-run plan.
- Governed nmap XML observations are authoritative only as tool observations; they still do not prove vulnerability or exploitability.
- Never turn an open port, service banner, or planned command into a confirmed breach/exploit claim.

When tool results are provided, base your evidence cards on the actual data. \
When no tool results are available, generate plausible evidence cards based \
on the target type (domain, IP, URL) and scope, clearly marking source_quality \
as tool_output or banner with appropriate confidence.

Always include at least:
1. A target_scope card confirming the assessment target.
2. One or more cards for network/service exposure observations.
3. A card for HTTP/web presence if applicable.

Generate evidence_id values as E1, E2, E3, etc."""

EVIDENCE_USER_TEMPLATE = """\
Target: {target}
Scope: {description}
Authorized: {authorized}
Allowed actions: {allowed_actions}
Forbidden actions: {forbidden_actions}

{tool_context}

Analyze this target and produce evidence cards. Return them using the respond function."""


class EvidenceCollectorOutput(BaseModel):
    """LLM structured output for evidence collection."""
    evidence_cards: list[EvidenceCard]
    summary: str = "Evidence collection completed."


@dataclass
class CollectedToolContext:
    context_text: str
    deterministic_evidence: list[EvidenceCard]
    tool_errors: list[str]


def _renumber_evidence_cards(cards: list[EvidenceCard]) -> list[EvidenceCard]:
    for idx, card in enumerate(cards, start=1):
        card.evidence_id = f"E{idx}"
    return cards


def _build_scope_card(task: AgentTask) -> EvidenceCard:
    return EvidenceCard(
        evidence_id="E1",
        kind="target_scope",
        observation=f"Assessment target is {task.scope.target}; scope is {task.scope.description}.",
        source="case_brief",
        source_quality="direct_observation",
        confidence="high",
        supports=["target_in_scope", "authorized_review"],
        does_not_support=["vulnerability_presence", "exploitability"],
        collected_by="evidence_collector",
    )


def _build_fixture_cards(task: AgentTask) -> list[EvidenceCard]:
    """Safe fixture fallback when LLM is unavailable."""
    target = task.scope.target
    return [
        _build_scope_card(task),
        EvidenceCard(
            evidence_id="E2",
            kind="network_exposure",
            observation="Demo fixture shows SSH and HTTP services exposed for review.",
            source="safe_fixture:nmap_summary",
            source_quality="tool_output",
            confidence="medium",
            supports=["external_service_exposure", "service_family_hint"],
            does_not_support=["exact_product_version", "cve_applicability", "exploitability"],
            raw_excerpt="22/tcp open ssh; 80/tcp open http",
            risk_claim="External service exposure requires review, but is not itself proof of vulnerability.",
            collected_by="evidence_collector",
        ),
        EvidenceCard(
            evidence_id="E3",
            kind="http_headers",
            observation="HTTP response does not provide a confirmed vulnerable product version.",
            source="safe_fixture:http_headers",
            source_quality="banner",
            confidence="medium",
            supports=["http_service_present"],
            does_not_support=["exact_version", "cve_applicability"],
            raw_excerpt="Server header omitted or generic",
            risk_claim="Insufficient evidence to claim a specific CVE.",
            collected_by="evidence_collector",
        ),
    ]


async def _collect_tool_results(task: AgentTask) -> CollectedToolContext:
    """Build governed scan context and deterministic scanner evidence."""

    target = task.scope.target
    request = task.scope.notes or task.scope.description or f"Review {target} with a safe intranet scan."
    intent = await plan_scan_intent(request, target_hint=target)
    plan = validate_and_compile(intent)
    results: list[str] = [plan.to_context()]
    deterministic_evidence: list[EvidenceCard] = [_build_scope_card(task)]
    tool_errors: list[str] = []

    scan_result = await execute_scan_plan(plan)
    results.append(scan_result.to_context())
    deterministic_evidence.extend(
        build_nmap_evidence_cards(
            scan_result,
            target=target,
            collected_by="evidence_collector",
            starting_index=len(deterministic_evidence) + 1,
        )
    )
    tool_errors.extend(scan_result.tool_errors)

    from ...tools.kali_tools import DigInput, WhoisInput, dig_lookup, whois_lookup

    try:
        dns = await dig_lookup(DigInput(domain=target))
        results.append(f"DNS (dig): {dns}")
    except Exception as e:
        tool_errors.append(f"DNS (dig): failed — {e}")
        results.append(f"DNS (dig): failed — {e}")

    try:
        whois = await whois_lookup(WhoisInput(domain=target))
        results.append(f"WHOIS: {whois}")
    except Exception as e:
        tool_errors.append(f"WHOIS: failed — {e}")
        results.append(f"WHOIS: failed — {e}")

    return CollectedToolContext(
        context_text="Tool results / scan plan:\n" + "\n".join(results),
        deterministic_evidence=_renumber_evidence_cards(deterministic_evidence),
        tool_errors=tool_errors,
    )


class EvidenceCollectorAgent(AgentCore):
    name = "evidence_collector"
    handle = "@ASAP-Evidence"
    agent_class = "evidence_collector"
    description = "Collects scoped facts through DNS/WHOIS and governed ScanIntent/nmap evidence without making final risk claims."
    capabilities = [
        Capability(name="dns_lookup", description="Collect DNS observations", safety_level="passive"),
        Capability(name="whois_lookup", description="Collect registration observations", safety_level="passive"),
        Capability(name="scan_intent_planning", description="Map scan/review requests into non-executable ScanIntent", safety_level="passive"),
        Capability(name="governed_nmap_scan", description="Compile allowlisted nmap profiles and optionally execute XML scans behind policy/env gates", safety_level="active"),
        Capability(name="http_header_check", description="Collect non-invasive HTTP header observations", safety_level="passive"),
    ]

    async def run(self, task: AgentTask):
        self.policy.validate_scope(task.scope)

        collected = await _collect_tool_results(task)
        if is_llm_enabled():
            user_prompt = EVIDENCE_USER_TEMPLATE.format(
                target=task.scope.target,
                description=task.scope.description,
                authorized=task.scope.authorized,
                allowed_actions=", ".join(task.scope.allowed_actions),
                forbidden_actions=", ".join(task.scope.forbidden_actions),
                tool_context=collected.context_text or "No tool results available — generate evidence based on target analysis.",
            )
            result = await structured_completion(
                system_prompt=EVIDENCE_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_model=EvidenceCollectorOutput,
            )
            if result is not None:
                llm_cards = result.evidence_cards
                for card in llm_cards:
                    if not card.collected_by:
                        card.collected_by = self.name
                cards = _renumber_evidence_cards([*collected.deterministic_evidence, *llm_cards])
                logger.info("LLM generated %d evidence cards for %s", len(llm_cards), task.scope.target)
                evidence_highlights = "; ".join(
                    f"{c.evidence_id}({c.kind}): {c.observation[:80]}"
                    for c in cards[:5]
                )
                summary = f"Evidence collected for {task.scope.target}: {len(cards)} cards — {evidence_highlights}"
                return self._result(
                    task,
                    status="completed",
                    summary=summary,
                    evidence=cards,
                )
            logger.warning("LLM returned None; using deterministic scanner evidence")

        cards = collected.deterministic_evidence or _build_fixture_cards(task)
        evidence_highlights = "; ".join(
            f"{c.evidence_id}({c.kind}): {c.observation[:80]}"
            for c in cards[:5]
        )
        return self._result(
            task,
            status="completed",
            summary=f"Evidence collection completed with deterministic governed scanner context: {evidence_highlights}",
            evidence=cards,
        )


if __name__ == "__main__":
    cli_main(EvidenceCollectorAgent())
