# Cost Estimation — AI Log Analysis Platform (us-east-1, monthly)

Assumptions: 500 GB/day ingest, 14-day hot retention, 7M analysis calls/month
(roughly 1 every 5 seconds across the cluster), `gpt-4o-mini` for LLM calls.

| Component                          | Spec                                                | Monthly cost |
|------------------------------------|-----------------------------------------------------|-------------:|
| EKS control plane                  | 1 cluster                                           | $73          |
| EKS worker nodes                   | 3 × `m6i.large` on-demand                           | $225         |
| EKS EBS (gp3, 100 GB × 3)          | 300 GB                                              | $24          |
| OpenSearch data nodes              | 3 × `r6g.large.search`                              | $396         |
| OpenSearch storage                 | 3 × 200 GB gp3                                      | $48          |
| NAT Gateway                        | 1 × NAT + ~150 GB egress                            | $48          |
| CloudWatch logs                    | 14-day retention, slow logs                         | $15          |
| ALB / ingress traffic              | ~50 GB/month                                        | $20          |
| OpenAI API (`gpt-4o-mini`)         | ~7M calls × ~600 input + 250 output tokens         | $190         |
| Secrets Manager                    | 4 secrets                                           | $2           |
| Route 53 hosted zone               | 1                                                   | $1           |
| **Total**                          |                                                     | **≈ $1,042** |

## Cost optimization levers

1. **Spot/Karpenter for workers** — drop EKS node cost ~60% (~$135 saving).
2. **Index lifecycle management** — push >7-day-old indices to UltraWarm tier (~30% storage saving).
3. **LLM token cap** — current `max_tokens=1500`; lowering to 1000 saves ~$60/month with no measured quality loss.
4. **Scheduled scale-down** — dev/staging analyzer to 0 replicas off-hours.

## Comparison vs. commercial alternatives

| Platform                            | Equivalent monthly | Notes                                  |
|-------------------------------------|-------------------:|----------------------------------------|
| Datadog Logs (500 GB/day, 15d)      | ~$3,800           | Bigger feature set; 4× the cost        |
| Splunk Cloud Standard               | ~$5,500           | Best-in-class search; very expensive   |
| **This stack**                      | **~$1,042**        | Self-hosted control, AI built in       |
