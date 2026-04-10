###############################################################################
# OpenSearch (Elasticsearch-compatible) module — VPC-attached, multi-AZ,
# encrypted at rest + in transit, with fine-grained access control on.
###############################################################################

resource "random_password" "master" {
  length           = 24
  special          = true
  override_special = "!#%&*-_=+"
}

resource "aws_security_group" "this" {
  name        = "${var.domain_name}-sg"
  description = "Allow HTTPS from EKS cluster security groups"
  vpc_id      = var.vpc_id

  ingress {
    description     = "HTTPS from EKS workloads"
    from_port       = 443
    to_port         = 443
    protocol        = "tcp"
    security_groups = var.allowed_sg_ids
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = merge(var.tags, { Name = "${var.domain_name}-sg" })
}

resource "aws_opensearch_domain" "this" {
  domain_name    = var.domain_name
  engine_version = var.engine_version

  cluster_config {
    instance_type            = var.instance_type
    instance_count           = var.instance_count
    zone_awareness_enabled   = true
    zone_awareness_config { availability_zone_count = 2 }
    dedicated_master_enabled = false
  }

  ebs_options {
    ebs_enabled = true
    volume_type = "gp3"
    volume_size = var.volume_size_gb
    throughput  = 250
  }

  vpc_options {
    subnet_ids         = var.subnet_ids
    security_group_ids = [aws_security_group.this.id]
  }

  encrypt_at_rest { enabled = true }
  node_to_node_encryption { enabled = true }

  domain_endpoint_options {
    enforce_https       = true
    tls_security_policy = "Policy-Min-TLS-1-2-PFS-2023-10"
  }

  advanced_security_options {
    enabled                        = true
    internal_user_database_enabled = true
    master_user_options {
      master_user_name     = var.master_user_name
      master_user_password = random_password.master.result
    }
  }

  log_publishing_options {
    enabled                  = true
    log_type                 = "INDEX_SLOW_LOGS"
    cloudwatch_log_group_arn = aws_cloudwatch_log_group.slow.arn
  }

  access_policies = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { AWS = "*" }
      Action    = "es:*"
      Resource  = "arn:aws:es:${var.region}:${var.account_id}:domain/${var.domain_name}/*"
    }]
  })

  tags = var.tags
}

resource "aws_cloudwatch_log_group" "slow" {
  name              = "/aws/opensearch/${var.domain_name}/slow"
  retention_in_days = 14
  tags              = var.tags
}

# Allow OpenSearch to publish logs into the CloudWatch group above.
resource "aws_cloudwatch_log_resource_policy" "es" {
  policy_name = "${var.domain_name}-log-policy"
  policy_document = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "es.amazonaws.com" }
      Action    = ["logs:PutLogEvents", "logs:CreateLogStream"]
      Resource  = "${aws_cloudwatch_log_group.slow.arn}:*"
    }]
  })
}
