# AI-Powered Centralized Log Analysis & Anomaly Detection Platform

> Day 03 of my 60-day DevOps / Cloud / SRE project challenge.
> An end-to-end platform that ships container logs into OpenSearch, watches for
> error spikes, and asks an LLM to produce a structured root-cause hypothesis
> the on-call engineer can validate in seconds instead of hours.

## Business Problem

A SaaS company runs ~50 microservices on EKS and ingests ~500 GB of logs per
day. Mean-time-to-resolution sits around **4 hours per incident** because
on-call engineers manually grep through Kibana, jump between dashboards, and
correlate timestamps by hand. Alert fatigue is high, and good engineers are
burning out.

This project aims to:

1. Centralize logs from every workload with **Fluentd → OpenSearch**.
2. Detect anomalies (error-rate spikes) automatically every minute.
3. Use an **LLM (gpt-4o-mini via LangChain)** to read the top error patterns
   and emit a structured `RootCauseHypothesis` (summary, confidence, evidence,
   suggested actions, related services).
4. Surface everything in **Grafana** dashboards and **Prometheus** alerts.
5. Run the entire platform on **EKS**, provisioned with **Terraform**, deployed
   via **GitHub Actions + Kustomize overlays**.

## Architecture

```mermaid
flowchart LR
    subgraph "EKS Cluster (us-east-1)"
      direction LR
      WL["Microservices<br/>(log-generator demo)"]
      FD["Fluentd DaemonSet"]
      OTC["OTel Collector"]
      AI["AI Analyzer<br/>(FastAPI + LangChain)"]
      PROM["Prometheus"]
      GRAF["Grafana"]
    end

    OS[("OpenSearch<br/>3 nodes, multi-AZ")]
    LLM["OpenAI<br/>gpt-4o-mini"]
    SM["AWS Secrets<br/>Manager"]

    WL -- "stdout JSON" --> FD
    FD -- "HTTPS / IRSA" --> OS
    AI -- "search + aggs" --> OS
    AI -- "prompt" --> LLM
    AI -- "secrets" --> SM
    AI -- "OTLP traces" --> OTC
    AI -- "metrics /metrics" --> PROM
    PROM --> GRAF
    OS --> GRAF
```

## Tech Stack

| Tool                | Version       | Purpose                                          |
|---------------------|---------------|--------------------------------------------------|
| Terraform           | 1.10.x        | IaC for VPC, EKS, OpenSearch, IAM (IRSA)         |
| AWS EKS             | 1.31          | Kubernetes control plane + managed node group    |
| AWS OpenSearch      | 2.17          | Log store and search engine                      |
| Fluentd             | 1.17          | Log shipper (DaemonSet) with K8s metadata enrich |
| OpenTelemetry Coll. | 0.110         | OTLP traces + metrics fan-out                    |
| Python              | 3.12          | AI analyzer service                              |
| FastAPI             | 0.115         | HTTP layer for `/analyze`                        |
| LangChain           | 0.3           | LLM orchestration + structured output            |
| OpenAI              | gpt-4o-mini   | Root-cause hypothesis generation                 |
| Prometheus          | 2.55+         | Metrics + alerting                               |
| Grafana             | 11.x          | Dashboards                                       |
| Kustomize           | 5.x           | dev/staging/prod overlays                        |
| GitHub Actions      | n/a           | CI (lint, test, build, scan) + OIDC deploys      |
| Trivy               | 0.57          | Container image vulnerability scanning           |

## Project Structure

