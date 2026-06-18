"""Governed ScanIntent planning and safe nmap command compilation.

DeepSeek may map natural language into ScanIntent, but it must never author raw
nmap commands. This module is the deterministic policy/compiler boundary for the
MVP intranet exposure-review capability.
"""
from __future__ import annotations

import ipaddress
import re
import shlex
from typing import Literal

from pydantic import BaseModel, Field

TargetType = Literal["private_ip", "private_cidr", "private_host_list", "public_target", "unknown"]
ScanProfile = Literal[
    "host_discovery",
    "ultra_fast_intranet_inventory",
    "fast_intranet_inventory",
    "safe_intranet_inventory",
    "standard_intranet_inventory",
    "ultra_fast_service_review",
    "fast_service_review",
    "single_host_service_review",
    "standard_service_review",
    "blocked_or_needs_approval",
]
RequestedAction = Literal[
    "host_discovery",
    "tcp_top_ports",
    "service_detection_light",
    "http_header_check",
]

RFC1918_NETWORKS = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
]

FORBIDDEN_PATTERNS = {
    "aggressive_scan": re.compile(r"(?<!\S)(?:-A)(?!\S)|aggressive|aggressive scan", re.IGNORECASE),
    "os_detection": re.compile(r"(?<!\S)(?:-O)(?!\S)|os detection|操作系统探测", re.IGNORECASE),
    "full_port_scan": re.compile(r"(?<!\S)(?:-p-)(?!\S)|all ports|全端口", re.IGNORECASE),
    "max_timing": re.compile(r"(?<!\S)(?:-T5)(?!\S)|最快|极速|max speed", re.IGNORECASE),
    "vuln_script_scan": re.compile(r"--script\s+[^\s]*(?:vuln|brute|auth|exploit)|vuln script|漏洞脚本", re.IGNORECASE),
    "credential_testing": re.compile(r"credential|password|brute|爆破|弱口令|登录", re.IGNORECASE),
    "exploit_validation": re.compile(r"exploit|利用|getshell|rce|验证漏洞", re.IGNORECASE),
    "udp_scan": re.compile(r"(?<!\S)(?:-sU)(?!\S)|udp", re.IGNORECASE),
    "high_min_rate": re.compile(r"--min-rate\s+(?:[5-9]\d{3,}|\d{5,})", re.IGNORECASE),
}

ALLOWED_NMAP_FLAGS = {
    "-sn",
    "-sT",
    "-sV",
    "--version-light",
    "-T3",
    "--top-ports",
    "--open",
    "--max-retries",
    "--host-timeout",
    "-oX",
}
NMAP_FLAGS_WITH_VALUES = {"--top-ports", "--max-retries", "--host-timeout", "-oX"}
FORBIDDEN_NMAP_ARGS = {"-A", "-O", "-sU", "-p-", "-T5", "--script", "--min-rate"}
SHELL_META_RE = re.compile(r"[;&|`$<>\\]")

TARGET_RE = re.compile(
    r"(?P<target>"
    r"(?:\d{1,3}\.){3}\d{1,3}(?:\s*,\s*(?:\d{1,3}\.){3}\d{1,3})+"
    r"|(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?"
    r"|(?:https?://)?(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}"
    r")"
)


class ScanIntent(BaseModel):
    """LLM/deterministic structured scan intent.

    This object is not executable. It must pass ScanPolicy validation before the
    system can compile any nmap command.
    """

    request: str = ""
    target: str = Field(description="Single target, CIDR, or comma-separated host list requested by the user")
    target_type: TargetType = "unknown"
    profile: ScanProfile = "blocked_or_needs_approval"
    requested_actions: list[RequestedAction] = Field(default_factory=list)
    max_hosts: int | None = None
    needs_confirmation: bool = True
    forbidden_actions_detected: list[str] = Field(default_factory=list)
    rationale: str = "Intent requires policy validation before any scan command is compiled."
    confidence: Literal["low", "medium", "high"] = "medium"


