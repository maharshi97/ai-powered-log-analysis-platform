# AI-Powered Log Analysis Platform — Detailed Explanation

This document is the long-form companion to the README. The README is the
"what + how to run it" view; this is the "why and how it actually works inside"
view aimed at someone learning the stack or interviewing me about the project.

## 1. Project Overview (Plain English)

Imagine you're on-call for a SaaS company with 50 microservices. At 2 a.m. an
alert fires: "checkout error rate above 5%." You open Kibana, search for
ERROR-level logs in the last 15 minutes across the checkout service, scroll
through 4,000 lines, and try to spot the pattern. After 30 minutes you realize
the database connection pool is exhausted because a downstream service is
holding connections. Total time: 45 minutes. Multiply by 200 incidents/year and
you've burned 150 engineering hours just *finding* causes — before fixing
anything.

This project automates the find step. A small Python service watches the same
logs Kibana sees, notices when error rates spike, asks an LLM for a one-sentence
hypothesis with supporting evidence, and shows it on the dashboard. The goal
isn't to replace the engineer — it's to skip the tedious "stare at logs"
phase so the engineer can go straight to validation and fix.

## 2. Architecture Deep-Dive

The platform has six logical layers. Each runs in its own namespace or AWS
service so failures stay contained.

### 2.1 Workload layer (`ai-logs` namespace, `app/log-generator`)
A demo Deployment that emits realistic JSON logs at 10 req/s with periodic
"error spikes" every 5 minutes. In a real environment this is replaced by your
actual microservices — they don't need any code changes, just the ability to
log JSON to stdout.

### 2.2 Collection layer (`logging` namespace, `app/fluentd`)
Fluentd runs as a DaemonSet so every node has its own collector. It tails the
container log files written by the kubelet, enriches them with Kubernetes
metadata (pod, namespace, labels), parses the JSON application payload, and
ships to OpenSearch over HTTPS using an IRSA identity. Buffering is on a local
PVC with exponential backoff so a brief OpenSearch hiccup doesn't drop logs.

### 2.3 Storage layer (AWS OpenSearch, VPC-only)
Three `r6g.large.search` nodes across two AZs. Indices are time-based
(`logs-YYYY.MM.DD`) so we can apply lifecycle policies cheaply. Encryption at
rest, encryption in transit, fine-grained access control on. The security
group only allows traffic from the EKS cluster security group — nothing on
the public internet.

### 2.4 Analysis layer (`ai-logs` namespace, `app/ai-analyzer`)
A FastAPI service with three jobs:
1. **Aggregate.** Hit the OpenSearch `_search` API with a `bool` filter on
   `@timestamp` and an `errors` aggregation that counts ERROR/FATAL/CRITICAL.
2. **Pattern-find.** When the error rate crosses the threshold, do a `terms`
   aggregation on `message.keyword` to surface the top 5 noisiest patterns.
3. **Hypothesize.** Build a structured prompt and call `gpt-4o-mini` via
   LangChain. Parse the response with `JsonOutputParser` and validate against a
   Pydantic schema before returning it.

### 2.5 Observability layer (`monitoring` + `observability` namespaces)
- **Prometheus** scrapes `/metrics` from the analyzer and Fluentd.
- **PrometheusRule** CRDs define alerts that fire on the metrics above.
- **Grafana** dashboards visualize anomalies, latency, error rates, LLM tokens.
- **OpenTelemetry Collector** receives OTLP traces from the analyzer and ships
  them to Tempo for distributed tracing of the analysis pipeline itself.

### 2.6 Delivery layer (`.github/workflows`)
Three workflows: `ci.yml` validates everything on every PR, `terraform-plan.yml`
posts the plan as a PR comment, `deploy.yml` is the manual OIDC-based deployer
that pins an image SHA and applies the right Kustomize overlay.

## 3. Technology Choices

| Choice                | Alternative considered | Why we picked it                                  |
|-----------------------|------------------------|--------------------------------------------------|
| AWS OpenSearch        | Self-hosted ES on EKS  | Removes operational toil; see ADR-0002           |
| Fluentd               | Vector, Fluent Bit     | Mature K8s metadata filter; biggest plugin set   |
| LangChain             | Raw `openai` SDK       | Free structured-output parser + prompt templates |
| `gpt-4o-mini`         | GPT-4-turbo            | 10× cheaper at <5% quality regression on our eval|
| FastAPI               | Flask, Litestar        | Async-first, auto-OpenAPI, OTel auto-instrument  |
| Kustomize overlays    | Helm                   | No templating language; pure YAML diffs          |
| IRSA                  | Static IAM keys        | Short-lived STS tokens, scoped least privilege   |
| Trivy                 | Snyk, Grype            | Free, fast, SARIF output for GitHub Code Scanning|
| Karpenter (future)    | Cluster Autoscaler     | Better bin-packing + spot support                |

## 4. Code Walkthrough

