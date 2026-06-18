"""Run representative Leader agent locally."""
from .case_governor import LeaderAgent
from ..base import cli_main

cli_main(LeaderAgent())
