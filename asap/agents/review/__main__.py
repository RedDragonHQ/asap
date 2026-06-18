"""Run representative Review agent locally."""
from .evidence_sufficiency_reviewer import ReviewDecisionAgent
from ..base import cli_main

cli_main(ReviewDecisionAgent())
