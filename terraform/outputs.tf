output "cluster_name" {
  description = "EKS cluster name"
  value       = module.eks.cluster_name
}

output "cluster_endpoint" {
  description = "EKS API server endpoint"
  value       = module.eks.cluster_endpoint
}

output "opensearch_endpoint" {
  description = "OpenSearch domain endpoint (HTTPS)"
  value       = module.opensearch.endpoint
}

output "opensearch_dashboards_endpoint" {
  description = "OpenSearch Dashboards URL"
  value       = module.opensearch.dashboards_endpoint
}

output "ai_analyzer_irsa_role_arn" {
  description = "IAM role ARN to bind to the ai-analyzer service account via IRSA"
  value       = module.iam.ai_analyzer_role_arn
}

output "fluentd_irsa_role_arn" {
  description = "IAM role ARN to bind to the fluentd service account via IRSA"
  value       = module.iam.fluentd_role_arn
}

output "vpc_id" {
  value = module.vpc.vpc_id
}
