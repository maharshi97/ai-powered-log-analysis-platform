# Remote backend — bootstrap the bucket + DynamoDB lock table once via a separate stack.
# Key includes the workspace so dev/staging/prod are isolated.
terraform {
  backend "s3" {
    bucket         = "mp-tfstate-ai-log-analysis"
    key            = "ai-log-analysis-platform/terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = "mp-tfstate-locks"
    encrypt        = true
  }
}
