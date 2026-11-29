terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
    tls = { source = "hashicorp/tls", version = "~> 4.0" }
  }
  # The backend block is a limitation of the Terraform language itself - it doesn't support
  # var.*/interpolation, so the values here must be literals. Anyone reusing this codebase
  # needs to replace the bucket/dynamodb_table with the actual names produced by applying
  # their own bootstrap.tf (in the repo root).
  backend "s3" {
    bucket         = "replace-with-your-tfstate-bucket"
    key            = "oidc/terraform.tfstate"
    region         = "ap-northeast-1"
    dynamodb_table = "platform-tflock"
    encrypt        = true
  }
}
provider "aws" {
  region = var.aws_region
  default_tags {
    tags = { project = var.project_name, managedBy = "terraform", layer = "oidc-bootstrap" }
  }
}
