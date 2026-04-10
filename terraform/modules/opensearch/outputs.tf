output "endpoint"             { value = "https://${aws_opensearch_domain.this.endpoint}" }
output "dashboards_endpoint"  { value = "https://${aws_opensearch_domain.this.dashboard_endpoint}" }
output "domain_arn"           { value = aws_opensearch_domain.this.arn }
output "master_user_name"     { value = var.master_user_name }
output "master_user_password" { value = random_password.master.result; sensitive = true }
output "security_group_id"    { value = aws_security_group.this.id }
