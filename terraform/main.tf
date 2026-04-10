###############################################################################
# Root module — wires together VPC, EKS, OpenSearch, and IAM modules.
# Each module is intentionally small and self-contained for readability.
###############################################################################

provider "aws" {
  region = var.region
  default_tags {
    tags = merge(var.tags, { Environment = var.environment })
  }
}

data "aws_caller_identity" "current" {}
data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  name_prefix = "${var.project_name}-${var.environment}"
  azs         = slice(data.aws_availability_zones.available.names, 0, 3)
}

module "vpc" {
  source       = "./modules/vpc"
  name_prefix  = local.name_prefix
  vpc_cidr     = var.vpc_cidr
  azs          = local.azs
  cluster_name = "${local.name_prefix}-eks"
  tags         = var.tags
}

module "eks" {
  source = "./modules/eks"

  cluster_name        = "${local.name_prefix}-eks"
  cluster_version     = var.eks_cluster_version
  vpc_id              = module.vpc.vpc_id
  private_subnet_ids  = module.vpc.private_subnet_ids
  node_instance_types = var.eks_node_instance_types
  node_desired_size   = var.eks_node_desired_size
  node_min_size       = var.eks_node_min_size
  node_max_size       = var.eks_node_max_size
  tags                = var.tags
}

module "opensearch" {
  source = "./modules/opensearch"

  domain_name        = "${local.name_prefix}-logs"
  engine_version     = var.opensearch_engine_version
  instance_type      = var.opensearch_instance_type
  instance_count     = var.opensearch_instance_count
  volume_size_gb     = var.opensearch_volume_size_gb
  vpc_id             = module.vpc.vpc_id
  subnet_ids         = slice(module.vpc.private_subnet_ids, 0, 2)
  allowed_sg_ids     = [module.eks.cluster_security_group_id]
  master_user_name   = "admin"
  account_id         = data.aws_caller_identity.current.account_id
  region             = var.region
  tags               = var.tags
}

module "iam" {
  source = "./modules/iam"

  name_prefix       = local.name_prefix
  oidc_provider_arn = module.eks.oidc_provider_arn
  oidc_provider_url = module.eks.oidc_provider_url
  opensearch_arn    = module.opensearch.domain_arn
  tags              = var.tags
}
