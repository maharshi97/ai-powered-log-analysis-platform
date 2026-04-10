###############################################################################
# IRSA roles — IAM Roles for Service Accounts. The trust policy ties each
# role to a specific Kubernetes service account via the cluster OIDC issuer.
###############################################################################

# ----- AI analyzer role -----
data "aws_iam_policy_document" "ai_analyzer_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    effect  = "Allow"
    principals {
      type        = "Federated"
      identifiers = [var.oidc_provider_arn]
    }
    condition {
      test     = "StringEquals"
      variable = "${var.oidc_provider_url}:sub"
      values   = ["system:serviceaccount:ai-logs:ai-analyzer"]
    }
  }
}

resource "aws_iam_role" "ai_analyzer" {
  name               = "${var.name_prefix}-ai-analyzer"
  assume_role_policy = data.aws_iam_policy_document.ai_analyzer_trust.json
  tags               = var.tags
}

data "aws_iam_policy_document" "ai_analyzer_policy" {
  statement {
    sid     = "OpenSearchAccess"
    effect  = "Allow"
    actions = ["es:ESHttpGet", "es:ESHttpPost", "es:ESHttpHead", "es:ESHttpPut"]
    resources = ["${var.opensearch_arn}/*"]
  }

  statement {
    sid       = "ReadOpenAISecret"
    effect    = "Allow"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = ["arn:aws:secretsmanager:*:*:secret:${var.name_prefix}/openai-*"]
  }
}

resource "aws_iam_role_policy" "ai_analyzer" {
  name   = "${var.name_prefix}-ai-analyzer-policy"
  role   = aws_iam_role.ai_analyzer.id
  policy = data.aws_iam_policy_document.ai_analyzer_policy.json
}

# ----- Fluentd role -----
data "aws_iam_policy_document" "fluentd_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    effect  = "Allow"
    principals {
      type        = "Federated"
      identifiers = [var.oidc_provider_arn]
    }
    condition {
      test     = "StringEquals"
      variable = "${var.oidc_provider_url}:sub"
      values   = ["system:serviceaccount:logging:fluentd"]
    }
  }
}

resource "aws_iam_role" "fluentd" {
  name               = "${var.name_prefix}-fluentd"
  assume_role_policy = data.aws_iam_policy_document.fluentd_trust.json
  tags               = var.tags
}

data "aws_iam_policy_document" "fluentd_policy" {
  statement {
    sid       = "OpenSearchWrite"
    effect    = "Allow"
    actions   = ["es:ESHttpPost", "es:ESHttpPut"]
    resources = ["${var.opensearch_arn}/*"]
  }
}

resource "aws_iam_role_policy" "fluentd" {
  name   = "${var.name_prefix}-fluentd-policy"
  role   = aws_iam_role.fluentd.id
  policy = data.aws_iam_policy_document.fluentd_policy.json
}
