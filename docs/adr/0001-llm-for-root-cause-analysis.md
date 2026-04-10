# ADR-0001: Use an LLM (GPT-4o-mini) for log root-cause analysis

- **Status**: Accepted
- **Date**: 2026-04-08
- **Deciders**: Maharshi Pathak

## Context

A SaaS platform with 50+ microservices generates ~500 GB/day of logs. On-call
engineers spend ~4 hours per incident hunting for root cause across multiple
services. Existing tools (Kibana, Datadog) help with search but not with
synthesis. We need an automated way to convert raw error patterns into a
plausible hypothesis the on-call can validate quickly.

## Decision

We will integrate an LLM (`gpt-4o-mini` via the OpenAI API, orchestrated with
LangChain) into the analyzer pipeline. The LLM receives a structured input
containing aggregated error counts, top error patterns, and the affected
service set, then returns a typed JSON `RootCauseHypothesis` object containing:
- a one-sentence summary
- a confidence score (0.0–1.0)
- supporting evidence bullets
- suggested actions
- related services

## Alternatives considered

1. **Pure statistical anomaly detection (e.g. Holt-Winters, Prophet).**
   Detects volume spikes well, but cannot synthesize a *cause* from the text.
2. **Vector search over historical incidents (RAG).**
   Useful long-term but cold-start problem: no incident history yet.
3. **Self-hosted small LLM (Llama-3-8B).**
   Lower per-token cost but needs GPU nodes; not justified at current volume.

## Consequences

**Positive**
- MTTR drops because the on-call gets a starting hypothesis, not a wall of logs.
- Output is structured JSON, so we can render it in Grafana panels or Slack cards.
- Cost is bounded: only invoked when the error rate crosses the threshold.

**Negative / risks**
- LLM hallucination is possible — the UI must label the output as a *hypothesis*.
- Token spend grows linearly with incident frequency (mitigated by lookback caps + circuit breaker on `LLMTokenSpikeUnusual`).
- External API dependency — fallback returns the raw top error patterns if the LLM call fails.

## Follow-ups

- ADR-0003 covers how we eventually switch to a self-hosted model once we hit ~200 incidents/month.
- Add an evaluation set of historical incidents with known root causes to track accuracy.