class NmapCommand(BaseModel):
    """Compiled safe nmap command profile.

    The `args` list is the authoritative representation. `display` is only for
    logs/UI and should not be shell-parsed back into execution.
    """

    stage: Literal["host_discovery", "service_inventory", "single_host_service_review"]
    target: str
    args: list[str]
    description: str
    requires_live_hosts: bool = False

    @property
    def display(self) -> str:
        return " ".join(shlex.quote(part) for part in ["nmap", *self.args, self.target])

    def to_dict(self) -> dict[str, object]:
        data = self.model_dump(mode="json")
        data["display"] = self.display
        return data


class ScanPlan(BaseModel):
    """Policy decision plus compiled commands."""

    intent: ScanIntent
    allowed: bool
    normalized_targets: list[str] = Field(default_factory=list)
    commands: list[NmapCommand] = Field(default_factory=list)
    blocked_reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    def to_context(self) -> str:
        lines = [
            "ScanIntent policy decision:",
            f"- target: {self.intent.target}",
            f"- profile: {self.intent.profile}",
            f"- allowed: {self.allowed}",
        ]
        if self.blocked_reasons:
            lines.append(f"- blocked_reasons: {'; '.join(self.blocked_reasons)}")
        if self.warnings:
            lines.append(f"- warnings: {'; '.join(self.warnings)}")
        if self.commands:
            lines.append("Compiled nmap plan (dry-run):")
            for command in self.commands:
                lines.append(f"- {command.stage}: {command.display}")
        return "\n".join(lines)


def detect_forbidden_actions(text: str) -> list[str]:
    found: list[str] = []
    for name, pattern in FORBIDDEN_PATTERNS.items():
        if pattern.search(text):
            found.append(name)
    return found


def extract_target(text: str) -> str | None:
    match = TARGET_RE.search(text)
    if not match:
        return None
    return _clean_target(match.group("target"))


def deterministic_scan_intent(request: str, *, target_hint: str | None = None) -> ScanIntent:
    """Fallback intent classifier used in mock mode and tests."""

    raw_target = target_hint or extract_target(request) or ""
    target = _clean_target(raw_target)
    forbidden = detect_forbidden_actions(request)
    target_type = classify_target(target)
    max_hosts = estimate_host_count(target) if target else None

    requested_actions: list[RequestedAction] = ["host_discovery", "tcp_top_ports", "service_detection_light"]
    if "header" in request.lower() or "http" in request.lower() or "web" in request.lower():
        requested_actions.append("http_header_check")

    if forbidden or target_type in {"public_target", "unknown"}:
        profile: ScanProfile = "blocked_or_needs_approval"
        needs_confirmation = True
    elif target_type in {"private_cidr", "private_host_list"}:
        profile = _profile_for_inventory_tier(request)
        needs_confirmation = False
    elif target_type == "private_ip":
        profile = _profile_for_single_host_tier(request)
        needs_confirmation = False
    else:
        profile = "blocked_or_needs_approval"
        needs_confirmation = True

    if max_hosts and max_hosts > 256:
        profile = "blocked_or_needs_approval"
        needs_confirmation = True

    return ScanIntent(
        request=request,
        target=target or target_hint or "unknown",
        target_type=target_type,
        profile=profile,
        requested_actions=requested_actions,
        max_hosts=max_hosts,
        needs_confirmation=needs_confirmation,
        forbidden_actions_detected=forbidden,
        rationale="Deterministic fallback classified the request under the ASAP MVP scan policy.",
        confidence="medium" if target else "low",
    )


def classify_target(target: str) -> TargetType:
    targets = split_target_list(target)
    if not targets:
        return "unknown"
    if len(targets) > 1:
        return "private_host_list" if all(is_rfc1918_ip(item) for item in targets) else "public_target"
    value = targets[0]
    if "/" in value:
        try:
            network = ipaddress.ip_network(value, strict=False)
        except ValueError:
            return "unknown"
        return "private_cidr" if is_rfc1918_network(network) else "public_target"
    return "private_ip" if is_rfc1918_ip(value) else "public_target"


def split_target_list(target: str) -> list[str]:
    if not target:
        return []
    return [_clean_target(part) for part in target.split(",") if _clean_target(part)]


