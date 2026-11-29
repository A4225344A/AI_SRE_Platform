# 平台基礎建設

[English](README.md) | 繁體中文 | [專案首頁](../README.md)

這是需要自行設定的 Terraform 架構實驗，不是可直接套用到正式環境的部署成品。請先閱讀[實驗設定與限制](../docs/EXPERIMENT-SETUP.md)。雲端 workflows 預設停用，完整平台尚未在空白 AWS 帳號完成端到端驗證。

## 架構與資源

根模組負責組合設定，AWS 資源集中在 `modules/aws-infra/`。這種結構方便辨識供應商相依範圍；實際移轉其他雲端仍需檢查 IAM、workflows、網路與服務差異，不能保證只替換一個模組就能完成。

主要資源涵蓋雙可用區 VPC、公私有子網路、路由與安全群組、ECR、EC2／K3s、RDS、備份、通知及預算。GitHub Actions 透過 OIDC 取得短期 AWS 憑證；應用服務仍有其他憑證需求，請勿把 OIDC 誤解成整個平台完全沒有長期金鑰。

```mermaid
flowchart LR
  Human[操作者完成私人環境設定] --> Manual[main 分支手動 workflow]
  Manual --> Runner[GitHub Actions]
  Runner --> OIDC[OIDC / AWS STS]
  OIDC --> IAM[IAM Role]
  IAM --> AWS[AWS API]
```

```text
platform-infra/
├── main.tf / variables.tf / outputs.tf
├── backend.tf
├── bootstrap.tf
├── bootstrap-oidc/
├── account-level/cloudfront-ui/
├── policy/portability.rego
├── scripts/
└── modules/aws-infra/
```

Workflows 位於整個專案根目錄 `.github/workflows/`。

## 模組輸出介面

| 輸出 | 用途 |
| --- | --- |
| `network_id` | 工作負載所在網路的 ID |
| `public_subnet_ids`／`private_subnet_ids` | 子網路清單 |
| `node_security_group_id` | 節點使用的安全群組 |
| `registry_url` | 容器 registry 位址 |
| `node_instance_profile` | 節點使用的 instance profile |

其他輸出包含資料庫端點、節點位址與服務識別資訊。金鑰相關輸出已標記 `sensitive`，但 Terraform state 仍可能持有實際秘密值，必須另外保護。

## GitHub Actions

下列雲端工作都要求 `EXPERIMENTAL_DEPLOYMENT_ENABLED=true`，並從 main 手動執行：

| Workflow | Role | 用途 |
| --- | --- | --- |
| `infra-terraform-plan.yml` | `gha_plan` | 產生 plan，不再貼到公開 PR 留言 |
| `infra-terraform-apply.yml` | `gha_apply` | 建立 plan 後套用 |
| `infra-terraform-destroy.yml` | `gha_apply` | 移除指定的部分運算資源 |
| `infra-deploy-app.yml` | `gha_apply` | 透過 SSM 更新獨立驗證主機上的容器 |

OIDC subject 精確匹配設定的 owner／repository。Plan role 信任 main，apply role 信任 main 與 `production` environment，app/UI artifact role 信任 main。同一 monorepo 內的角色共用 repository 信任邊界，不會依 workflow 檔名自動隔離。

`production` environment 是否要求人工核准，取決於 GitHub repository 的實際保護設定；只在 YAML 寫 environment 名稱並不會自動建立審核規則。

## 設定前提

- 自己的隔離 AWS 實驗帳號及適當管理身分。
- Terraform 1.5 以上及必要的 AWS 操作工具。
- 自己的 GitHub repository／組織設定。
- 預算、資料保留與清理策略。

## 設定順序

### 1. 先建立遠端 state backend

目前 `backend.tf` 的 bucket 是佔位值，不能直接依舊版指令執行 `terraform init`。請先準備隔離、本機 state 的 bootstrap 設定，建立 S3 bucket 與 DynamoDB lock table，再填回各 root module 的 backend。

Backend 欄位使用具體設定值；不要把自己的實際環境設定提交到公開展示 repository。遷移既有本機 state 時使用：

```bash
terraform init -migrate-state
```

此指令必須在 backend 已正確設定、且清楚掌握要遷移哪份 state 的情況下操作。本機 bootstrap state 同樣可能含機敏資訊。

### 2. 建立 GitHub OIDC 關係

在 `bootstrap-oidc/` 設定自己的 `github_org`，以及 `infra_repo_name`、`app_repo_name`、`ui_repo_name`。本專案是 monorepo，三個名稱應指向自己的同一個 repository，預設範例為 `platform`。

也需設定自己的 backend 與 CloudFront distribution ID。完成後再執行 `terraform init`、檢閱 `terraform plan`，最後才 `terraform apply`。套用後可讀取：

```bash
terraform output gha_plan_role_arn
terraform output gha_apply_role_arn
terraform output gha_app_deploy_role_arn
```

### 3. 設定私人部署 repository

| Variable | 用途 |
| --- | --- |
| `AWS_REGION` | AWS 區域，例如 `ap-northeast-1` |
| `GHA_PLAN_ROLE_ARN` | Plan role ARN |
| `GHA_APPLY_ROLE_ARN` | Apply role ARN |
| `GHA_APP_DEPLOY_ROLE_ARN` | App／UI artifact role ARN |
| `PROJECT_NAME` | 工作流程使用的專案名稱；也需核對 Terraform 的 `project_name` 設定 |
| `ALERT_EMAIL` | 通知信箱 |
| `SERVICE_NAME` | 驗證主機使用的服務／容器名稱 |
| `GHCR_OWNER` | 映像帳號，使用小寫 |
| `EXPERIMENTAL_DEPLOYMENT_ENABLED` | 設為 `true` 才啟用手動雲端工作 |

其他 Variables／Secrets 以各 workflow 引用為準。Plan／apply 日誌仍可能包含環境資訊，請在受控私人環境執行。

## 與應用程式的關係

`app/`、`platform-agent/`、`platform-backend/` 使用各自的建置／發布 workflow，發布映像並更新 `platform-gitops/`。GHCR 發布需另外啟用 `EXPERIMENTAL_PUBLISH_ENABLED`；ECR 備份還需雲端開關與 main 手動執行。

`infra-deploy-app.yml` 處理獨立驗證 EC2 主機，不等於 Argo CD 管理的叢集部署。CloudFront UI 使用獨立的[帳號層級 stack](account-level/cloudfront-ui/README.zh-TW.md)。

## 費用與已知限制

EC2、RDS、儲存、網路與模型服務都可能產生費用，依設定及用量而定。運算資源 destroy workflow 不會清除所有持續計費資源，也不是完整的帳號清理工具。

Bootstrap 與 OIDC 應在受控環境手動操作。現有 apply role 使用展示用途的 `PowerUserAccess` 與額外 IAM policy，尚未完成正式環境最小權限驗證。

State 遺失或使用錯誤 state 可能造成錯誤的資源計畫；請保護 S3、本機 state、版本與存取權限。修改目前程式不會自動清理舊 Git 歷史、既有日誌或之前建立的雲端資源。
