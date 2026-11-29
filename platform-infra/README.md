# platform-infra

[English](README.md) | [繁體中文](README.zh-TW.md)

> Architecture experiment requiring manual configuration. Read the [project overview](../README.md) and [setup constraints](../docs/EXPERIMENT-SETUP.md) first. Cloud operations and image publishing are disabled by default.

Cloud infrastructure managed with Terraform, paired with GitHub Actions + OIDC for fully automated CI/CD. The core design principle is **provider isolation**: all AWS-specific resource definitions live in a single module, while the root module depends only on a provider-agnostic set of outputs. Migrating to a different cloud only requires rewriting that module; everything else stays untouched.

## What this infrastructure builds

- A dual-AZ VPC (public/private subnets, IGW, route tables)
- A security group that only opens 80/443 - no SSH (nodes are reached over SSM instead)
- An ECR image repository (immutable image tags, scan-on-push enabled)
- An IAM role for EC2 nodes (full SSM access + read-only ECR)
- A monthly cost budget with three-tier (33% / 66% / 100%) email alerts
- A GitHub OIDC trust relationship so GitHub Actions can operate on AWS with short-lived credentials, with no long-lived keys stored anywhere

## Architecture

```
Local machine (edit .tf)
      │ git push
      ▼
GitHub repo (platform-infra)
      │ PR / push to main / manual trigger
      ▼
GitHub Actions Runner ──OIDC exchange──▶ AWS STS ──▶ IAM Role ──▶ AWS API
```

```
platform-infra/
├── main.tf, variables.tf, outputs.tf     # Root: wires up the module, re-exports its generic contract
├── backend.tf                            # S3 remote state + DynamoDB lock
├── bootstrap.tf                          # One-time: creates the state bucket and lock table
├── bootstrap-oidc/                       # Separate state: GitHub OIDC trust relationship and three CI roles
├── policy/portability.rego               # OPA policy: rejects K8s manifests with hardcoded registry addresses
├── .github/workflows/                    # terraform-plan / apply / destroy, deploy to the verification host
└── modules/
    └── aws-infra/                        # Everything AWS-specific; this is the only thing a cloud migration touches
        ├── network.tf                    # VPC, dual-AZ subnets, IGW, routing
        ├── security.tf                   # Security groups
        ├── registry.tf                   # ECR
        ├── iam.tf                        # IAM role / instance profile for nodes
        ├── budget.tf                     # Cost alerts
        └── outputs.tf                    # Provider-agnostic contract (see below)
```

### Provider-agnostic contract

`modules/aws-infra/outputs.tf` deliberately uses provider-neutral names instead of AWS-specific terms like `vpc_id` or `ecr_url`:

| Output | Description |
|---|---|
| `network_id` | ID of the network hosting the workloads |
| `public_subnet_ids` / `private_subnet_ids` | Subnet lists |
| `node_security_group_id` | Security group used by the nodes |
| `registry_url` | Container image registry address |
| `node_instance_profile` | IAM instance profile for the nodes |

To migrate to another cloud provider, add a new `modules/gcp-infra/` (or similar) that exposes outputs under the same names; the root `main.tf` only needs a one-line change to `source`, and every workflow, variable, and higher-level piece of logic is left untouched.

## GitHub Actions workflows

| Workflow | Trigger | Role used | What it does |
|---|---|---|---|
| `infra-terraform-plan.yml` | Manual, explicit opt-in | `gha_plan` (read-only) | Runs `terraform plan`; check the restricted Actions log |
| `infra-terraform-apply.yml` | Manual, explicit opt-in | `gha_apply` | Runs `terraform apply -auto-approve` |
| `infra-terraform-destroy.yml` | manual (can be scheduled) | `gha_apply` | Destroys the specified resources to control idle cost |
| `infra-deploy-app.yml` | manual | `gha_apply` | Pulls the latest image on the verification host via SSM and restarts the container |

