# Runbook: AnomalyStorm

**Alert**: `AnomalyStorm` — >20 anomalies detected within a 15-minute window
**Severity**: critical

## What it means

Multiple services are simultaneously crossing the error-rate threshold. This is
almost always one of:
1. A platform-wide dependency outage (DNS, IAM, RDS, network).
2. A bad deploy that ripples through downstream services.
3. A noisy alert: someone tightened the error rate threshold.

## First 5 minutes

1. Open the Grafana **AI Log Analyzer — Overview** dashboard, switch the
   `service` variable to "All".
2. Look at the **Anomalies by service** panel. If a single service started
   first and others followed, that service is likely the source.
3. Check the AWS Health Dashboard and your cloud provider status pages.
4. Cross-reference recent deployments via:
   ```bash
   kubectl -n ai-logs get deploy -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.metadata.annotations.kubernetes\.io/change-cause}{"\n"}{end}'
   ```

## Mitigation playbook

| If the source is...      | Do this                                              |
|--------------------------|------------------------------------------------------|
| A bad deploy             | `kubectl rollout undo deploy/<name>`                |
| A dependency outage      | Page the dep owner, post status update              |
| Noisy threshold          | Bump `ANOMALY_ERROR_RATE_THRESHOLD` temporarily, file follow-up |

## Post-incident

- Capture the LLM hypothesis JSON from the analyzer logs — it's a good seed
  for the postmortem.
- Add the new failure pattern to the eval set (`tests/incident-eval.json`).
