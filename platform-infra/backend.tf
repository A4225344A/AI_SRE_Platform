# This file is generated dynamically: after applying bootstrap.tf, look up the actual bucket
# and table names with `terraform state show` and populate them here. Terraform backend blocks
# don't support variable interpolation, so if you're reusing this codebase with your own AWS
# account, rerun the bootstrap process to produce your own version of this file.
terraform {
  backend "s3" {
    bucket         = "replace-with-your-tfstate-bucket"
    key            = "platform/terraform.tfstate"
    region         = "ap-northeast-1"
    dynamodb_table = "platform-tflock"
    encrypt        = true
  }
}