All OIDC subjects match the configured owner and repository exactly. In this monorepo the roles share a repository trust boundary; they are not isolated by workflow filename. The plan role trusts main; the apply role trusts main and the production environment; the app/UI artifact role trusts main. Restrict repository writers and configure environment protection in the deployment repository.

## Prerequisites

- An AWS account with an available administrative identity (AWS CloudShell is recommended)
- Terraform >= 1.5
- A GitHub account or organization, and a repo forked/created from this one

## Setup

### 1. Create the remote state backend

The checked-in backend is a placeholder. First prepare an isolated local-state bootstrap configuration; do not run the following legacy commands against the placeholder S3 backend. See [setup constraints](../docs/EXPERIMENT-SETUP.md).

```bash
terraform init
terraform apply -target=aws_s3_bucket.tfstate -target=aws_dynamodb_table.tflock
```

Take the bucket name and DynamoDB table name produced by `apply` and fill them into `backend.tf` (this block is a Terraform language limitation - it can't reference variables, so it must be a literal value), then migrate to the remote backend:

```bash
terraform init -migrate-state
```

### 2. Create the GitHub OIDC trust relationship

```bash
cd bootstrap-oidc
cat > terraform.tfvars << 'EOF'
github_org = "<your GitHub user or organization name>"
EOF
terraform init
terraform apply
```

Once applied, note down the ARNs of the three roles:

```bash
terraform output gha_plan_role_arn
terraform output gha_apply_role_arn
terraform output gha_app_deploy_role_arn
```

### 3. Configure GitHub repository variables

Under **Settings -> Secrets and variables -> Actions -> Variables**, add:

| Name | Value |
|---|---|
| `AWS_REGION` | e.g. `ap-northeast-1` |
| `GHA_PLAN_ROLE_ARN` | the `gha_plan_role_arn` output from the previous step |
| `GHA_APPLY_ROLE_ARN` | the `gha_apply_role_arn` output from the previous step |
| `PROJECT_NAME` | project name (maps to the `project_name` variable) |
| `ALERT_EMAIL` | mailbox that receives cost alerts |
| `SERVICE_NAME` | name of the container/service deployed to the verification host |
| `GHCR_OWNER` | GHCR account hosting the application image (lowercase) |

Cloud operations are disabled by default. After configuring a private deployment repository and setting `EXPERIMENTAL_DEPLOYMENT_ENABLED=true`, run the cloud workflows manually from main. Terraform plans are no longer posted to PR comments; run logs still require restricted access.

## Relationship to the application code

This directory manages infrastructure only; it doesn't build or push any application image itself. `app/`, `platform-agent/`, and `platform-backend/` each own their own CI/CD (`.github/workflows/app-docker-publish.yml`, `agent-ci-cd.yml`, `backend-ci-cd.yml`) — building the image, pushing to GHCR/ECR, and updating the GitOps manifests under `platform-gitops/`. `infra-deploy-app.yml` here is a separate, manually-triggered path used only to roll the standalone verification EC2 host onto whatever image tag is already in GHCR, independent of the GitOps/ArgoCD-managed cluster deployment.

## Cost

This experiment includes EC2, RDS, storage, networking and model-service usage. Costs depend on your configuration and workload. Set a budget before deployment; the compute destroy workflow does not remove all billable resources. No fixed cost estimate is provided.

## Known trade-offs

- `bootstrap.tf` (creates the state bucket) and `bootstrap-oidc/` (creates the OIDC trust relationship) are only ever applied manually, once, from a local machine/CloudShell using an administrative identity. This is deliberate: letting CI manage the IAM role it authenticates as would let it pull the ladder up under itself.
- The CI apply role currently attaches `PowerUserAccess` for demonstration purposes; for production use, it should be narrowed to a custom policy scoped to VPC / EC2 / ECR / IAM (limited) / Budgets / S3 / DynamoDB.
- `terraform.tfstate` exists only in S3 - losing it would cause Terraform to assume resources don't exist and attempt to recreate them, so make sure S3 versioning and access controls are configured correctly.
