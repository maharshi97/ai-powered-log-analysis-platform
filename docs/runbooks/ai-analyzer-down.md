# Runbook: AIAnalyzerDown

**Alert**: `AIAnalyzerDown`
**Severity**: critical
**Owner**: Platform / SRE on-call

## Symptoms

Prometheus reports `up{job="ai-analyzer"} == 0` for >2 minutes. The `/healthz`
endpoint is unreachable from the cluster scrape job.

## Quick triage (60 seconds)

```bash
kubectl -n ai-logs get pods -l app=ai-analyzer
kubectl -n ai-logs describe pod -l app=ai-analyzer
kubectl -n ai-logs logs -l app=ai-analyzer --tail=100 --all-containers
```

Look for:
- `CrashLoopBackOff` → app-level crash; check the most recent log line
- `ImagePullBackOff` → registry/pull-secret issue
- `Unhealthy` events → liveness probe failing; usually OpenSearch/OpenAI dependency

## Root causes & fixes

### 1. OpenSearch unreachable

```bash
kubectl -n ai-logs exec -it deploy/dev-ai-analyzer -- \
  curl -sk -u "$ELASTICSEARCH_USERNAME:$ELASTICSEARCH_PASSWORD" \
  "$ELASTICSEARCH_URL/_cluster/health"
```

Expected: `status: green` or `yellow`. If `red` or refused → see
`opensearch-cluster-red.md`. If timeout → check the security group on the
OpenSearch domain allows the EKS cluster SG.

### 2. OpenAI API key invalid / rate limited

Look in the logs for `openai.AuthenticationError` or `RateLimitError`. Rotate
the key in AWS Secrets Manager (`ai-log-analysis/openai-api-key`), then trigger
a rollout:

```bash
kubectl -n ai-logs rollout restart deploy/dev-ai-analyzer
```

### 3. OOMKilled

Pod exit code 137 in `kubectl describe`. Bump memory limits in the prod overlay
(`kubernetes/overlays/prod/kustomization.yaml`) and roll out. Check whether the
LLM payload size is unusually large (token spike alert).

### 4. Bad rollout

```bash
kubectl -n ai-logs rollout undo deploy/dev-ai-analyzer
```

## After resolution

- Update the incident channel with the root cause + duration.
- File a follow-up if the root cause was not in this runbook → improve runbook.
- Confirm the alert clears in Prometheus.