```
day-03-2026-04-08-ai-powered-log-analysis-platform/
├── app/
│   ├── ai-analyzer/         # FastAPI service: LLM-driven root cause analysis
│   ├── log-generator/       # Demo workload that emits realistic JSON logs
│   └── fluentd/             # Fluentd config (K8s metadata + ES output)
├── terraform/
│   ├── main.tf, variables.tf, outputs.tf, backend.tf, versions.tf
│   └── modules/
│       ├── vpc/             # 3-AZ VPC with public+private subnets, NAT
│       ├── eks/             # Cluster, OIDC, managed node group, addons
│       ├── opensearch/      # VPC-attached, encrypted, FGAC enabled
│       └── iam/             # IRSA roles for analyzer + fluentd
├── kubernetes/
│   ├── base/                # Deployments, Services, HPA, PDB, NetPol, Ingress
│   └── overlays/{dev,staging,prod}
├── .github/workflows/
│   ├── ci.yml               # Lint, validate, build, scan
│   ├── deploy.yml           # OIDC + kustomize apply
│   └── terraform-plan.yml   # PR plan with comment
├── monitoring/
│   ├── prometheus/          # PrometheusRule + ServiceMonitor
│   ├── grafana/             # Dashboard JSON
│   └── otel-collector.yaml  # OTel Operator CR
├── docs/
│   ├── adr/                 # Architecture Decision Records
│   ├── runbooks/            # On-call playbooks
│   └── cost-estimation.md
├── linkedin/
│   ├── generate_architecture_diagram.py
│   ├── linkedin-post-image.png
│   └── linkedin-post.docx
├── README.md, EXPLANATION.md, LICENSE, .gitignore
```

## Prerequisites

- AWS account with permissions to create EKS, OpenSearch, VPC, IAM
- AWS CLI v2, `kubectl`, `terraform >= 1.10`, `kustomize >= 5`, `docker`
- An OpenAI API key (or compatible endpoint)
- GitHub account for the deployment OIDC trust + GHCR images

## Quick Start

```bash
# 1. Clone
git clone https://github.com/maharshi97/ai-powered-log-analysis-platform.git
cd ai-powered-log-analysis-platform

# 2. Provision infra
cd terraform
terraform init
terraform apply -var environment=dev -auto-approve

# 3. Wire kubeconfig
aws eks update-kubeconfig --name ai-log-analysis-dev-eks --region us-east-1

# 4. Push the OpenAI key into a secret (or use External Secrets Operator)
kubectl create ns ai-logs
kubectl -n ai-logs create secret generic ai-analyzer-secrets \
  --from-literal=OPENAI_API_KEY=sk-... \
  --from-literal=ELASTICSEARCH_USERNAME=admin \
  --from-literal=ELASTICSEARCH_PASSWORD=$(terraform -chdir=terraform output -raw opensearch_master_password) \
  --from-literal=ELASTICSEARCH_URL=$(terraform -chdir=terraform output -raw opensearch_endpoint)

# 5. Deploy
kustomize build kubernetes/overlays/dev | kubectl apply -f -

# 6. Trigger an analysis
kubectl -n ai-logs port-forward svc/dev-ai-analyzer 8000:80 &
curl -s -X POST http://localhost:8000/analyze \
  -H "content-type: application/json" \
  -d '{"lookback_minutes": 15}' | jq
```

## Architecture Deep Dive

### Log shipping path
Fluentd runs as a DaemonSet, tails `/var/log/containers/*.log`, enriches each
record with the K8s metadata filter (pod, namespace, labels), parses the
nested JSON application payload, and ships to OpenSearch over HTTPS using an
IRSA-backed identity. No long-lived passwords on disk.

### Anomaly detection loop
Every `/analyze` call (manual or scheduled) does the following inside the
analyzer service:
1. Aggregates `total_logs` and `error_logs` over a sliding window (default 15 min).
2. If error rate ≥ threshold AND total ≥ minimum, fetches the **top 5 error
   patterns** with a `terms` aggregation on `message.keyword`.
3. Builds a strict-JSON LangChain prompt and asks `gpt-4o-mini` for a typed
   `RootCauseHypothesis` object.
4. Falls back to a non-LLM raw-pattern report if the OpenAI call fails — the
   service stays useful even when its smartest dependency is down.

### Why structured output matters
The LLM response is parsed by `langchain_core.output_parsers.JsonOutputParser`
and validated against a Pydantic schema before it leaves the service. This
makes the hypothesis safe to render in Grafana panels, Slack cards, or PagerDuty
incidents without escaping or sanitization concerns.

## Key Design Decisions

