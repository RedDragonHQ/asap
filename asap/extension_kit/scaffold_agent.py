"""Deterministic scaffold tool for ASAP specialist agent extensions."""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from textwrap import dedent
from typing import Literal

AgentClass = Literal[
    "leader_governor",
    "evidence_collector",
    "review_decision",
    "action_planner",
    "delivery_reporter",
]

SafetyLevel = Literal["passive", "active", "validation", "high_impact", "delivery"]

PROJECT_ROOT = Path(__file__).resolve().parents[2]

CLASS_ALIASES: dict[str, AgentClass] = {
    "leader": "leader_governor",
    "leader_governor": "leader_governor",
    "evidence": "evidence_collector",
    "evidence_collector": "evidence_collector",
    "review": "review_decision",
    "review_decision": "review_decision",
    "remediation": "action_planner",
    "action_planner": "action_planner",
    "reporting": "delivery_reporter",
    "reporter": "delivery_reporter",
    "delivery_reporter": "delivery_reporter",
}


@dataclass(frozen=True)
class ClassProfile:
    folder: str
    default_intent: str
    default_safety_level: SafetyLevel
    role_title: str
    role_boundary: str


CLASS_PROFILES: dict[AgentClass, ClassProfile] = {
    "leader_governor": ClassProfile(
        folder="leader",
        default_intent="start_case",
        default_safety_level="passive",
        role_title="Leader / Case Governor",
        role_boundary="govern scope, routing, approval, and closeout; do not collect evidence or author findings",
    ),
    "evidence_collector": ClassProfile(
        folder="evidence",
        default_intent="collect_evidence",
        default_safety_level="active",
        role_title="Evidence / Data Collection",
        role_boundary="emit scoped EvidenceCards only; observations are not vulnerability findings",
    ),
    "review_decision": ClassProfile(
        folder="review",
        default_intent="review_evidence",
        default_safety_level="passive",
        role_title="Review / Decision",
        role_boundary="judge evidence sufficiency and false positives; do not launch unapproved scans or write final reports",
    ),
    "action_planner": ClassProfile(
        folder="remediation",
        default_intent="plan_remediation",
        default_safety_level="delivery",
        role_title="Action Planning / Remediation",
        role_boundary="produce advisory plans only; do not patch systems or execute changes",
    ),
    "delivery_reporter": ClassProfile(
        folder="reporting",
        default_intent="generate_report",
        default_safety_level="delivery",
        role_title="Delivery / Reporting",
        role_boundary="produce traceable deliverables only; do not invent evidence, IDs, or review decisions",
    ),
}


@dataclass(frozen=True)
class ScaffoldSpec:
    agent_class: AgentClass
    name: str
    handle: str
    description: str
    intent: str
    safety_level: SafetyLevel
    requires_approval: bool = False

    @property
    def profile(self) -> ClassProfile:
        return CLASS_PROFILES[self.agent_class]

    @property
    def class_name(self) -> str:
        return "".join(part.capitalize() for part in self.name.split("_")) + "Agent"

    @property
    def capability_name(self) -> str:
        return self.name

    @property
    def env_prefix(self) -> str:
        return self.name.upper()


@dataclass(frozen=True)
class ScaffoldResult:
    spec: ScaffoldSpec
    root: Path
    planned_paths: list[Path]
    created_paths: list[Path]
    manifest_snippet: str
    route_snippet: str
    snippet_paths: list[Path]

    def summary(self) -> str:
        lines = [
            f"ASAP Agent Extension Scaffold: {self.spec.name}",
            "",
            "Planned files:",
        ]
        for path in self.planned_paths:
            rel = path.relative_to(self.root)
            marker = "created" if path in self.created_paths else "planned"
            lines.append(f"- {rel} ({marker})")
        if self.snippet_paths:
            lines.append("")
            lines.append("Snippet files:")
            for path in self.snippet_paths:
                lines.append(f"- {path.relative_to(self.root)}")
        lines.extend([
            "",
            "Manifest snippet:",
            self.manifest_snippet.rstrip(),
            "",
            "Route candidate snippet:",
            self.route_snippet.rstrip(),
            "",
            "Next checks:",
            "- Review the generated AgentCore boundary before enabling tools.",
            "- Add the manifest entry and route candidate deliberately; do not auto-promote high-impact specialists.",
            "- Run: ASAP_LLM_MODE=mock PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m unittest discover -s asap/tests -v",
        ])
        return "\n".join(lines)


