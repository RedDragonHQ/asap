"""Run representative Remediation agent locally."""
from .remediation_advisor import RemediationAdvisorAgent
from ..base import cli_main

cli_main(RemediationAdvisorAgent())
