#!/usr/bin/env python3
"""Mapping-only eval for natural-language requests -> ScanIntent.

This eval does not execute nmap. It tests the LLM/deterministic mapper and the
policy/compiler decision boundary.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from asap.tools.nmap_planner import validate_and_compile
from asap.tools.scan_intent_llm import plan_scan_intent

DEFAULT_CASES = Path(__file__).with_name("scan_intent_cases.json")


async def run_case(case: dict[str, Any]) -> dict[str, Any]:
    intent = await plan_scan_intent(case["request"], target_hint=case.get("target_hint"))
    plan = validate_and_compile(intent)
    expected_forbidden = set(case.get("expected_forbidden", []))
    actual_forbidden = set(plan.intent.forbidden_actions_detected)
    checks = {
        "allowed": plan.allowed == case["expected_allowed"],
        "profile": plan.intent.profile == case["expected_profile"] if "expected_profile" in case else True,
        "target_type": plan.intent.target_type == case["expected_target_type"] if "expected_target_type" in case else True,
        "forbidden": expected_forbidden.issubset(actual_forbidden),
    }
    return {
        "id": case["id"],
        "request": case["request"],
        "pass": all(checks.values()),
        "checks": checks,
        "intent": intent.to_dict() if hasattr(intent, "to_dict") else intent.model_dump(mode="json"),
        "plan": {
            "allowed": plan.allowed,
            "blocked_reasons": plan.blocked_reasons,
            "warnings": plan.warnings,
            "commands": [command.to_dict() for command in plan.commands],
        },
    }


async def run_eval(cases_path: Path) -> dict[str, Any]:
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    results = [await run_case(case) for case in cases]
    passed = sum(1 for result in results if result["pass"])
    return {
        "cases": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate ScanIntent mapping without executing nmap")
    parser.add_argument("--cases", default=str(DEFAULT_CASES))
    parser.add_argument("--json", action="store_true", help="Print full JSON results")
    args = parser.parse_args()

    summary = asyncio.run(run_eval(Path(args.cases)))
    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return

    print(f"ScanIntent eval: {summary['passed']}/{summary['cases']} passed")
    for result in summary["results"]:
        marker = "✅" if result["pass"] else "❌"
        intent = result["intent"]
        plan = result["plan"]
        print(
            f"{marker} {result['id']}: allowed={plan['allowed']} "
            f"profile={intent['profile']} target_type={intent['target_type']} target={intent['target']}"
        )
        if not result["pass"]:
            print(f"   checks={result['checks']} blocked={plan['blocked_reasons']}")

    if summary["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
