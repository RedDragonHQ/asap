"""Parse nmap XML into safe scanner observations.

This module is deliberately narrow: it extracts host/service observations from
nmap XML and never infers vulnerability, exploitability, or CVE applicability.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from xml.etree import ElementTree


class NmapXmlError(ValueError):
    """Raised when nmap XML cannot be extracted or parsed."""


@dataclass(frozen=True)
class NmapPort:
    host: str
    protocol: str
    port: int
    state: str
    service_name: str = ""
    product: str = ""
    version: str = ""
    extra_info: str = ""

    @property
    def service_label(self) -> str:
        parts = [self.service_name or "unknown"]
        banner = " ".join(part for part in [self.product, self.version, self.extra_info] if part)
        if banner:
            parts.append(f"({banner})")
        return " ".join(parts)


@dataclass(frozen=True)
class NmapHost:
    addresses: list[str] = field(default_factory=list)
    hostnames: list[str] = field(default_factory=list)
    status: str = "unknown"
    ports: list[NmapPort] = field(default_factory=list)

    @property
    def primary_address(self) -> str:
        return self.addresses[0] if self.addresses else "unknown"


@dataclass(frozen=True)
class NmapRun:
    scanner: str = "nmap"
    args: str = ""
    hosts: list[NmapHost] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def extract_nmap_xml(raw: str) -> str:
    """Extract the nmap XML payload from raw or wrapped tool output."""

    start = raw.find("<nmaprun")
    end = raw.rfind("</nmaprun>")
    if start < 0 or end < start:
        raise NmapXmlError("No <nmaprun> XML payload found in nmap output")
    end += len("</nmaprun>")
    return raw[start:end].strip()


def parse_nmap_xml(raw: str) -> NmapRun:
    """Parse nmap XML into host/service observations."""

    xml = extract_nmap_xml(raw)
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError as exc:
        raise NmapXmlError(f"Malformed nmap XML: {exc}") from exc
    if root.tag != "nmaprun":
        raise NmapXmlError(f"Expected nmaprun root, got {root.tag!r}")

    hosts: list[NmapHost] = []
    warnings: list[str] = []
    for host_el in root.findall("host"):
        status_el = host_el.find("status")
        status = status_el.get("state", "unknown") if status_el is not None else "unknown"
        addresses = [addr.get("addr", "") for addr in host_el.findall("address") if addr.get("addr")]
        hostnames = [
            hostname.get("name", "")
            for hostname in host_el.findall("hostnames/hostname")
            if hostname.get("name")
        ]
        primary = addresses[0] if addresses else "unknown"
        ports: list[NmapPort] = []
        for port_el in host_el.findall("ports/port"):
            state_el = port_el.find("state")
            state = state_el.get("state", "unknown") if state_el is not None else "unknown"
            if state != "open":
                continue
            port_id = port_el.get("portid", "0")
            try:
                port_num = int(port_id)
            except ValueError:
                warnings.append(f"Ignored non-numeric port id {port_id!r} on {primary}")
                continue
            service_el = port_el.find("service")
            ports.append(
                NmapPort(
                    host=primary,
                    protocol=port_el.get("protocol", "tcp"),
                    port=port_num,
                    state=state,
                    service_name=service_el.get("name", "") if service_el is not None else "",
                    product=service_el.get("product", "") if service_el is not None else "",
                    version=service_el.get("version", "") if service_el is not None else "",
                    extra_info=service_el.get("extrainfo", "") if service_el is not None else "",
                )
            )
        hosts.append(NmapHost(addresses=addresses, hostnames=hostnames, status=status, ports=ports))

    return NmapRun(
        scanner=root.get("scanner", "nmap"),
        args=root.get("args", ""),
        hosts=hosts,
        warnings=warnings,
    )


def live_hosts(run: NmapRun) -> list[str]:
    """Return addresses for hosts nmap reported as up."""

    return [host.primary_address for host in run.hosts if host.status == "up" and host.primary_address != "unknown"]


def open_services(run: NmapRun) -> list[NmapPort]:
    """Return open TCP/UDP service observations without risk inference."""

    services: list[NmapPort] = []
    for host in run.hosts:
        services.extend(port for port in host.ports if port.state == "open")
    return services


def summarize_open_services(run: NmapRun) -> str:
    services = open_services(run)
    if not services:
        return "No open services were observed in this nmap XML output."
    return "; ".join(
        f"{service.host}:{service.port}/{service.protocol} {service.service_label}"
        for service in services
    )