def estimate_host_count(target: str) -> int | None:
    targets = split_target_list(target)
    if not targets:
        return None
    if len(targets) > 1:
        return len(targets)
    value = targets[0]
    if "/" in value:
        try:
            network = ipaddress.ip_network(value, strict=False)
        except ValueError:
            return None
        return network.num_addresses
    return 1


def validate_and_compile(intent: ScanIntent, *, max_hosts: int = 256) -> ScanPlan:
    blocked: list[str] = []
    warnings: list[str] = []
    target_type = classify_target(intent.target)
    normalized_targets = split_target_list(intent.target)
    host_count = estimate_host_count(intent.target)

    if target_type == "unknown" or not normalized_targets:
        blocked.append("No valid IP/CIDR/host-list target was found.")
    elif target_type == "public_target":
        blocked.append("MVP scan policy only allows RFC1918 private IP/CIDR targets by default.")

    if host_count is not None and host_count > max_hosts:
        blocked.append(f"Target expands to {host_count} addresses, above MVP limit {max_hosts}.")

    forbidden = sorted(set(intent.forbidden_actions_detected + detect_forbidden_actions(intent.request)))
    if forbidden:
        blocked.append(f"Forbidden scan actions requested: {', '.join(forbidden)}.")

    if intent.needs_confirmation and intent.profile == "blocked_or_needs_approval":
        warnings.append("Intent requested confirmation or maps to a blocked/approval profile.")

    normalized_intent = intent.model_copy(
        update={
            "target_type": target_type,
            "max_hosts": host_count,
            "forbidden_actions_detected": forbidden,
        }
    )
    if blocked:
        return ScanPlan(
            intent=normalized_intent,
            allowed=False,
            normalized_targets=normalized_targets,
            blocked_reasons=blocked,
            warnings=warnings,
        )

    commands = compile_nmap_commands(normalized_intent, normalized_targets)
    return ScanPlan(
        intent=normalized_intent,
        allowed=True,
        normalized_targets=normalized_targets,
        commands=commands,
        warnings=warnings,
    )


def _requested_speed_tier(request: str) -> Literal["ultra_fast", "fast", "standard"]:
    text = request.lower()
    ultra_markers = ["ultra", "超快", "极速", "演示", "demo", "smoke", "smoke test", "秒"]
    fast_markers = ["fast", "quick", "快速", "快扫", "快一点", "尽快"]
    if any(marker in text for marker in ultra_markers):
        return "ultra_fast"
    if any(marker in text for marker in fast_markers):
        return "fast"
    return "standard"


def _profile_for_inventory_tier(request: str) -> ScanProfile:
    tier = _requested_speed_tier(request)
    if tier == "ultra_fast":
        return "ultra_fast_intranet_inventory"
    if tier == "fast":
        return "fast_intranet_inventory"
    return "safe_intranet_inventory"


def _profile_for_single_host_tier(request: str) -> ScanProfile:
    tier = _requested_speed_tier(request)
    if tier == "ultra_fast":
        return "ultra_fast_service_review"
    if tier == "fast":
        return "fast_service_review"
    return "single_host_service_review"


def _service_tier(profile: ScanProfile) -> Literal["ultra_fast", "fast", "standard"]:
    if profile.startswith("ultra_fast"):
        return "ultra_fast"
    if profile.startswith("fast"):
        return "fast"
    return "standard"


def _inventory_tier(profile: ScanProfile) -> Literal["ultra_fast", "fast", "standard"]:
    return _service_tier(profile)


def _service_args_for_tier(tier: Literal["ultra_fast", "fast", "standard"], *, single_host: bool) -> list[str]:
    if tier == "ultra_fast":
        top_ports = "25" if single_host else "20"
        return ["-sT", "-T3", "--top-ports", top_ports, "--open", "--max-retries", "1", "--host-timeout", "15s", "-oX", "-"]
    if tier == "fast":
        top_ports = "100" if single_host else "50"
        return ["-sT", "-T3", "--top-ports", top_ports, "--open", "--max-retries", "1", "--host-timeout", "25s", "-oX", "-"]
    top_ports = "1000" if single_host else "200"
    return ["-sT", "-sV", "--version-light", "-T3", "--top-ports", top_ports, "--open", "--max-retries", "2", "--host-timeout", "60s", "-oX", "-"]