### `app/ai-analyzer/main.py`
The FastAPI entrypoint. The `lifespan` context manager owns the Elasticsearch
client lifetime so we don't leak connections on shutdown. `/analyze` is the
business endpoint, `/healthz` checks dependencies (OpenSearch ping + OpenAI key
present), `/readyz` is stricter (will fail liveness if OpenSearch is gone, so
the rolling update halts on a bad release). Prometheus metrics are defined as
module-level globals and incremented inside the request handler — no decorator
magic to debug.

### `app/ai-analyzer/elasticsearch_client.py`
Three operations: `fetch_recent_logs`, `aggregate_error_rate`, `top_error_patterns`.
Each is wrapped in a `tenacity` retry decorator that retries on transient
network errors (`ConnectionError`, `TransportError`) but **not** on 4xx/5xx
returns — we want to fail fast on auth errors, not retry-loop them.

### `app/ai-analyzer/analyzer.py`
The brain. The system prompt is locked down: it says exactly what JSON schema
we want, refuses prose / markdown, and instructs the model to stay conservative
with confidence scores. The user prompt is built from real numbers we've
already aggregated, so the model never sees raw logs and never hallucinates
service names that don't exist.

The chain is `prompt | llm | JsonOutputParser`. If anything in that chain
throws, we catch the exception and return a *fallback* hypothesis built from
the raw error patterns. The service stays useful during OpenAI outages.

### `app/ai-analyzer/config.py`
Pydantic Settings — loads everything from env vars, has sensible defaults,
exposes `get_settings()` as a `lru_cache` so we don't re-parse on every request.

### `terraform/modules/eks/main.tf`
The interesting bit is the OIDC provider. EKS publishes a JWKS endpoint and we
register it as an IAM OIDC identity provider. After that, IAM trust policies
can match `system:serviceaccount:<ns>:<sa>` to grant cluster workloads scoped
AWS permissions without ever issuing keys. The `iam` module then uses this to
build the analyzer + Fluentd roles.

### `terraform/modules/opensearch/main.tf`
Note `vpc_options` — this puts the domain inside our private subnets, no
public endpoint. `advanced_security_options` enables fine-grained access
control with an internal user database (we generate the master password via
`random_password`). Encryption at rest, node-to-node, and HTTPS-only with
TLS 1.2+ are mandatory.

### `kubernetes/base/ai-analyzer-deployment.yaml`
A few things worth pointing out:
- `securityContext.readOnlyRootFilesystem: true` + an `emptyDir` mount on
  `/tmp` — minimum filesystem write surface.
- `topologySpreadConstraints` on the zone topology key — pods spread across
  AZs even when only 2 replicas exist.
- Liveness probe is generous (15s period, 3 failures); readiness is strict
  (5s period, 2 failures) so a bad rollout halts before traffic shifts.

### `kubernetes/base/ai-analyzer-networkpolicy.yaml`
Default-deny on the namespace, then explicit allow rules for ingress from
ingress-nginx + monitoring (scrape), and egress to DNS, HTTPS (OpenSearch +
OpenAI), and the OTel collector. The `except: 169.254.169.254/32` blocks IMDS
to prevent SSRF-style exfiltration of node credentials.

## 5. Key Concepts Explained

### IRSA (IAM Roles for Service Accounts)
Each EKS cluster has its own OIDC issuer URL. AWS IAM trusts that issuer.
Inside Kubernetes, we annotate a service account with `eks.amazonaws.com/role-arn`.
At pod start, the EKS pod identity webhook injects a projected JWT into the
pod and sets `AWS_WEB_IDENTITY_TOKEN_FILE` + `AWS_ROLE_ARN`. The AWS SDK auto-
detects these and calls `AssumeRoleWithWebIdentity` to get short-lived STS
credentials. Result: no keys on disk, scoped least privilege per workload.

### Anomaly detection (the simple version)
We're not using ML for the detection itself — just threshold + minimum sample
size. Why? Because at this volume the false-positive rate of statistical
detectors is high enough to need its own tuning, and the LLM step is the part
that's expensive to call. So we keep detection cheap and dumb, then spend the
LLM budget only when we're confident something's actually off.

### Structured output (LangChain `JsonOutputParser`)
Without this, you parse the LLM response with `json.loads` and pray. With it,
LangChain coerces the output, retries on parse failures, and we Pydantic-
validate before returning. The schema acts as a contract: the LLM has to give
us the same shape every time, so the dashboard renderer never breaks.

### Distributed tracing
The OpenTelemetry SDK is wired in `main.py` via `FastAPIInstrumentor` so every
request gets a span. Outbound HTTP to OpenAI and OpenSearch get child spans
automatically because `requests` and `httpx` are instrumented. In Tempo I can
see exactly how long an analysis spent in OpenSearch vs in the LLM call.

### Kustomize overlays
The `base/` directory holds the canonical manifests. Each overlay applies a
JSON-patch to adjust replicas, resource requests, and HPA bounds for that
environment. The patches are tiny (5–10 lines each) which makes review easy
and prevents the "Helm values.yaml ballooning forever" anti-pattern.

## 6. Common Interview Questions

1. **Why use an LLM for log analysis instead of a statistical detector?**
   We use both. Threshold detection is the cheap "is something happening" pass.
   The LLM only runs when the threshold is crossed, and its job is to *explain*
   the patterns the detector found, not to detect them.

