"""
SOP runner — executes a SOPDefinition step-by-step with enforcement.

Enforcement rules:
  - Step 0 (routing) MUST complete before any other step can run
  - MUST steps cannot be skipped — runner raises MandatoryStepSkipped
  - A step cannot complete while an earlier MUST step is still pending
  - Checklist items are parsed by SOPParser but not checked by the runner

The runner is stateful: it tracks which steps are complete, which
are in-progress, and what the current execution context is.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from .sop import Directive, SOPDefinition, SOPStep


class StepStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETE = "complete"
    SKIPPED = "skipped"
    BLOCKED = "blocked"      # MUST step that cannot be skipped


class RunStatus(str, Enum):
    NOT_STARTED = "not_started"
    ROUTING = "routing"      # Step 0 in progress
    IN_PROGRESS = "in_progress"
    COMPLETE = "complete"
    ESCALATED = "escalated"  # Novel incident — route to human
    FAILED = "failed"


class MandatoryStepSkipped(Exception):
    """Raised when a MUST step is skipped, or is pending when a later step completes."""


class RoutingNotComplete(Exception):
    """Raised when attempting to run action steps before Step 0 completes."""


@dataclass
class StepResult:
    step: SOPStep
    status: StepStatus
    output: Optional[str] = None
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class RunResult:
    sop_name: str
    status: RunStatus
    steps_completed: int
    steps_total: int
    step_results: list[StepResult] = field(default_factory=list)
    escalation_reason: Optional[str] = None

    @property
    def success(self) -> bool:
        return self.status in (RunStatus.COMPLETE, RunStatus.ESCALATED)

    def summary(self) -> str:
        lines = [
            f"SOP: {self.sop_name}",
            f"Status: {self.status.value.upper()}",
            f"Steps: {self.steps_completed}/{self.steps_total}",
        ]
        for r in self.step_results:
            icon = {"complete": "✓", "skipped": "–", "blocked": "✗"}.get(r.status.value, "•")
            lines.append(f"  {icon} Step {r.step.number}: {r.step.title} [{r.status.value}]")
        if self.escalation_reason:
            lines.append(f"Escalation: {self.escalation_reason}")
        return "\n".join(lines)


class SOPRunner:
    """
    Executes a SOP with step-by-step enforcement.

    The runner enforces:
      1. Routing step (Step 0) must complete before action steps
      2. MUST steps cannot be skipped
      3. A step cannot complete while an earlier MUST step is still pending
      4. finish() returns FAILED if any MUST step is still pending

    Checklist items on a step are not read by the runner.

    Usage:
        runner = SOPRunner(sop_definition)
        runner.start()

        # Complete Step 0 (routing)
        runner.complete_step(0, output="Incident type: deployment_failure")

        # Complete subsequent steps
        runner.complete_step(1, output="Logs retrieved: timeout in db layer")
        runner.complete_step(2, output="Root cause: connection pool exhausted")

        result = runner.finish()
        print(result.summary())
    """

    def __init__(self, sop: SOPDefinition) -> None:
        self.sop = sop
        self._step_statuses: dict[int, StepStatus] = {
            s.number: StepStatus.PENDING for s in sop.steps
        }
        self._step_results: list[StepResult] = []
        self._run_status = RunStatus.NOT_STARTED

    @property
    def run_status(self) -> RunStatus:
        return self._run_status

    def start(self) -> None:
        self._run_status = RunStatus.ROUTING if self.sop.routing_step else RunStatus.IN_PROGRESS

    def complete_step(
        self,
        step_number: int,
        output: Optional[str] = None,
        context: Optional[dict] = None,
    ) -> StepResult:
        """
        Mark a step as complete.

        Raises:
            RoutingNotComplete: if trying to complete an action step before Step 0
            MandatoryStepSkipped: if a preceding MUST step was never completed
        """
        step = self._get_step(step_number)

        # Enforce: routing step must complete first
        routing = self.sop.routing_step
        if routing and step_number != 0 and self._step_statuses.get(0) != StepStatus.COMPLETE:
            raise RoutingNotComplete(
                f"Step 0 (routing) must complete before Step {step_number}. "
                "The routing step determines which procedure to follow."
            )

        # Enforce: no skipping MUST steps
        for prior in self.sop.steps:
            if prior.number >= step_number:
                break
            if (
                prior.directive == Directive.MUST
                and self._step_statuses[prior.number] == StepStatus.PENDING
            ):
                raise MandatoryStepSkipped(
                    f"Step {prior.number} ({prior.title!r}) is MUST and has not been completed. "
                    "MUST steps cannot be skipped."
                )

        self._step_statuses[step_number] = StepStatus.COMPLETE
        result = StepResult(
            step=step,
            status=StepStatus.COMPLETE,
            output=output,
            context=context or {},
        )
        self._step_results.append(result)

        # Transition run status
        if step_number == 0:
            self._run_status = RunStatus.IN_PROGRESS

        return result

    def skip_step(self, step_number: int, reason: str = "") -> StepResult:
        """
        Skip a step. Raises MandatoryStepSkipped if the step is MUST.
        """
        step = self._get_step(step_number)
        if step.directive == Directive.MUST:
            raise MandatoryStepSkipped(
                f"Step {step_number} ({step.title!r}) is MUST and cannot be skipped. "
                f"Reason given: {reason!r}"
            )
        self._step_statuses[step_number] = StepStatus.SKIPPED
        result = StepResult(step=step, status=StepStatus.SKIPPED, output=reason)
        self._step_results.append(result)
        return result

    def escalate(self, reason: str) -> RunResult:
        """Escalate to human — novel incident or unsafe to auto-resolve."""
        self._run_status = RunStatus.ESCALATED
        return RunResult(
            sop_name=self.sop.name,
            status=RunStatus.ESCALATED,
            steps_completed=self._completed_count(),
            steps_total=len(self.sop.steps),
            step_results=self._step_results,
            escalation_reason=reason,
        )

    def finish(self) -> RunResult:
        """Finalize the run. Validates all MUST steps were completed."""
        for step in self.sop.steps:
            if (
                step.directive == Directive.MUST
                and self._step_statuses[step.number] == StepStatus.PENDING
            ):
                self._run_status = RunStatus.FAILED
                return RunResult(
                    sop_name=self.sop.name,
                    status=RunStatus.FAILED,
                    steps_completed=self._completed_count(),
                    steps_total=len(self.sop.steps),
                    step_results=self._step_results,
                    escalation_reason=f"MUST step {step.number} ({step.title!r}) was never completed",
                )

        self._run_status = RunStatus.COMPLETE
        return RunResult(
            sop_name=self.sop.name,
            status=RunStatus.COMPLETE,
            steps_completed=self._completed_count(),
            steps_total=len(self.sop.steps),
            step_results=self._step_results,
        )

    def _get_step(self, step_number: int) -> SOPStep:
        for step in self.sop.steps:
            if step.number == step_number:
                return step
        raise KeyError(f"Step {step_number} not found in SOP {self.sop.name!r}")

    def _completed_count(self) -> int:
        return sum(1 for s in self._step_statuses.values() if s == StepStatus.COMPLETE)
