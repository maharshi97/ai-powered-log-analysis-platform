# ADR-0002: AWS OpenSearch over self-managed Elasticsearch

- **Status**: Accepted
- **Date**: 2026-04-08

## Context

We need a log store with full-text search, aggregations, and a Kibana-style UI.
Self-managing Elasticsearch on EKS would require: cluster sizing, master node
quorum management, snapshot lifecycle, version upgrades, and 24/7 oncall.

## Decision

Use **AWS OpenSearch Service** (formerly Amazon Elasticsearch Service), engine
version `OpenSearch_2.17`, deployed VPC-attached, multi-AZ, with fine-grained
access control and encryption at rest + in transit.

## Why

- **Operational ownership** — AWS handles patching, snapshots, and node failures.
- **VPC-only endpoint** — keeps log data off the public internet.
- **IAM + IRSA integration** — Fluentd and the analyzer authenticate via IAM roles, not long-lived passwords.
- **Cost predictability** — three `r6g.large.search` nodes + 200 GB gp3 each fit our 500 GB/day with 14-day retention budget (~$650/month). See `cost-estimation.md`.

## Trade-offs

- Locked to AWS region — we accept this; portability is not a current goal.
- Slightly behind upstream Elasticsearch on the latest features.
- Migration to OpenSearch Serverless is a future option once price/perf settles.
