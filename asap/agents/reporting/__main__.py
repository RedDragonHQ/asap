"""Run representative Reporting agent locally."""
from .compliance_reporter import ComplianceReporterAgent
from ..base import cli_main

cli_main(ComplianceReporterAgent())
