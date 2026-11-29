# oidc-bootstrap.tf
# This file lives in its own bootstrap-oidc/ subdirectory as an independent root module with
# its own state (key = oidc/terraform.tfstate, see provider.tf) - and this isn't just a comment
# for show: CI's terraform init/plan/apply all run from the repo root, so it physically never
# sees this subdirectory and can never touch the IAM roles defined here, which keeps CI from
# being able to pull the ladder up under itself. This file is only ever applied manually, by a
# human, from CloudShell under an admin identity, and is left untouched afterward.

data "tls_certificate" "github" {
  url = "https://token.actions.githubusercontent.com/.well-known/openid-configuration"
}

# The lock table created by bootstrap.tf (a separate state in the repo root); read its ARN here via a data source
data "aws_dynamodb_table" "tflock" {
  name = "${var.project_name}-tflock"
}

data "aws_caller_identity" "current" {}

locals {
  ui_bucket_name = var.ui_bucket_name != "" ? var.ui_bucket_name : "${var.project_name}-engops-ui-${data.aws_caller_identity.current.account_id}"
}

resource "aws_iam_openid_connect_provider" "github" {
  url             = "https://token.actions.githubusercontent.com"
  client_id_list  = ["sts.amazonaws.com"]
  thumbprint_list = [data.tls_certificate.github.certificates[0].sha1_fingerprint]
}

# Role for plan access: the workflow is manual-only on main.
resource "aws_iam_role" "gha_plan" {
  name = "${var.project_name}-gha-plan"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = { "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com" }
        StringLike = {
          "token.actions.githubusercontent.com:sub" = [
            "repo:${var.github_org}/${var.infra_repo_name}:ref:refs/heads/main"
          ]
        }
      }
    }]
  })
}
resource "aws_iam_role_policy_attachment" "gha_plan_readonly" {
  role       = aws_iam_role.gha_plan.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

# Warning: attaching only ReadOnlyAccess isn't enough - terraform plan acquires a state lock
# first by default, and writing to the DynamoDB lock table requires PutItem/DeleteItem, which
# ReadOnlyAccess doesn't grant. Without this, plan fails at the "Acquiring state lock" step
# with an AccessDeniedException.
resource "aws_iam_role_policy" "gha_plan_state_lock" {
  name = "${var.project_name}-gha-plan-state-lock"
  role = aws_iam_role.gha_plan.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:DeleteItem"]
      Resource = data.aws_dynamodb_table.tflock.arn
    }]
  })
}

# Role for jobs that actually change resources: usable only on a push to main, a manual
# workflow_dispatch, or a job carrying environment: production.
# The sub condition carries two formats (StringLike treats the array as an OR):
#   - "...:environment:production" -> jobs like terraform-apply.yml / deploy-app.yml that set
#     environment: production (goes through manual approval)
#   - "...:ref:refs/heads/main"    -> scheduled or environment-less jobs like
#     terraform-destroy.yml (must run unattended and can't block waiting on approval),
#     otherwise the nightly destroy schedule would sit stuck waiting on a human forever
resource "aws_iam_role" "gha_apply" {
  name = "${var.project_name}-gha-apply"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = { "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com" }
        StringLike = {
          "token.actions.githubusercontent.com:sub" = [
            "repo:${var.github_org}/${var.infra_repo_name}:environment:production",
            "repo:${var.github_org}/${var.infra_repo_name}:ref:refs/heads/main"
          ]
        }
      }
    }]
  })
}
# PowerUserAccess is attached here for demonstration purposes; for production use it should
# be narrowed to a custom policy scoped to VPC/EC2/ECR/IAM (limited)/Budgets/S3/DynamoDB -
# least privilege applies here too, see "Known trade-offs" in the README.
resource "aws_iam_role_policy_attachment" "gha_apply_scoped" {
  role       = aws_iam_role.gha_apply.name
  policy_arn = "arn:aws:iam::aws:policy/PowerUserAccess"
}