| Decision                                        | Rationale                                          |
|-------------------------------------------------|----------------------------------------------------|
| OpenSearch (managed) over self-hosted ES        | Cuts oncall load by 80%; see ADR-0002              |
| `gpt-4o-mini` over GPT-4-turbo                  | 10× cheaper at <5% quality regression on our eval  |
| Fluentd over Vector / Fluent Bit                | Mature K8s metadata plugin + ecosystem             |
| Single NAT Gateway in dev                       | Cost; prod overlay can switch to one per AZ        |
| IRSA over hardcoded credentials                 | Short-lived STS tokens, scoped least privilege     |
| Strict JSON output schema                       | Enables safe downstream consumers + UI rendering   |

## CI/CD Pipeline

```
PR opened
  ├── ci.yml          → ruff + mypy + pytest (Python)
  │                     terraform fmt + validate
  │                     kustomize build + kubeconform on dev/stg/prod
  │                     docker build + Trivy scan + SARIF upload
  │
  └── terraform-plan.yml → PR comment with `terraform plan` output

Merge to main
  └── ci.yml (build path) → push images to GHCR with both :sha and :latest

Manual / scheduled
  └── deploy.yml      → OIDC → AWS, kustomize edit set image, apply, smoke test
```

## Monitoring & Observability

The analyzer exports its own Prometheus metrics on `/metrics`:
- `ai_analyzer_requests_total{result}` — analysis throughput + error rate
- `ai_analyzer_anomalies_total{service}` — anomalies detected per service
- `ai_analyzer_latency_seconds_bucket` — request latency histogram
- `ai_analyzer_llm_tokens_total` — approximate token spend (cost guardrail)

Alerts (see `monitoring/prometheus/rules.yaml`):
- `AIAnalyzerDown` — pod unreachable for 2 min
- `AIAnalyzerHighErrorRate` — >10% analysis failures over 5 min
- `AIAnalyzerHighLatency` — p95 latency >5s
- `AnomalyStorm` — >20 anomalies in 15 min (likely platform incident)
- `LLMTokenSpikeUnusual` — runaway prompt loop / cost guardrail
- `FluentdBufferQueueLengthHigh` / `FluentdRetriesHigh`
- `OpenSearchClusterRed`

OpenTelemetry traces flow from the analyzer through the OTel Collector to
Tempo (or any OTLP-compatible backend). FastAPI auto-instrumentation tags
each `/analyze` span with the service and lookback window.

## Cost Estimation

| Bucket             | Monthly |
|--------------------|--------:|
| EKS + nodes + EBS  | $322    |
| OpenSearch         | $444    |
| NAT + traffic      | $68     |
| OpenAI tokens      | $190    |
| Other AWS          | $18     |
| **Total**          | **~$1,042** |

Compare against Datadog Logs (~$3,800) or Splunk Cloud (~$5,500) at the same
volume. See [docs/cost-estimation.md](docs/cost-estimation.md) for the breakdown
and optimization levers (Karpenter spot, ILM tiers, token caps).

## What I Learned

- **LLMs are great synthesizers, not great oracles.** Treat the hypothesis as
  a starting point, label confidence loudly in the UI, and always keep a
  non-LLM fallback path so the service stays useful when the API is degraded.
- **Structured output is the unlock.** Forcing the LLM into a Pydantic-validated
  schema removed an entire class of "string sanitization" bugs and made the
  output trivially renderable in dashboards.
- **IRSA is worth the setup cost.** Mapping a service account to a least-priv
  IAM role beats baking access keys into Secrets every single time.
- **Cost guardrails belong in alerting.** A `LLMTokenSpikeUnusual` rule caught a
  bug in my prompt loop early, before it produced a surprising bill.
- **Fluentd's K8s metadata filter is invaluable.** Out of the box you get pod,
  namespace, labels, and the ability to project a `service` field that the
  analyzer can group by.

## Connect With Me

- LinkedIn: https://www.linkedin.com/in/mpathak7/
- GitHub:   https://github.com/maharshi97

## License

MIT — see [LICENSE](LICENSE).
