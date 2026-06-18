"""Governed nmap execution for ASAP.

The only supported real scanner path is:
ScanIntent -> deterministic ScanPlan -> compiled NmapCommand -> XML parser -> EvidenceCard.
No LLM output, user text, or raw flags are executable here.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from ..core.protocol import EvidenceCard
from .kali_tools import ToolResult
from .nmap_planner import NmapCommand, ScanPlan, classify_target, is_rfc1918_ip, validate_compiled_nmap_args
from .nmap_runner import get_nmap_runner
from .nmap_xml import NmapRun, NmapXmlError, live_hosts, open_services, parse_nmap_xml, summarize_open_services


@dataclass
class GovernedNmapResult:
    plan_allowed: bool
    executed: bool = False
    blocked_reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    commands_run: list[str] = field(default_factory=list)
    parsed_runs: list[NmapRun] = field(default_factory=list)
    tool_errors: list[str] = field(default_factory=list)
    skipped_commands: list[str] = field(default_factory=list)

    def to_context(self) -> str:
        lines = [
            "Governed nmap execution:",
            f"- plan_allowed: {self.plan_allowed}",
            f"- executed: {self.executed}",
        ]
        if self.blocked_reasons:
            lines.append(f"- blocked_reasons: {'; '.join(self.blocked_reasons)}")
        if self.warnings:
            lines.append(f"- warnings: {'; '.join(self.warnings)}")
        if self.commands_run:
            lines.append("- commands_run:")
            lines.extend(f"  - {command}" for command in self.commands_run)
        if self.skipped_commands:
            lines.append("- skipped_commands:")
            lines.extend(f"  - {command}" for command in self.skipped_commands)
        if self.tool_errors:
            lines.append("- tool_errors:")
            lines.extend(f"  - {error}" for error in self.tool_errors)
        for idx, run in enumerate(self.parsed_runs, start=1):
            lines.append(f"- parsed_run_{idx}: {summarize_open_services(run)}")
        return "\n".join(lines)


def nmap_execution_mode() -> str:
    return os.getenv("ASAP_TOOL_MODE", "mock").strip().lower() or "mock"


def is_nmap_execution_enabled() -> bool:
    return (
        nmap_execution_mode() in {"local", "http"}
        and os.getenv("ASAP_ENABLE_NMAP_EXECUTION", "").strip() == "1"
    )


def assert_safe_compiled_command(command: NmapCommand) -> None:
    if command.target == "<live_hosts>":
        raise ValueError("Placeholder <live_hosts> must be resolved before execution")
    for target in [part.strip() for part in command.target.split(",") if part.strip()]:
        target_type = classify_target(target)
        if command.stage == "host_discovery":
            if target_type not in {"private_ip", "private_cidr", "private_host_list"}:
                raise ValueError(f"Governed host discovery only allows RFC1918 private IP/CIDR/host-list targets, got {target!r}")
        elif not is_rfc1918_ip(target):
            raise ValueError(f"Governed service inventory only allows RFC1918 private IP targets, got {target!r}")
    validate_compiled_nmap_args(command.args)


async def _run_command(command: NmapCommand) -> tuple[ToolResult | None, str | None]:
    try:
        assert_safe_compiled_command(command)
        result = await get_nmap_runner().run(command)
        return result, None
    except Exception as exc:
        return None, f"{command.stage} blocked/failed before execution: {type(exc).__name__}: {exc}"


def _command_with_live_hosts(template: NmapCommand, hosts: list[str]) -> NmapCommand | None:
    private_hosts = [host for host in hosts if is_rfc1918_ip(host)]
    if not private_hosts:
        return None
    return template.model_copy(update={"target": ",".join(private_hosts)})


async def execute_scan_plan(plan: ScanPlan) -> GovernedNmapResult:
    """Execute a safe compiled scan plan only when explicitly enabled."""

    result = GovernedNmapResult(plan_allowed=plan.allowed, blocked_reasons=list(plan.blocked_reasons), warnings=list(plan.warnings))
    if not plan.allowed:
        result.skipped_commands.extend(command.display for command in plan.commands)
        return result
    if not is_nmap_execution_enabled():
        result.warnings.append("Real nmap execution disabled; set ASAP_TOOL_MODE=local or http and ASAP_ENABLE_NMAP_EXECUTION=1 to enable.")
        result.skipped_commands.extend(command.display for command in plan.commands)
        return result

    live: list[str] = []
    for command in plan.commands:
        command_to_run = command
        if command.requires_live_hosts:
            resolved = _command_with_live_hosts(command, live)
            if resolved is None:
                result.skipped_commands.append(f"{command.stage}: no RFC1918 live hosts discovered for service inventory")
                continue
            command_to_run = resolved

        tool_result, error = await _run_command(command_to_run)
        if error:
            result.tool_errors.append(error)
            continue
        assert tool_result is not None
        result.commands_run.append(command_to_run.display)
        result.executed = True
        if not tool_result.ok:
            result.tool_errors.append(f"{command_to_run.stage} returned non-OK result: {tool_result.output[:500]}")
            continue
        try:
            parsed = parse_nmap_xml(tool_result.output)
        except NmapXmlError as exc:
            result.tool_errors.append(f"{command_to_run.stage} XML parse failed: {exc}")
            continue
        result.parsed_runs.append(parsed)
        if command_to_run.stage == "host_discovery":
            live.extend(host for host in live_hosts(parsed) if host not in live)
    return result


def build_nmap_evidence_cards(
    scan_result: GovernedNmapResult,
    *,
    target: str,
    collected_by: str = "evidence_collector",
    starting_index: int = 1,
) -> list[EvidenceCard]:
    """Convert governed nmap output into conservative EvidenceCards."""

    cards: list[EvidenceCard] = []
    next_id = starting_index

    def eid() -> str:
        nonlocal next_id
        value = f"E-NMAP-{next_id}"
        next_id += 1
        return value

    status = "allowed" if scan_result.plan_allowed else "blocked"
    governance_supports = ["scan_policy_applied"]
    if scan_result.plan_allowed:
        governance_supports.append("authorized_scan_boundary")
    else:
        governance_supports.append("scan_blocked_by_policy")
    cards.append(
        EvidenceCard(
            evidence_id=eid(),
            kind="scan_governance",
            observation=f"Governed nmap policy decision for {target}: {status}; execution={scan_result.executed}.",
            source="scan_intent_policy",
            source_quality="direct_observation",
            confidence="high",
            supports=governance_supports,
            does_not_support=["vulnerability_presence", "exploitability", "absence_of_vulnerabilities"],
            raw_excerpt=scan_result.to_context(),
            collected_by=collected_by,
        )
    )

    for run in scan_result.parsed_runs:
        for service in open_services(run):
            banner_parts = [part for part in [service.product, service.version, service.extra_info] if part]
            banner = " ".join(banner_parts) if banner_parts else "no exact product/version banner"
            cards.append(
                EvidenceCard(
                    evidence_id=eid(),
                    kind="network_exposure",
                    observation=(
                        f"Governed nmap observed open {service.protocol.upper()} port {service.port} "
                        f"on {service.host} with service family '{service.service_name or 'unknown'}' ({banner})."
                    ),
                    source="governed_nmap_xml",
                    source_quality="tool_output",
                    confidence="medium",
                    supports=["open_tcp_service_observed", "service_family_hint", "external_or_internal_service_exposure"],
                    does_not_support=["exploitability", "credential_exposure", "confirmed_vulnerability", "cve_applicability"],
                    raw_excerpt=f"{service.host}:{service.port}/{service.protocol} {service.service_label}",
                    risk_claim="Open service exposure requires ownership review, but nmap output alone is not proof of vulnerability.",
                    collected_by=collected_by,
                )
            )

    if scan_result.executed and not any(card.kind == "network_exposure" for card in cards):
        cards.append(
            EvidenceCard(
                evidence_id=eid(),
                kind="scanner_limitations",
                observation="Governed nmap execution completed, but no open services were observed in the parsed XML output.",
                source="governed_nmap_xml",
                source_quality="tool_output",
                confidence="medium",
                supports=["no_open_services_observed_in_safe_profile"],
                does_not_support=["absence_of_vulnerabilities", "complete_asset_inventory", "exploitability_assessment"],
                raw_excerpt=scan_result.to_context(),
                collected_by=collected_by,
            )
        )

    if scan_result.tool_errors:
        cards.append(
            EvidenceCard(
                evidence_id=eid(),
                kind="tool_execution_status",
                observation="One or more governed nmap execution or parsing steps failed; treat this as tool status, not target-state evidence.",
                source="governed_nmap_runner",
                source_quality="direct_observation",
                confidence="high",
                supports=["tool_execution_attempted"],
                does_not_support=["port_closed", "service_absent", "vulnerability_presence", "absence_of_vulnerabilities"],
                raw_excerpt="; ".join(scan_result.tool_errors),
                collected_by=collected_by,
            )
        )

    return cards