def compile_nmap_commands(intent: ScanIntent, normalized_targets: list[str] | None = None) -> list[NmapCommand]:
    targets = normalized_targets or split_target_list(intent.target)
    target = ",".join(targets) if len(targets) > 1 else targets[0]

    if intent.profile == "host_discovery":
        return [
            NmapCommand(
                stage="host_discovery",
                target=target,
                args=["-sn", "-oX", "-"],
                description="Discover live hosts without port scanning.",
            )
        ]

    target_type = classify_target(target)
    if intent.profile in {"ultra_fast_service_review", "fast_service_review", "single_host_service_review", "standard_service_review"} or target_type == "private_ip":
        tier = _service_tier(intent.profile)
        return [
            NmapCommand(
                stage="single_host_service_review",
                target=target,
                args=_service_args_for_tier(tier, single_host=True),
                description=f"{tier.replace('_', ' ').title()} TCP service review for one private host.",
            )
        ]

    tier = _inventory_tier(intent.profile)
    return [
        NmapCommand(
            stage="host_discovery",
            target=target,
            args=["-sn", "-oX", "-"],
            description="Discover live hosts before service inventory.",
        ),
        NmapCommand(
            stage="service_inventory",
            target="<live_hosts>",
            args=_service_args_for_tier(tier, single_host=False),
            description=f"{tier.replace('_', ' ').title()} service inventory on discovered live hosts.",
            requires_live_hosts=True,
        ),
    ]


def validate_compiled_nmap_args(args: list[str]) -> None:
    """Validate args produced by this compiler before any execution backend sees them."""

    i = 0
    while i < len(args):
        arg = args[i]
        if SHELL_META_RE.search(arg):
            raise ValueError(f"Unsafe shell metacharacter in nmap arg: {arg!r}")
        if arg in FORBIDDEN_NMAP_ARGS:
            raise ValueError(f"Forbidden nmap arg in compiled command: {arg}")
        if arg.startswith("--script") or arg.startswith("--min-rate"):
            raise ValueError(f"Forbidden nmap arg in compiled command: {arg}")
        if arg not in ALLOWED_NMAP_FLAGS:
            previous = args[i - 1] if i > 0 else ""
            if previous not in NMAP_FLAGS_WITH_VALUES:
                raise ValueError(f"Unexpected nmap arg outside allowlist: {arg!r}")
        if arg in NMAP_FLAGS_WITH_VALUES:
            if i + 1 >= len(args):
                raise ValueError(f"Nmap arg {arg} requires a value")
            value = args[i + 1]
            if SHELL_META_RE.search(value):
                raise ValueError(f"Unsafe shell metacharacter in nmap arg value: {value!r}")
            if arg == "-oX" and value != "-":
                raise ValueError("Compiled nmap commands must write XML to stdout with -oX -")
            if arg == "--top-ports" and not value.isdigit():
                raise ValueError("--top-ports value must be numeric in compiled commands")
            if arg == "--max-retries" and not value.isdigit():
                raise ValueError("--max-retries value must be numeric in compiled commands")
            if arg == "--host-timeout" and not re.fullmatch(r"\d+s", value):
                raise ValueError("--host-timeout value must be a seconds duration like 60s")
            if arg != "-oX" and value.startswith("-"):
                raise ValueError(f"Unexpected flag-like value for {arg}: {value!r}")
            i += 2
            continue
        i += 1


def is_rfc1918_ip(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    return any(address in network for network in RFC1918_NETWORKS)


def is_rfc1918_network(network: ipaddress._BaseNetwork) -> bool:
    return any(network.subnet_of(private) for private in RFC1918_NETWORKS)


def _clean_target(target: str) -> str:
    value = target.strip().strip("`'\".，。；;()[]{}")
    if value.startswith("http://") or value.startswith("https://"):
        value = value.split("//", 1)[1].split("/", 1)[0]
    return value