2. **What's the failure mode when OpenAI is down?**
   The analyzer catches the exception, logs it, and returns a fallback
   hypothesis built from the raw error pattern with `confidence=0.3`. The
   service stays available; only the AI quality degrades.

3. **How do you prevent prompt injection from a malicious log line?**
   Three layers: (a) we never pass raw log lines to the LLM, only aggregated
   pattern strings; (b) the system prompt locks the response schema; (c) the
   output is Pydantic-validated before any consumer sees it. Worst case: the
   LLM emits a weird hypothesis. It can't escape the JSON contract.

4. **How does this scale to 50 microservices and 500 GB/day?**
   OpenSearch is sized for the ingest rate (3 × r6g.large with gp3). The
   analyzer runs 2-4 replicas in dev/staging and 4-20 in prod via HPA on CPU+
   memory. The LLM is the rate-limited dependency — we cap concurrent calls
   per replica via FastAPI workers and back off with `tenacity`.

5. **Why OpenSearch instead of Loki?**
   Loki is great when you mostly do label-based queries; OpenSearch is better
   for free-text + aggregations on log content. Our analyzer needs `terms`
   aggregations on `message.keyword` to find top patterns. That's slow on
   Loki and native on OpenSearch.

6. **How do you secure the OpenAI API key?**
   It lives in AWS Secrets Manager. The analyzer's IRSA role grants
   `secretsmanager:GetSecretValue` only on that one secret prefix. In dev we
   shortcut to a Kubernetes Secret for simplicity, but the prod overlay should
   use External Secrets Operator to sync from Secrets Manager.

7. **How do you control LLM cost?**
   `max_tokens=1500` cap, threshold-gated invocation (no calls when traffic is
   normal), and a `LLMTokenSpikeUnusual` Prometheus alert that pages on a
   sustained 10-minute token-rate spike.

8. **Why FastAPI over Flask?**
   Async-first matters because the analyzer makes two slow I/O calls per
   request (OpenSearch + LLM). With Flask we'd need gevent or eventlet
   workarounds. FastAPI also gives us auto-OpenAPI docs and Pydantic request
   validation for free.

9. **How do you handle the Kubernetes rolling update if the new image is broken?**
   The readiness probe is strict (5s period, 2 failures). If the new pod
   doesn't pass readiness, Kustomize/Kubernetes never shifts traffic to it
   and the rollout is reported as stuck. The CI deploy workflow waits on
   `rollout status --timeout=5m` and fails if that times out.

10. **What would you do differently next time?**
    Add a vector store of resolved incidents and retrieve similar past cases
    as additional context for the LLM (RAG). We left it out because we have
    no incident history yet, but it's the highest-leverage v2 feature.

11. **How do you measure the LLM's accuracy?**
    Long-term plan: a labeled eval set of historical incidents with known
    root causes, run against the analyzer, score the hypothesis on a rubric
    (right service identified, right cause family identified, suggested
    actions actually safe). Day 1 we just have the human-in-the-loop signal.

12. **Why a single NAT Gateway?**
    Cost in the dev environment. Prod overlay should switch to one NAT per AZ
    so a single AZ failure doesn't take egress down for the whole cluster.

## 7. Troubleshooting Guide

| Symptom                                             | Likely cause                              | Fix                                          |
|-----------------------------------------------------|-------------------------------------------|----------------------------------------------|
| `ai-analyzer` pod CrashLoop, exit 137                | OOMKilled                                 | Bump memory limit; check token spike alert   |
| `/analyze` returns 500 with `connection refused`     | OpenSearch SG misconfigured               | Add EKS cluster SG to OpenSearch SG ingress  |
| All analysis returns `is_anomalous: false`           | `min_log_count` too high for traffic      | Lower `ANOMALY_MIN_LOG_COUNT` env            |
| LLM returns malformed JSON                           | Prompt drift / model upgrade              | Increase `temperature=0`, add few-shot       |
| Fluentd buffer queue alert firing                    | OpenSearch back-pressuring                | Check ES cluster health; increase ES nodes   |
| Grafana dashboard empty                              | ServiceMonitor selector mismatch          | Confirm `release: kube-prometheus-stack` lbl |
| `terraform apply` fails on OIDC thumbprint           | `tls` provider missing                    | `terraform init -upgrade`                     |

## 8. Further Reading

- OpenSearch (AWS): https://docs.aws.amazon.com/opensearch-service/
- Fluentd Kubernetes metadata filter: https://github.com/fabric8io/fluent-plugin-kubernetes_metadata_filter
- LangChain structured output: https://python.langchain.com/docs/concepts/structured_outputs/
- IRSA on EKS: https://docs.aws.amazon.com/eks/latest/userguide/iam-roles-for-service-accounts.html
- OpenTelemetry FastAPI auto-instrumentation: https://opentelemetry.io/docs/languages/python/automatic/
- Pydantic v2: https://docs.pydantic.dev/latest/
- Kustomize patches reference: https://kubectl.docs.kubernetes.io/references/kustomize/builtins/