# PowerUserAccess deliberately excludes nearly all iam:* actions (including reads), but the
# platform-node-role/-profile in modules/aws-infra/iam.tf is a harmless EC2 node role that's
# normally managed as part of the main state, so gha_apply needs a precisely scoped exception
# to manage it - the Resource is locked down to exactly these two names, excluding
# gha_plan/gha_apply/the OIDC provider itself, so CI still can never touch its own
# authentication chain.
resource "aws_iam_role_policy" "gha_apply_node_iam" {
  name = "${var.project_name}-gha-apply-node-iam"
  role = aws_iam_role.gha_apply.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        # iam:Get*/iam:List* covers GetRole, ListRolePolicies, ListAttachedRolePolicies,
        # ListInstanceProfilesForRole, ListRoleTags, and the other read actions the provider
        # uses during a refresh - granting them all up front avoids AccessDenied errors
        # trickling in one missing permission at a time on future refreshes.
        "iam:Get*", "iam:List*",
        "iam:CreateRole", "iam:DeleteRole", "iam:TagRole", "iam:UntagRole",
        "iam:AttachRolePolicy", "iam:DetachRolePolicy",
        # node_ai uses an inline policy (aws_iam_role_policy) rather than an attached managed
        # policy - AttachRolePolicy doesn't cover this; creating/updating requires
        # PutRolePolicy and deleting requires DeleteRolePolicy, so both are added here,
        # otherwise a future destroy would hit the same kind of permission gap.
        "iam:PutRolePolicy", "iam:DeleteRolePolicy",
        "iam:CreateInstanceProfile", "iam:DeleteInstanceProfile",
        "iam:TagInstanceProfile", "iam:UntagInstanceProfile",
        "iam:AddRoleToInstanceProfile", "iam:RemoveRoleFromInstanceProfile",
        "iam:PassRole"
      ]
      Resource = [
        "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/${var.project_name}-node-role",
        "arn:aws:iam::${data.aws_caller_identity.current.account_id}:instance-profile/${var.project_name}-node-profile"
      ]
    }]
  })
}

# W3 task 10:main state now manages the RDS snapshot backup Lambda role.
# PowerUserAccess can create Lambda/EventBridge/S3/RDS resources, but IAM is
# deliberately excluded, so gha_apply needs a narrow exception for this one
# service role and its inline/managed policy attachments.
resource "aws_iam_role_policy" "gha_apply_backup_lambda_iam" {
  name = "${var.project_name}-gha-apply-backup-lambda-iam"
  role = aws_iam_role.gha_apply.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "ManageBackupLambdaRole"
        Effect = "Allow"
        Action = [
          "iam:Get*", "iam:List*",
          "iam:CreateRole", "iam:DeleteRole", "iam:TagRole", "iam:UntagRole",
          "iam:AttachRolePolicy", "iam:DetachRolePolicy",
          "iam:PutRolePolicy", "iam:DeleteRolePolicy"
        ]
        Resource = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/${var.project_name}-rds-snapshot-backup-lambda"
      },
      {
        Sid      = "PassBackupLambdaRoleToLambda"
        Effect   = "Allow"
        Action   = "iam:PassRole"
        Resource = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/${var.project_name}-rds-snapshot-backup-lambda"
        Condition = {
          StringEquals = {
            "iam:PassedToService" = "lambda.amazonaws.com"
          }
        }
      }
    ]
  })
}

# W3:main state also owns the LiteLLM Bedrock IAM user/access key/policy.
# Terraform refreshes these during plan/apply, so gha_apply needs a second
# narrow IAM exception in addition to node role and backup Lambda role access.
resource "aws_iam_role_policy" "gha_apply_litellm_bedrock_iam" {
  name = "${var.project_name}-gha-apply-litellm-bedrock-iam"
  role = aws_iam_role.gha_apply.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "ManageLiteLLMBedrockUser"
        Effect = "Allow"
        Action = [
          "iam:Get*", "iam:List*",
          "iam:CreateUser", "iam:DeleteUser", "iam:TagUser", "iam:UntagUser",
          "iam:CreateAccessKey", "iam:DeleteAccessKey", "iam:UpdateAccessKey",
          "iam:PutUserPolicy", "iam:DeleteUserPolicy"
        ]
        Resource = [
          "arn:aws:iam::${data.aws_caller_identity.current.account_id}:user/service/${var.project_name}-litellm-bedrock",
          "arn:aws:iam::${data.aws_caller_identity.current.account_id}:user/${var.project_name}-litellm-bedrock"
        ]
      }
    ]
  })
}

