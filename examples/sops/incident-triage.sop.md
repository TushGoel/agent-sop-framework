---
name: incident-triage
version: "1.0"
trigger: deployment_failure
description: Triage CI/CD deployment failures — from alert to resolution or escalation
---

## Step 0: Route

MUST determine the incident type before taking any action.

Classify as one of:
- `deployment_failure` → continue this SOP
- `infrastructure_outage` → escalate to infrastructure team immediately
- `unknown` → escalate with full context for human review

This step is mandatory. No investigation or remediation action may begin without routing.

## Step 1: Gather Context

MUST collect the following before diagnosing:

- [ ] Retrieve deployment logs for the failed deployment ID
- [ ] Check current service health endpoint status
- [ ] Identify the deployment window (time started, time failed)

## Step 2: Diagnose

SHOULD identify which failure pattern applies:

- Timeout: database connection pool, downstream API, health check
- Configuration: missing environment variable, wrong secret version
- Code defect: exception in startup, failed schema migration
- Infrastructure: node capacity, networking, IAM permissions

If the pattern is not in the known list → ESCALATE with full context.

## Step 3: Remediate

MUST verify impact scope before any remediation:

- [ ] Confirm the number of affected deployments (must be ≤ configured blast radius)
- [ ] Confirm the remediation action is reversible

Then apply the standard fix for the identified pattern.

## Step 4: Verify

SHOULD confirm resolution:

- [ ] Service health endpoint returns healthy
- [ ] No new errors in the last 5 minutes

## Step 5: Document

MAY create a ticket with:
- Root cause
- Remediation applied
- Prevention recommendation
