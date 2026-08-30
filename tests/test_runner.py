"""Tests for SOP runner enforcement."""

import pytest
from src.sop import Directive, SOPDefinition, SOPStep
from src.runner import (
    MandatoryStepSkipped,
    RoutingNotComplete,
    RunStatus,
    SOPRunner,
    StepStatus,
)
from src.router import NoSOPFound, SOPRegistry


# ── Fixtures ─────────────────────────────────────────────────────────────────

def _make_sop(steps=None) -> SOPDefinition:
    if steps is None:
        steps = [
            SOPStep(0, "Route", Directive.MUST, "Determine incident type", is_routing_step=True),
            SOPStep(1, "Gather Context", Directive.MUST, "Collect logs and state"),
            SOPStep(2, "Diagnose", Directive.SHOULD, "Identify root cause pattern"),
            SOPStep(3, "Remediate", Directive.MUST, "Apply fix"),
        ]
    return SOPDefinition(
        name="test-sop",
        version="1.0",
        trigger="test_trigger",
        description="Test SOP",
        steps=steps,
    )


# ── Runner tests ──────────────────────────────────────────────────────────────

def test_happy_path_completes():
    runner = SOPRunner(_make_sop())
    runner.start()
    runner.complete_step(0, output="deployment_failure")
    runner.complete_step(1, output="logs retrieved")
    runner.complete_step(2, output="timeout identified")
    runner.complete_step(3, output="fix applied")
    result = runner.finish()
    assert result.status == RunStatus.COMPLETE
    assert result.steps_completed == 4


def test_routing_step_required_before_action():
    runner = SOPRunner(_make_sop())
    runner.start()
    # Try to complete Step 1 without completing Step 0
    with pytest.raises(RoutingNotComplete):
        runner.complete_step(1, output="trying to skip routing")


def test_must_step_cannot_be_skipped():
    runner = SOPRunner(_make_sop())
    runner.start()
    runner.complete_step(0)
    with pytest.raises(MandatoryStepSkipped):
        runner.skip_step(1, reason="in a hurry")


def test_should_step_can_be_skipped():
    runner = SOPRunner(_make_sop())
    runner.start()
    runner.complete_step(0)
    runner.complete_step(1)
    result = runner.skip_step(2, reason="pattern already identified")  # SHOULD step
    assert result.status == StepStatus.SKIPPED


def test_finish_fails_if_must_step_pending():
    runner = SOPRunner(_make_sop())
    runner.start()
    runner.complete_step(0)
    runner.complete_step(1)
    # Skip Step 2 (SHOULD) and Step 3 (MUST) — finish should fail
    runner.skip_step(2, reason="skipping optional")
    # Don't complete Step 3 (MUST)
    result = runner.finish()
    assert result.status == RunStatus.FAILED
    assert "3" in (result.escalation_reason or "") and "Remediate" in (result.escalation_reason or "")


def test_escalate_produces_escalated_status():
    runner = SOPRunner(_make_sop())
    runner.start()
    runner.complete_step(0, output="unknown_pattern")
    result = runner.escalate("Novel incident — no matching SOP pattern")
    assert result.status == RunStatus.ESCALATED
    assert "Novel incident" in result.escalation_reason


def test_run_summary_output():
    runner = SOPRunner(_make_sop())
    runner.start()
    runner.complete_step(0)
    runner.complete_step(1)
    runner.complete_step(2)
    runner.complete_step(3)
    result = runner.finish()
    summary = result.summary()
    assert "COMPLETE" in summary
    assert "4/4" in summary


# ── Router tests ──────────────────────────────────────────────────────────────

def test_registry_exact_trigger_match():
    sop = _make_sop()
    registry = SOPRegistry()
    registry.register(sop)
    found = registry.route("test_trigger")
    assert found.name == "test-sop"


def test_registry_substring_trigger_match():
    sop = _make_sop()
    sop.trigger = "deployment"
    registry = SOPRegistry()
    registry.register(sop)
    found = registry.route("deployment_failure")
    assert found.name == "test-sop"


def test_registry_no_match_raises():
    registry = SOPRegistry()
    registry.register(_make_sop())
    with pytest.raises(NoSOPFound):
        registry.route("completely_unknown_incident_type")


def test_registry_len():
    registry = SOPRegistry()
    registry.register(_make_sop())
    assert len(registry) == 1