# W3 task 11 follow-up:main state also owns a scoped SES IAM user/access key
# for ai-agent notifications. PowerUserAccess excludes IAM, so gha_apply needs
# a narrow exception for this one service user.
resource "aws_iam_role_policy" "gha_apply_ai_agent_ses_iam" {
  name = "${var.project_name}-gha-apply-ai-agent-ses-iam"
  role = aws_iam_role.gha_apply.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "ManageAiAgentSesUser"
        Effect = "Allow"
        Action = [
          "iam:Get*", "iam:List*",
          "iam:CreateUser", "iam:DeleteUser", "iam:TagUser", "iam:UntagUser",
          "iam:CreateAccessKey", "iam:DeleteAccessKey", "iam:UpdateAccessKey",
          "iam:PutUserPolicy", "iam:DeleteUserPolicy"
        ]
        Resource = [
          "arn:aws:iam::${data.aws_caller_identity.current.account_id}:user/service/${var.project_name}-ai-agent-ses",
          "arn:aws:iam::${data.aws_caller_identity.current.account_id}:user/${var.project_name}-ai-agent-ses"
        ]
      }
    ]
  })
}

# --- For the platform-app repo to push to ECR (image fallback: GHCR is primary, ECR is backup) ---
# Scope is deliberately kept separate from gha_apply: only push access to this one ECR repo is
# granted, with no VPC/IAM/Budget/SSM permissions attached - this role's only responsibility is
# pushing images to ECR.
resource "aws_iam_role" "gha_app_deploy" {
  name = "${var.project_name}-gha-app-deploy"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = { "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com" }
        # This role is for deployable app artifacts, not Terraform changes.
        StringLike = {
          "token.actions.githubusercontent.com:sub" = [
            "repo:${var.github_org}/${var.app_repo_name}:ref:refs/heads/main",
            "repo:${var.github_org}/${var.ui_repo_name}:ref:refs/heads/main"
          ]
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "gha_app_deploy_ecr_push" {
  name = "${var.project_name}-gha-app-deploy-ecr-push"
  role = aws_iam_role.gha_app_deploy.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "EcrAuth"
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken"]
        Resource = "*" # AWS requires this action to use *; it does not support resource-level restriction
      },
      {
        Sid    = "EcrPushThisRepoOnly"
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage",
          "ecr:InitiateLayerUpload", "ecr:UploadLayerPart",
          "ecr:CompleteLayerUpload", "ecr:PutImage"
        ]
        Resource = "arn:aws:ecr:${var.aws_region}:${data.aws_caller_identity.current.account_id}:repository/${var.project_name}-service"
      }
    ]
  })
}

resource "aws_iam_role_policy" "gha_app_deploy_engops_ui" {
  name = "${var.project_name}-gha-app-deploy-engops-ui"
  role = aws_iam_role.gha_app_deploy.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "ListUiBucket"
        Effect = "Allow"
        Action = [
          "s3:GetBucketLocation",
          "s3:ListBucket"
        ]
        Resource = "arn:aws:s3:::${local.ui_bucket_name}"
      },
      {
        Sid    = "PublishUiObjects"
        Effect = "Allow"
        Action = [
          "s3:DeleteObject",
          "s3:GetObject",
          "s3:PutObject"
        ]
        Resource = "arn:aws:s3:::${local.ui_bucket_name}/*"
      },
      {
        Sid    = "InvalidateUiDistribution"
        Effect = "Allow"
        Action = [
          "cloudfront:CreateInvalidation",
          "cloudfront:GetDistribution",
          "cloudfront:GetInvalidation"
        ]
        Resource = "arn:aws:cloudfront::${data.aws_caller_identity.current.account_id}:distribution/${var.cloudfront_ui_distribution_id}"
      }
    ]
  })
}

output "gha_plan_role_arn" { value = aws_iam_role.gha_plan.arn }
output "gha_apply_role_arn" { value = aws_iam_role.gha_apply.arn }
output "gha_app_deploy_role_arn" { value = aws_iam_role.gha_app_deploy.arn }
