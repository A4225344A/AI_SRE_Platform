variable "project_name" {
  type    = string
  default = "platform"
}

variable "aws_region" {
  type    = string
  default = "ap-northeast-1"
}

# No default value - this deliberately forces anyone reusing this codebase to fill it in
# themselves. If the OIDC trust relationship defaulted to someone else's account/org name,
# forgetting to change it would open an AssumeRole door for the wrong GitHub account.
variable "github_org" {
  type        = string
  description = "GitHub user or organization name (used in the OIDC trust's sub condition, e.g. repo:<github_org>/<repo>:...)"
}

variable "infra_repo_name" {
  type    = string
  default = "platform"
}

variable "app_repo_name" {
  type    = string
  default = "platform"
}

variable "ui_repo_name" {
  type    = string
  default = "platform"
}

variable "cloudfront_ui_distribution_id" {
  type        = string
  default     = "REPLACE_WITH_YOUR_DISTRIBUTION_ID"
  description = "CloudFront distribution ID for the EngOps UI deployment workflow."
}

variable "ui_bucket_name" {
  type        = string
  default     = ""
  description = "S3 bucket used by the EngOps UI deployment workflow. Defaults to <project>-engops-ui-<account-id>."
}
