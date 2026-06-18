from __future__ import annotations

import unittest

from asap.tools.nmap_xml import NmapXmlError, live_hosts, open_services, parse_nmap_xml, summarize_open_services


NMAP_XML = """<?xml version="1.0"?>
<nmaprun scanner="nmap" args="nmap -sT -sV -oX - 192.168.1.10">
  <host>
    <status state="up" reason="syn-ack" />
    <address addr="192.168.1.10" addrtype="ipv4" />
    <hostnames><hostname name="router.local" type="PTR" /></hostnames>
    <ports>
      <port protocol="tcp" portid="22">
        <state state="open" />
        <service name="ssh" product="OpenSSH" version="8.9" extrainfo="protocol 2.0" />
      </port>
      <port protocol="tcp" portid="80">
        <state state="closed" />
        <service name="http" />
      </port>
    </ports>
  </host>
</nmaprun>
"""


class NmapXmlTests(unittest.TestCase):
    def test_parse_live_host_and_open_service(self) -> None:
        run = parse_nmap_xml(NMAP_XML)

        self.assertEqual(live_hosts(run), ["192.168.1.10"])
        services = open_services(run)
        self.assertEqual(len(services), 1)
        self.assertEqual(services[0].port, 22)
        self.assertEqual(services[0].service_name, "ssh")
        self.assertIn("OpenSSH", services[0].service_label)

    def test_extracts_xml_from_wrapped_output(self) -> None:
        run = parse_nmap_xml(f"prefix text\n{NMAP_XML}\nsuffix text")
        self.assertIn("192.168.1.10:22/tcp", summarize_open_services(run))

    def test_no_open_ports_is_observation_not_error(self) -> None:
        xml = """<nmaprun><host><status state="up"/><address addr="192.168.1.20"/><ports><port protocol="tcp" portid="443"><state state="filtered"/></port></ports></host></nmaprun>"""
        run = parse_nmap_xml(xml)

        self.assertEqual(live_hosts(run), ["192.168.1.20"])
        self.assertEqual(open_services(run), [])
        self.assertIn("No open services", summarize_open_services(run))

    def test_malformed_or_missing_xml_fails_safely(self) -> None:
        with self.assertRaises(NmapXmlError):
            parse_nmap_xml("no xml here")
        with self.assertRaises(NmapXmlError):
            parse_nmap_xml("<nmaprun><host></nmaprun>")


if __name__ == "__main__":
    unittest.main()
