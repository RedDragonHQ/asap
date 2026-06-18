"""Safe Kali capability wrappers for ASAP evidence agents.

The hackathon demo defaults to mock mode. Real tool execution should only be used
against authorized targets and under Leader-governed scope.
"""
from __future__ import annotations

import os

import httpx
from pydantic import BaseModel, Field

KALI_MCP_BASE = os.getenv("KALI_MCP_BASE", "http://127.0.0.1:8080")


class ToolResult(BaseModel):
    tool: str
    mode: str
    ok: bool
    output: str


async def _call_kali(tool_name: str, **kwargs) -> ToolResult:
    tool_mode = os.getenv("ASAP_TOOL_MODE", "mock")
    if tool_mode == "mock":
        return ToolResult(
            tool=tool_name,
            mode="mock",
            ok=True,
            output=f"[mock:{tool_name}] arguments={kwargs}",
        )
    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(f"{KALI_MCP_BASE}/tools/{tool_name}", json=kwargs)
        return ToolResult(tool=tool_name, mode="http", ok=resp.is_success, output=resp.text)


class NmapInput(BaseModel):
    target: str = Field(description="Authorized IP address, hostname, or CIDR range to scan")
    flags: str = Field(default="-sV -T4", description="Constrained nmap flags")


async def nmap_scan(args: NmapInput) -> str:
    """Low-level raw nmap wrapper.

    Do not expose this directly to agents. ASAP's governed scanner path must use
    tools.governed_nmap so flags come only from the deterministic compiler.
    """

    result = await _call_kali("kali_nmap", target=args.target, flags=args.flags)
    return result.model_dump_json()


class NiktoInput(BaseModel):
    target: str = Field(description="Authorized URL or IP:port")


async def nikto_scan(args: NiktoInput) -> str:
    result = await _call_kali("kali_nikto", target=args.target)
    return result.model_dump_json()


class NucleiInput(BaseModel):
    target: str = Field(description="Authorized URL or IP")
    flags: str = Field(default="-severity medium,high,critical", description="Nuclei filter flags")


async def nuclei_scan(args: NucleiInput) -> str:
    result = await _call_kali("kali_nuclei", target=args.target, flags=args.flags)
    return result.model_dump_json()


class SqlmapInput(BaseModel):
    url: str = Field(description="Authorized target URL with parameters")
    flags: str = Field(default="--batch --level=1", description="Minimal sqlmap validation flags")


async def sqlmap_test(args: SqlmapInput) -> str:
    result = await _call_kali("kali_sqlmap", url=args.url, flags=args.flags)
    return result.model_dump_json()


class GobusterInput(BaseModel):
    domain: str = Field(description="Authorized target URL")
    wordlist: str = Field(default="/usr/share/wordlists/dirb/common.txt", description="Constrained wordlist path")


async def gobuster_enum(args: GobusterInput) -> str:
    result = await _call_kali("kali_gobuster", domain=args.domain, wordlist=args.wordlist)
    return result.model_dump_json()


class SearchsploitInput(BaseModel):
    query: str = Field(description="Software name, version, or CVE")


async def searchsploit_search(args: SearchsploitInput) -> str:
    result = await _call_kali("kali_searchsploit", query=args.query)
    return result.model_dump_json()


class WhoisInput(BaseModel):
    domain: str = Field(description="Domain name to look up")


async def whois_lookup(args: WhoisInput) -> str:
    result = await _call_kali("kali_whois", domain=args.domain)
    return result.model_dump_json()


class DigInput(BaseModel):
    domain: str = Field(description="Domain name to query")
    record_type: str = Field(default="A", description="DNS record type")


async def dig_lookup(args: DigInput) -> str:
    result = await _call_kali("kali_dig", domain=args.domain, record_type=args.record_type)
    return result.model_dump_json()


EVIDENCE_TOOLS = [
    (WhoisInput, whois_lookup),
    (DigInput, dig_lookup),
    (GobusterInput, gobuster_enum),
]

REVIEW_TOOLS = [
    (NiktoInput, nikto_scan),
    (NucleiInput, nuclei_scan),
    (SearchsploitInput, searchsploit_search),
]

VALIDATION_TOOLS = [
    (SqlmapInput, sqlmap_test),
]

ALL_TOOLS = EVIDENCE_TOOLS + REVIEW_TOOLS + VALIDATION_TOOLS
