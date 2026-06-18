"""Run representative Evidence agent locally."""
from .kali_external_scanner import EvidenceCollectorAgent
from ..base import cli_main

cli_main(EvidenceCollectorAgent())
