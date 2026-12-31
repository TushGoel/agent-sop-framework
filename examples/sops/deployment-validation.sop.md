---
name: deployment-validation
version: "1.0"
trigger: pre_deployment_check
description: Validate deployment readiness before promoting to production
---

## Step 0: Route

MUST confirm deployment type before any validation:

- `standard_deploy` → continue this SOP
- `hotfix` → continue this SOP; the SHOULD steps (2 and 4) may be skipped with a reason
- `rollback` → use rollback-procedure SOP instead

## Step 1: Pre-flight Checks

MUST verify all of the following before proceeding:

- [ ] All CI tests passing on the deploy commit
- [ ] No open P0/P1 incidents in the target environment
- [ ] Deploy is within the allowed deployment window
- [ ] Runbook exists for the change being deployed

## Step 2: Canary Validation

SHOULD verify canary health before full rollout:

- [ ] Canary error rate ≤ baseline error rate
- [ ] Canary p99 latency ≤ 110% of baseline
- [ ] No new error patterns in canary logs

## Step 3: Promote

MUST confirm blast radius is acceptable:

- [ ] At most N% of traffic affected during rollout
- [ ] Rollback procedure is tested and takes < 5 minutes

## Step 4: Post-Deploy Monitoring

SHOULD monitor for 10 minutes post-deploy:

- [ ] Error rate stable
- [ ] Latency percentiles stable
- [ ] SLO error budget not burning faster than 2×
