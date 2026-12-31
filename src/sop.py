"""
SOP (Standard Operating Procedure) definition and parser.

SOPs are Markdown files with a structured format:
  - YAML frontmatter: name, version, trigger conditions
  - Steps: numbered sections with MUST/SHOULD/MAY directives
  - Checklists: "- [ ]" items parsed into SOPStep.checklist (not enforced by the runner)
  - Routing: Step 0 always routes to the right SOP before any action

This module parses .sop.md files into structured SOPDefinition objects
that the runner can execute step-by-step with enforcement.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Directive(str, Enum):
    MUST = "MUST"       # mandatory — runner blocks if skipped
    SHOULD = "SHOULD"   # recommended — skip allowed via skip_step
    MAY = "MAY"         # optional — handled the same as SHOULD


@dataclass
class ChecklistItem:
    text: str
    directive: Directive = Directive.SHOULD
    completed: bool = False


@dataclass
class SOPStep:
    number: int
    title: str
    directive: Directive          # overall step directive
    description: str
    checklist: list[ChecklistItem] = field(default_factory=list)
    is_routing_step: bool = False  # Step 0 is always a routing step


@dataclass
class SOPDefinition:
    name: str
    version: str
    trigger: str                   # what incident type triggers this SOP
    description: str
    steps: list[SOPStep]

    @property
    def routing_step(self) -> Optional[SOPStep]:
        """Step 0 — mandatory routing before any action."""
        return next((s for s in self.steps if s.is_routing_step), None)

    @property
    def action_steps(self) -> list[SOPStep]:
        """All steps after the routing step."""
        return [s for s in self.steps if not s.is_routing_step]


class SOPParser:
    """
    Parses .sop.md files into SOPDefinition objects.

    Expected format:
        ---
        name: incident-triage
        version: "1.0"
        trigger: deployment_failure
        description: Triage CI/CD deployment failures
        ---

        ## Step 0: Route

        MUST determine incident type before taking any action.

        ## Step 1: Gather Context

        MUST collect before diagnosing:
        - [ ] Retrieve deployment logs
        - [ ] Check service health endpoint

        ## Step 2: Diagnose

        SHOULD identify the root cause pattern.
    """

    _FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
    _STEP_RE = re.compile(r"^#{1,3}\s+Step\s+(\d+):\s+(.+)$", re.MULTILINE)
    _CHECKLIST_RE = re.compile(r"^- \[[ x]\]\s+(.+)$", re.MULTILINE)
    _DIRECTIVE_RE = re.compile(r"\b(MUST|SHOULD|MAY)\b")

    def parse(self, content: str) -> SOPDefinition:
        meta = self._parse_frontmatter(content)
        steps = self._parse_steps(content)
        return SOPDefinition(
            name=meta.get("name", "unnamed"),
            version=meta.get("version", "1.0"),
            trigger=meta.get("trigger", ""),
            description=meta.get("description", ""),
            steps=steps,
        )

    def parse_file(self, path: str) -> SOPDefinition:
        with open(path) as f:
            return self.parse(f.read())

    def _parse_frontmatter(self, content: str) -> dict[str, str]:
        match = self._FRONTMATTER_RE.match(content)
        if not match:
            return {}
        meta: dict[str, str] = {}
        for line in match.group(1).splitlines():
            if ":" in line:
                key, _, value = line.partition(":")
                meta[key.strip()] = value.strip().strip('"')
        return meta

    def _parse_steps(self, content: str) -> list[SOPStep]:
        # Strip frontmatter
        body = self._FRONTMATTER_RE.sub("", content)
        step_matches = list(self._STEP_RE.finditer(body))
        steps: list[SOPStep] = []

        for i, match in enumerate(step_matches):
            step_num = int(match.group(1))
            step_title = match.group(2).strip()

            # Text between this step header and the next
            start = match.end()
            end = step_matches[i + 1].start() if i + 1 < len(step_matches) else len(body)
            step_body = body[start:end].strip()

            directive = self._extract_directive(step_body)
            checklist = self._extract_checklist(step_body)

            steps.append(SOPStep(
                number=step_num,
                title=step_title,
                directive=directive,
                description=step_body,
                checklist=checklist,
                is_routing_step=(step_num == 0),
            ))

        return steps

    def _extract_directive(self, text: str) -> Directive:
        match = self._DIRECTIVE_RE.search(text)
        if match:
            return Directive(match.group(1))
        return Directive.SHOULD

    def _extract_checklist(self, text: str) -> list[ChecklistItem]:
        items = []
        for match in self._CHECKLIST_RE.finditer(text):
            items.append(ChecklistItem(
                text=match.group(1).strip(),
                directive=Directive.MUST,
            ))
        return items