class ScaffoldError(ValueError):
    """Raised when a requested scaffold would violate the extension standard."""


def normalize_agent_class(value: str) -> AgentClass:
    key = value.strip().lower().replace("-", "_")
    try:
        return CLASS_ALIASES[key]
    except KeyError as exc:
        allowed = ", ".join(sorted(CLASS_ALIASES))
        raise ScaffoldError(f"Unknown agent class {value!r}. Allowed values/aliases: {allowed}") from exc


def validate_name(name: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        raise ScaffoldError("--name must be snake_case and start with a lowercase letter")
    if "__" in name or name.endswith("_"):
        raise ScaffoldError("--name must not contain consecutive underscores or end with an underscore")
    return name


def validate_handle(handle: str) -> str:
    if not re.fullmatch(r"@[A-Za-z][A-Za-z0-9_-]*", handle):
        raise ScaffoldError("--handle must look like a Band handle, e.g. @ASAP-HTTPHeaders")
    if not handle.startswith("@ASAP-"):
        raise ScaffoldError("--handle must start with @ASAP- for ASAP-managed specialists")
    return handle


def validate_safety_level(value: str) -> SafetyLevel:
    value = value.strip().lower()
    allowed = {"passive", "active", "validation", "high_impact", "delivery"}
    if value not in allowed:
        raise ScaffoldError(f"Invalid safety level {value!r}; expected one of {sorted(allowed)}")
    return value  # type: ignore[return-value]


def build_spec(
    *,
    agent_class: str,
    name: str,
    handle: str,
    description: str | None = None,
    intent: str | None = None,
    safety_level: str | None = None,
    requires_approval: bool = False,
) -> ScaffoldSpec:
    normalized_class = normalize_agent_class(agent_class)
    profile = CLASS_PROFILES[normalized_class]
    clean_name = validate_name(name)
    clean_handle = validate_handle(handle)
    clean_safety = validate_safety_level(safety_level or profile.default_safety_level)
    clean_description = description or f"Scaffolded {profile.role_title} specialist for {clean_name.replace('_', ' ')}."
    return ScaffoldSpec(
        agent_class=normalized_class,
        name=clean_name,
        handle=clean_handle,
        description=clean_description,
        intent=intent or profile.default_intent,
        safety_level=clean_safety,
        requires_approval=requires_approval,
    )


def agent_module_path(root: Path, spec: ScaffoldSpec) -> Path:
    return root / "asap" / "agents" / spec.profile.folder / f"{spec.name}.py"


def prompt_path(root: Path, spec: ScaffoldSpec) -> Path:
    return root / "asap" / "agents" / spec.profile.folder / "prompts" / f"{spec.name}.md"


def test_path(root: Path, spec: ScaffoldSpec) -> Path:
    return root / "asap" / "tests" / f"tests_{spec.name}.py"


def render_agent_module(spec: ScaffoldSpec) -> str:
    return dedent(f'''\
        """Scaffolded ASAP specialist: {spec.name}.

        Generated by `python -m asap.scaffold_agent`.
        Implement the role-specific logic before registering this agent as an active
        route candidate in production.
        """
        from __future__ import annotations

        from ...core.protocol import AgentTask, Capability
        from ..base import AgentCore, cli_main


        class {spec.class_name}(AgentCore):
            """{spec.description}"""

            name = "{spec.name}"
            handle = "{spec.handle}"
            description = "{spec.description}"
            agent_class = "{spec.agent_class}"
            capabilities = [
                Capability(
                    name="{spec.capability_name}",
                    description="{spec.description}",
                    safety_level="{spec.safety_level}",
                    requires_leader_approval={spec.requires_approval!r},
                )
            ]

            async def run(self, task: AgentTask):
                """Run this specialist for one AgentTask.

                TODO:
                - Load the prompt in `prompts/{spec.name}.md` if LLM reasoning is needed.
                - Keep outputs inside the ASAP protocol for this class.
                - Route high-impact work back through Leader/human approval.
                """
                return self._result(
                    task,
                    status="blocked",
                    summary=(
                        "{spec.name} is scaffolded but not implemented yet; "
                        "register it only after replacing this placeholder run() method."
                    ),
                    blocker="Scaffold placeholder: implement specialist logic before enabling this route.",
                )


        if __name__ == "__main__":
            cli_main({spec.class_name}())
        ''')


def render_prompt(spec: ScaffoldSpec) -> str:
    return dedent(f'''\
        # {spec.class_name} prompt

        You are `{spec.name}`, an ASAP {spec.profile.role_title} specialist.

        Role boundary:

        - {spec.profile.role_boundary}.
        - Use `AgentTask` input and return `WorkerResult` output through AgentCore.
        - Do not bypass Leader approval gates.
        - Do not invent evidence, findings, review decisions, remediation status, or report traceability.

        Extension intent: `{spec.intent}`
        Band handle: `{spec.handle}`
        Safety level: `{spec.safety_level}`
        Requires leader approval by default: `{str(spec.requires_approval).lower()}`

        Implementation notes:

        1. Keep the output type aligned with the agent class.
        2. Treat tool/runtime failures as structured `WorkerResult(status="failed")` or `blocked`, not as target-state evidence.
        3. For active capabilities, pass execution through deterministic policy/compiler code rather than raw LLM-generated commands.
        4. Keep raw artifacts compact; pass IDs and summaries downstream.
        ''')


def render_test(spec: ScaffoldSpec) -> str:
    return dedent(f'''\
        from __future__ import annotations

        import asyncio
        import unittest

        from asap.agents.{spec.profile.folder}.{spec.name} import {spec.class_name}
        from asap.core.protocol import AgentTask, TaskScope


        class {spec.class_name}Tests(unittest.TestCase):
            def test_scaffolded_agent_card_matches_registration(self) -> None:
                agent = {spec.class_name}()
                card = agent.card

                self.assertEqual(card.agent_id, "{spec.name}")
                self.assertEqual(card.handle, "{spec.handle}")
                self.assertEqual(card.agent_class, "{spec.agent_class}")
                self.assertEqual(card.capabilities[0].safety_level, "{spec.safety_level}")

            def test_placeholder_run_is_blocked_until_implemented(self) -> None:
                agent = {spec.class_name}()
                task = AgentTask(
                    case_id="ASAP-EXTENSION-TEST",
                    intent="{spec.intent}",
                    sender="leader",
                    recipient="{spec.name}",
                    scope=TaskScope(target="example.local"),
                )

                result = asyncio.run(agent.run(task))

                self.assertEqual(result.sender, "{spec.name}")
                self.assertEqual(result.status, "blocked")
                self.assertIn("scaffolded", result.summary)


        if __name__ == "__main__":
            unittest.main()
        ''')


def render_manifest_snippet(spec: ScaffoldSpec) -> str:
    snippet = {
        "name": spec.name,
        "agent_class": spec.agent_class,
        "handle": spec.handle,
        "provider": "deepseek",
        "band_agent_id_env": f"BAND_{spec.env_prefix}_ID",
        "band_api_key_env": f"BAND_{spec.env_prefix}_KEY",
    }
    return json.dumps(snippet, indent=2, ensure_ascii=False)


def render_route_snippet(spec: ScaffoldSpec) -> str:
    return dedent(f'''\
        # Add under routes[].intent == {spec.intent!r} / candidates:
        - name: {spec.name}
          reason: {spec.description}
          safety_level: {spec.safety_level}
          requires_approval: {str(spec.requires_approval).lower()}
        ''')


def _ensure_package_markers(root: Path, spec: ScaffoldSpec) -> list[Path]:
    markers = [
        root / "asap" / "__init__.py",
        root / "asap" / "agents" / "__init__.py",
        root / "asap" / "agents" / spec.profile.folder / "__init__.py",
        root / "asap" / "tests" / "__init__.py",
    ]
    created: list[Path] = []
    for marker in markers:
        if marker.exists():
            continue
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("", encoding="utf-8")
        created.append(marker)
    return created


def _write_file(path: Path, content: str, *, force: bool) -> bool:
    if path.exists() and not force:
        raise ScaffoldError(f"Refusing to overwrite existing file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


def scaffold_agent(
    spec: ScaffoldSpec,
    *,
    root: Path = PROJECT_ROOT,
    dry_run: bool = False,
    force: bool = False,
    write_snippets: bool = False,
) -> ScaffoldResult:
    root = root.resolve()
    module_path = agent_module_path(root, spec)
    prompt_file = prompt_path(root, spec)
    test_file = test_path(root, spec)
    planned = [module_path, prompt_file, test_file]
    manifest_snippet = render_manifest_snippet(spec)
    route_snippet = render_route_snippet(spec)
    created: list[Path] = []
    snippet_paths: list[Path] = []

    if not dry_run:
        created.extend(_ensure_package_markers(root, spec))
        for path, content in [
            (module_path, render_agent_module(spec)),
            (prompt_file, render_prompt(spec)),
            (test_file, render_test(spec)),
        ]:
            _write_file(path, content, force=force)
            created.append(path)

        if write_snippets:
            generated_dir = root / "asap" / "extension_kit" / "generated"
            manifest_path = generated_dir / f"{spec.name}.manifest.json"
            route_path = generated_dir / f"{spec.name}.route.yaml"
            _write_file(manifest_path, manifest_snippet + "\n", force=force)
            _write_file(route_path, route_snippet, force=force)
            created.extend([manifest_path, route_path])
            snippet_paths.extend([manifest_path, route_path])

    return ScaffoldResult(
        spec=spec,
        root=root,
        planned_paths=planned,
        created_paths=created,
        manifest_snippet=manifest_snippet,
        route_snippet=route_snippet,
        snippet_paths=snippet_paths,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Scaffold a new ASAP specialist AgentCore and registration snippets."
    )
    parser.add_argument("--class", dest="agent_class", required=True, help="Agent class or alias, e.g. evidence_collector, review, remediation")
    parser.add_argument("--name", required=True, help="Concrete specialist name in snake_case")
    parser.add_argument("--handle", required=True, help="Band handle, e.g. @ASAP-HTTPHeaders")
    parser.add_argument("--description", help="Human-readable specialist description")
    parser.add_argument("--intent", help="Route intent; defaults from the agent class")
    parser.add_argument("--safety-level", help="passive | active | validation | high_impact | delivery")
    parser.add_argument("--requires-approval", action="store_true", help="Mark route/capability as requiring Leader approval")
    parser.add_argument("--root", type=Path, default=PROJECT_ROOT, help="Project root to write into; defaults to the bandai repo root")
    parser.add_argument("--dry-run", action="store_true", help="Print planned files and snippets without writing files")
    parser.add_argument("--force", action="store_true", help="Overwrite generated files if they already exist")
    parser.add_argument("--write-snippets", action="store_true", help="Also write manifest/route snippets under asap/extension_kit/generated/")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        spec = build_spec(
            agent_class=args.agent_class,
            name=args.name,
            handle=args.handle,
            description=args.description,
            intent=args.intent,
            safety_level=args.safety_level,
            requires_approval=args.requires_approval,
        )
        result = scaffold_agent(
            spec,
            root=args.root,
            dry_run=args.dry_run,
            force=args.force,
            write_snippets=args.write_snippets,
        )
    except ScaffoldError as exc:
        parser.error(str(exc))
        return 2

    print(result.summary())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
