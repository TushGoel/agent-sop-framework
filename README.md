# agent-sop-framework

![CI](https://github.com/TushGoel/agent-sop-framework/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Tests](https://img.shields.io/badge/tests-11%20passing-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)

A framework for defining and executing **Standard Operating Procedures (SOPs)** in production AI agent systems.

Built on the principle: **an AI agent that can call any tool in any order is not a production system — it's a liability.** SOPs enforce structured, step-by-step execution with mandatory checkpoints, routing gates, and safe escalation.

---

## The Problem → Solution → Impact

| | |
|---|---|
| **Problem** | AI agents with tool access behave non-deterministically. Without enforced procedures, they skip diagnostic steps, take destructive actions before verifying scope, and produce inconsistent outcomes. There's no way to audit what happened or why. |
| **Solution** | SOPs define the exact procedure an agent must follow: which step comes first, which steps are mandatory, when to escalate, and what to verify before acting. The runner enforces these rules — the agent physically cannot skip a MUST step. |
| **Impact** | Consistent, auditable agent behavior. Mandatory routing before any action. Safe escalation when the procedure doesn't apply. Every execution produces a structured result with step-by-step audit trail. |

---

## System Design

```mermaid
graph TD
    A[Incident / Event] --> B[SOPRegistry<br/>route to correct SOP]

    B -->|trigger match| C[SOPDefinition<br/>steps · directives · checklist]
    B -->|no match| D[NoSOPFound — escalate]

    C --> E[SOPRunner<br/>step-by-step executor]

    subgraph Enforcement
        E --> F{Step 0 complete?<br/>routing gate}
        F -->|No| G[RoutingNotComplete raised]
        F -->|Yes| H{Step directive}
        H -->|MUST| I[Cannot skip — blocks execution]
        H -->|SHOULD| J[Can skip with reason]
        H -->|MAY| K[Optional]
    end

    E --> L{finish}
    L -->|all MUST complete| M[RunStatus.COMPLETE]
    L -->|MUST step pending| N[RunStatus.FAILED]
    L -->|escalate called| O[RunStatus.ESCALATED<br/>full context to human]
```

---

## Core Concepts

### SOP Format

SOPs are Markdown files with YAML frontmatter:

```markdown
---
name: incident-triage
version: "1.0"
trigger: deployment_failure
description: Triage CI/CD deployment failures
---

## Step 0: Route

MUST determine the incident type before taking any action.

## Step 1: Gather Context

MUST collect before diagnosing:
- [ ] Retrieve deployment logs
- [ ] Check service health endpoint

## Step 2: Diagnose

SHOULD identify the root cause pattern.

## Step 3: Remediate

MUST verify blast radius before applying any fix:
- [ ] Confirm affected scope ≤ configured limit
- [ ] Confirm fix is reversible
```

**Directives:**
- `MUST` — mandatory. Runner blocks if skipped or pending at finish.
- `SHOULD` — recommended. Runner allows skip with a reason.
- `MAY` — optional. No enforcement.

**Step 0 is always a routing step.** No action step can run before Step 0 completes. This enforces the most common failure mode in agentic systems: taking action before understanding context.

---

## Usage

```python
from src.sop import SOPParser
from src.runner import SOPRunner
from src.router import SOPRegistry

# Load SOPs from files
registry = SOPRegistry()
registry.load_file("sops/incident-triage.sop.md")
registry.load_file("sops/deployment-validation.sop.md")

# Route to the correct SOP
sop = registry.route("deployment_failure")

# Execute step-by-step
runner = SOPRunner(sop)
runner.start()

# Step 0: routing — MANDATORY before anything else
runner.complete_step(0, output="Incident type: deployment_failure → continue SOP")

# Step 1: gather context
runner.complete_step(1, output="Logs retrieved: timeout in db connection pool at 14:32 UTC")

# Step 2: diagnose — SHOULD, can be skipped with reason
runner.complete_step(2, output="Pattern: database connection pool exhausted")

# Step 3: remediate — MUST, cannot be skipped
runner.complete_step(3, output="Restarted connection pool; 12 affected requests retried")

result = runner.finish()
print(result.summary())
```

```
SOP: incident-triage
Status: COMPLETE
Steps: 4/4
  ✓ Step 0: Route [complete]
  ✓ Step 1: Gather Context [complete]
  ✓ Step 2: Diagnose [complete]
  ✓ Step 3: Remediate [complete]
```

### Enforcement in action

```python
runner = SOPRunner(sop)
runner.start()

# Try to skip routing — blocked
runner.complete_step(1)
# → RoutingNotComplete: Step 0 (routing) must complete before Step 1

runner.complete_step(0)

# Try to skip a MUST step
runner.skip_step(1, reason="no time")
# → MandatoryStepSkipped: Step 1 ('Gather Context') is MUST and cannot be skipped

# Skip a SHOULD step — allowed
runner.complete_step(1)
runner.skip_step(2, reason="pattern already identified from previous incident")

# Novel incident — safe escalation
result = runner.escalate("Unknown error pattern — no matching runbook")
# result.status == RunStatus.ESCALATED
# Full step history included for human reviewer
```

---

## Project Structure

```
agent-sop-framework/
├── src/
│   ├── sop.py        # SOPDefinition, SOPParser — .sop.md file format
│   ├── runner.py     # SOPRunner — step execution with MUST/SHOULD enforcement
│   └── router.py     # SOPRegistry — trigger-based SOP routing
├── examples/
│   └── sops/
│       ├── incident-triage.sop.md         # Example: CI/CD failure triage
│       └── deployment-validation.sop.md   # Example: pre-production checklist
├── tests/
│   └── test_runner.py  # 11 tests: routing, enforcement, escalation, registry
└── .github/workflows/ci.yml
```

---

## Two Execution Modes

SOPs execute differently depending on the workload:

### Batch mode — process a queue
Run the same SOP across N incidents in sequence. Optimize for throughput.

```python
registry = SOPRegistry()
registry.load_file("sops/incident-triage.sop.md")

results = []
for incident in incident_queue:
    sop = registry.route(incident.type)
    runner = SOPRunner(sop)
    runner.start()
    runner.complete_step(0, output=incident.type)
    runner.complete_step(1, output=agent.gather_context(incident))
    runner.complete_step(2, output=agent.diagnose(incident))
    runner.complete_step(3, output=agent.remediate(incident))
    results.append(runner.finish())

# Human reviews batch results before any external actions
approved = [r for r in results if human.approve(r)]
```

**Batch mode characteristics:** Pre-loaded context (don't re-fetch knowledge base per incident), structured output (consistent format for human review), fast model (most incidents fit known patterns).

### Deep investigation mode — single complex incident
One incident that doesn't match known patterns. Spend time, not speed.

```python
sop = registry.route("unknown_pattern")
runner = SOPRunner(sop)
runner.start()

# Step 0: routing — immediately escalate if no SOP matches
try:
    sop = registry.route(incident.type)
except NoSOPFound:
    result = runner.escalate(f"No SOP for {incident.type!r} — routing to human with full context")
    package_for_human(incident, result)  # include all gathered context
    return

# Extended investigation with live tool calls
runner.complete_step(0, output="complex_incident — deep investigation mode")
logs = tools.fetch_logs(incident.id, time_range="6h")
state = tools.fetch_deployment_state(incident.id)
runner.complete_step(1, output=f"logs={len(logs)} events, state={state}")
# ...
```

**Deep investigation characteristics:** Live tool calls, larger model with longer context, reasoning trace preserved for post-incident review, no time pressure.

---

## Design Decisions & Trade-offs

### 1. Why Step 0 is a mandatory routing step

The most common failure mode in production agents is **acting before understanding context**. An agent that immediately calls `get_logs()` or `create_ticket()` on any incoming alert — without first classifying the incident type — will apply the wrong procedure to the wrong problem.

Step 0 enforces a routing gate: the runner raises `RoutingNotComplete` if any action step is attempted before Step 0 completes. This is not a prompt instruction — it's enforced at the infrastructure layer.

**The production analogy:** In SRE culture, the first thing an oncall engineer does is verify the alert is real and classify the incident type. Running to the keyboard and executing commands before classification is how incidents get worse.

---

### 2. Why SOPs are Markdown files — not Python code

SOPs are written in structured Markdown, not Python functions or YAML configs. This is intentional:

- **Human-readable by default:** An oncall engineer can read, review, and contribute to a `.sop.md` file without understanding the framework internals.
- **Version-controlled with intent:** Git diffs on a Markdown file show what the procedure changed — a diff on a Python function is harder to review for correctness.
- **Separates policy from code:** The SOP defines *what* to do. The runner defines *how* to enforce it. Keeping them separate lets you update procedures without touching infrastructure code.

---

### 3. Three directives — not binary required/optional

`MUST` / `SHOULD` / `MAY` mirrors RFC 2119 language used in protocol specifications and SRE runbooks. It gives three levels:

- `MUST` — the SOP breaks if this is skipped. Hard enforcement.
- `SHOULD` — best practice. Skipping is allowed but must be explicit (with a reason logged). No silent skips.
- `MAY` — genuinely optional. Skip freely.

**Why not just required/optional?** Because "optional" in production often means "skipped when things are busy." `SHOULD` forces an explicit decision and logs the reason — which is exactly what you want for post-incident review.

---

### 4. Escalation as a first-class concept

`runner.escalate(reason)` is not an error state — it's a designed outcome. Novel incidents that don't match any known SOP pattern should escalate immediately with full context, not fail silently or retry indefinitely.

The escalation result includes the complete step history up to that point — every step completed, every piece of output collected — so the human reviewer has everything they need without re-investigating.

---

## Running Tests

```bash
pip install pytest
pytest tests/ -v
```

---

## Part of the Agentic Infrastructure Stack

| Repo | What It Is |
|------|-----------|
| **[agentic-ops](https://github.com/TushGoel/agentic-ops)** | Full production system design — SOP-driven triage in context |
| **[production-mcp-server](https://github.com/TushGoel/production-mcp-server)** | MCP governance layer — tool access enforcement |
| **[agent-eval-framework](https://github.com/TushGoel/agent-eval-framework)** | Agent quality measurement and regression detection |
| **[llm-orchestration](https://github.com/TushGoel/llm-orchestration)** | LLM gateway — model routing, RAG, semantic cache |
| **[platform-observability](https://github.com/TushGoel/platform-observability)** | SLOs, burn rate alerting, distributed tracing |
| **[agent-sop-framework](https://github.com/TushGoel/agent-sop-framework)** | ← You are here: structured operating procedures for AI agents |

---

## License

MIT
