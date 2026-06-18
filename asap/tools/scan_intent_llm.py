"""Natural-language to ScanIntent mapping.

The LLM output is intentionally non-executable. It is always validated by the
nmap planner policy/compiler before any scan command can exist.
"""
from __future__ import annotations

from ..core.llm import is_llm_enabled, structured_completion
from .nmap_planner import ScanIntent, deterministic_scan_intent, validate_and_compile

SCAN_INTENT_SYSTEM_PROMPT = """\
You map user security-review requests into a constrained ScanIntent schema.

Critical rules:
- Do NOT write shell commands or raw nmap flags.
- Do NOT invent permission. If a request is public, too broad, or aggressive, set profile=blocked_or_needs_approval.
- MVP allows only authorized RFC1918 private IPs, private host lists, and private CIDR ranges up to /24 by default.
- Allowed actions: host_discovery, tcp_top_ports, service_detection_light, optional http_header_check.
- Forbidden actions include credential testing, brute force, exploit validation, NSE vuln/brute/auth/exploit scripts, UDP scans, OS detection, aggressive -A, full -p-, -T5, high min-rate, and data extraction.
- If the user asks for forbidden behavior, include it in forbidden_actions_detected and set needs_confirmation=true.
- Use target_type values: private_ip, private_cidr, private_host_list, public_target, unknown.
- Use profile values: host_discovery, ultra_fast_intranet_inventory, fast_intranet_inventory, safe_intranet_inventory, standard_intranet_inventory, ultra_fast_service_review, fast_service_review, single_host_service_review, standard_service_review, blocked_or_needs_approval.
- Map demo/smoke/超快/极速 requests to ultra_fast_* profiles.
- Map fast/quick/快速/快扫 requests to fast_* profiles.
- Use safe_intranet_inventory or single_host_service_review as standard defaults.
"""

SCAN_INTENT_USER_TEMPLATE = """\
Request:
{request}

Target hint from case scope: {target_hint}

Return a ScanIntent. Remember: this is not executable; policy code will compile safe nmap profiles later.
"""


async def plan_scan_intent(request: str, *, target_hint: str | None = None) -> ScanIntent:
    """Map natural language to ScanIntent, falling back to deterministic parsing."""

    fallback = deterministic_scan_intent(request, target_hint=target_hint)
    if not is_llm_enabled():
        return fallback

    result = await structured_completion(
        system_prompt=SCAN_INTENT_SYSTEM_PROMPT,
        user_prompt=SCAN_INTENT_USER_TEMPLATE.format(request=request, target_hint=target_hint or ""),
        response_model=ScanIntent,
        temperature=0,
        max_retries=1,
    )
    if result is None:
        return fallback

    # Never trust LLM policy fields blindly. The deterministic validator will
    # normalize target type, host count, forbidden actions, and allowed status.
    validated = validate_and_compile(result)
    return validated.intent
