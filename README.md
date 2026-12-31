# agent-sop-framework

![CI](https://github.com/TushGoel/agent-sop-framework/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Tests](https://img.shields.io/badge/tests-11%20passing-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)

A small Python library for defining and executing **Standard Operating Procedures (SOPs)** for AI agents.

SOPs are Markdown files with numbered steps marked MUST / SHOULD / MAY. `SOPRegistry` picks an SOP by trigger string, and `SOPRunner` tracks step status: Step 0 (routing) must complete first, MUST steps cannot be skipped, and a run can end as complete, failed or escalated.

---

## The Problem → Solution → Impact

| | |
|---|---|
| **Problem** | AI agents with tool access behave non-deterministically. Without a defined procedure, they can skip diagnostic steps, act before verifying scope, and produce inconsistent outcomes. |
| **Solution** | SOPs define the procedure an agent follows: which step comes first, which steps are mandatory, when to escalate, and what to verify before acting. `SOPRunner` raises if a MUST step is skipped, or is still pending when a later step completes. |
| **Result** | Routing before any action step, explicit escalation when the procedure doesn't apply, and a `RunResult` listing each step's status and output. `RunResult` is held in memory and has no timestamps; persisting it is up to the caller. |

---

## System Design

```mermaid
graph TD
    A[trigger string] --> B[SOPRegistry.route<br/>exact, then substring match]

    B -->|trigger match| C[SOPDefinition<br/>steps · directives · checklist<br/>checklist parsed, not enforced]
    B -->|no match| D[NoSOPFound raised —<br/>caller escalates]

    C --> E[SOPRunner<br/>step-by-step executor]

    subgraph Enforcement
        E --> F{Step 0 complete?<br/>routing gate}
        F -->|No| G[RoutingNotComplete raised]
        F -->|Yes| H{Step directive}
        H -->|MUST| I[skip_step raises MandatoryStepSkipped,<br/>later steps blocked while pending]
        H -->|SHOULD / MAY| J[Can skip,<br/>reason recorded, not required]
    end

    E --> L{finish}
    L -->|all MUST complete| M[RunStatus.COMPLETE]
    L -->|MUST step pending| N[RunStatus.FAILED]
    E -.->|runner.escalate reason<br/>called by the caller at any point| O[RunStatus.ESCALATED<br/>step results so far + reason]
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
- `MUST` — mandatory. `skip_step` raises; `complete_step` on a later step raises while it is pending; `finish()` returns `FAILED` if it is still pending.
- `SHOULD` — recommended. `skip_step` is allowed; the reason is recorded, not required.
- `MAY` — optional. The runner treats it the same as `SHOULD`.

The directive is the first `MUST` / `SHOULD` / `MAY` word in the step body (default `SHOULD`). Checklist items (`- [ ]`) are parsed into `SOPStep.checklist` but the runner does not read them.

**Step 0 is always a routing step.** No action step can run before Step 0 completes. This prevents a common failure mode in agentic systems: taking action before understanding context.

---

## Usage

```python
from src.sop import SOPParser
from src.runner import SOPRunner
from src.router import SOPRegistry

# Load SOPs from files
registry = SOPRegistry()
registry.load_file("examples/sops/incident-triage.sop.md")
registry.load_file("examples/sops/deployment-validation.sop.md")

# Route to the correct SOP (raises NoSOPFound if nothing matches)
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
Steps: 4/6
  ✓ Step 0: Route [complete]
  ✓ Step 1: Gather Context [complete]
  ✓ Step 2: Diagnose [complete]
  ✓ Step 3: Remediate [complete]
```

`Steps: 4/6` counts completed steps against all six steps in the file. Steps 4 (SHOULD) and 5 (MAY) were left pending, which `finish()` allows; only a pending MUST step makes it return `FAILED`.

**Routing:** `route(trigger)` returns the first registered SOP whose trigger equals the string exactly. Otherwise it returns the first SOP where either string contains the other (case-insensitive), so a short string such as `route("e")` matches any trigger containing `e`. If neither matches, it raises `NoSOPFound`.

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
# result.step_results: steps 0 and 1 complete, step 2 skipped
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

## Usage patterns (illustrative)

These sketches show how a caller might wire the runner. `incident_queue`, `agent`, `human`, `tools` and `escalate_to_human` stand for the caller's own code; they are not part of this library.

### Processing a queue

```python
from src.router import NoSOPFound, SOPRegistry
from src.runner import SOPRunner

registry = SOPRegistry()
registry.load_file("examples/sops/incident-triage.sop.md")

results = []
for incident in incident_queue:
    try:
        sop = registry.route(incident.type)
    except NoSOPFound:
        escalate_to_human(incident)  # no SOP, so no runner: the caller escalates
        continue
    runner = SOPRunner(sop)
    runner.start()
    runner.complete_step(0, output=incident.type)
    runner.complete_step(1, output=agent.gather_context(incident))
    runner.complete_step(2, output=agent.diagnose(incident))
    runner.complete_step(3, output=agent.remediate(incident))
    results.append(runner.finish())

# A human reviews the results before any external action
approved = [r for r in results if human.approve(r)]
```

### Investigating a single incident

```python
try:
    sop = registry.route(incident.type)
except NoSOPFound:
    escalate_to_human(incident)  # caller-defined
else:
    runner = SOPRunner(sop)
    runner.start()
    runner.complete_step(0, output="deployment_failure: continue SOP")
    logs = tools.fetch_logs(incident.id, time_range="6h")
    state = tools.fetch_deployment_state(incident.id)
    runner.complete_step(1, output=f"logs={len(logs)} events, state={state}")
    # If the pattern is unknown partway through, stop and hand over:
    result = runner.escalate("Unknown error pattern")
```

---

## Design Decisions & Trade-offs

### 1. Why Step 0 is a mandatory routing step

A common failure mode in agents is **acting before understanding context**. An agent that immediately calls `get_logs()` or `create_ticket()` on any incoming alert — without first classifying the incident type — will apply the wrong procedure to the wrong problem.

Step 0 enforces a routing gate: the runner raises `RoutingNotComplete` if any action step is attempted before Step 0 completes. This check is in the runner code, not in a prompt instruction.

**An SRE analogy:** In SRE culture, the first thing an oncall engineer does is verify the alert is real and classify the incident type. Running to the keyboard and executing commands before classification is how incidents get worse.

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
- `SHOULD` — best practice. Skipping must be an explicit `skip_step` call; a reason is recorded if given (it is not required).
- `MAY` — genuinely optional. The runner handles it the same as `SHOULD`.

**Why not just required/optional?** Because "optional" in practice often means "skipped when things are busy." A `SHOULD` step stays pending until it is completed or explicitly skipped, and a skip reason is stored in the step result for later review.

---

### 4. Escalation as a first-class concept

`runner.escalate(reason)` is not an error state — it's a designed outcome. The caller decides when to call it, for example when the diagnosis doesn't match a known pattern. When `route()` finds no SOP it raises `NoSOPFound`; there is no runner at that point, so the caller handles the escalation.

The escalation result includes the step results recorded so far (status and output of each completed or skipped step) plus the reason, so a human reviewer can see what was already done.

---

## Running Tests

```bash
pip install pytest
pytest tests/ -v
```

---

## Part of the Agentic Infrastructure Stack

| Repo | What it is |
|------|-----------|
| **[production-mcp-server](https://github.com/TushGoel/production-mcp-server)** | Identity, Cedar policy, single-use approvals and a hash-chained audit log around MCP tool calls (Python) |
| **[agent-eval-framework](https://github.com/TushGoel/agent-eval-framework)** | Agent evaluation: accuracy, baseline regression checks, CI gate (Python) |
| **[agent-observability](https://github.com/TushGoel/agent-observability)** | Per-run record of model calls, tool calls, eval scores and estimated cost (Python) |
| **[agent-sop-framework](https://github.com/TushGoel/agent-sop-framework)** | ← You are here: Define and run Standard Operating Procedures for AI agents (Python) |
| **[llm-orchestration](https://github.com/TushGoel/llm-orchestration)** | LLM gateway: failover and round-robin routing, similarity cache, RAG injection (Python) |
| **[rag-patterns](https://github.com/TushGoel/rag-patterns)** | Retrieval: multimodal ingestion, chunking, hybrid search, role-filtered retrieval, evaluation (Python) |
| **[iam-policy-scanner](https://github.com/TushGoel/iam-policy-scanner)** | Scanner that flags over-permissive IAM policies, with SARIF output (Go) |
| **[platform-observability](https://github.com/TushGoel/platform-observability)** | SLO and error-budget tracking, burn-rate alerts, tracing and metrics (Python) |
| **[kafka-patterns](https://github.com/TushGoel/kafka-patterns)** | Kafka producer and consumer patterns and LLM inference telemetry, with simulated clients (Python, Go) |
| **[terraform-patterns](https://github.com/TushGoel/terraform-patterns)** | Terraform modules, remote state with locking, CI/CD gates with production approval |
| **[workflow-orchestration-patterns](https://github.com/TushGoel/workflow-orchestration-patterns)** | CDK stack (Step Functions, SQS, Lambda, DynamoDB) and Python resilience primitives (TypeScript, Python) |

---

## License

MIT
