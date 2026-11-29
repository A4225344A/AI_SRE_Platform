# CloudFront UI 入口

[English](README.md) | 繁體中文 | [基礎建設中文版](../../README.zh-TW.md) | [專案首頁](../../../README.md)

這是需自行設定的帳號層級 Terraform 實驗 stack。請先閱讀[設定限制](../../../docs/EXPERIMENT-SETUP.md)，雲端操作預設停用。

## 建立的資源

- S3 UI 靜態檔案 bucket。
- CloudFront Origin Access Control（OAC）。
- CloudFront distribution。
- 可選的 `/api/*` 路由，轉送到 `engops-api` 的 ALB／Gateway origin。
- 可選的 Route53 A／AAAA alias records。

此 stack 與根目錄的平台運算資源分開管理，不要加入日常運算資源的 apply／destroy 流程。

## 第一次套用

先完成 backend bucket／lock table 的 bootstrap，並將 `provider.tf` 的 bucket 佔位值改為自己的私人環境設定。以下指令從整個專案根目錄開始：

```bash
cd platform-infra/account-level/cloudfront-ui
cp example.tfvars terraform.tfvars
```

檢閱並填妥設定後，才執行：

```bash
terraform init
terraform plan
terraform apply
```

`example.tfvars` 預設只有 S3 UI origin，使用 CloudFront 預設網域與憑證，並上傳測試首頁，可先驗證 S3／OAC。`terraform.tfvars` 為本機設定，不要提交到公開 repository。

## GitHub Actions

使用根目錄的 `.github/workflows/infra-cloudfront-ui-terraform.yml`。需先設定 `EXPERIMENTAL_DEPLOYMENT_ENABLED=true`，再從 main 手動執行。

第一次驗證可使用：

```text
cloudfront_aliases_json: []
create_route53_records: false
engops_api_origin_domain_name: 留空
upload_placeholder_index: true
```

Workflow 先以 plan role 執行 plan，成功後 apply job 使用 apply role，並指定 `production` environment。是否等待人工核准取決於 repository 的 environment protection，必須另外設定。

此流程不會上傳儲存的 `tfplan` artifact，因為 origin 自訂 header 可能含秘密。State 與執行日誌仍須保護；此措施不代表所有部署輸出都不含機敏資訊。

## 自訂網域

使用 CloudFront aliases 時，請提供 `us-east-1` 的 ACM 憑證。以下全是範例值：

```hcl
cloudfront_aliases     = ["engops.example.com"]
acm_certificate_arn    = "arn:aws:acm:us-east-1:123456789012:certificate/..."
route53_zone_id        = "Z..."
create_route53_records = true
```

## API 路由

先讓 `engops-api` 有穩定的 ALB／Gateway origin，再設定：

```hcl
engops_api_origin_domain_name     = "example-alb.ap-northeast-1.elb.amazonaws.com"
engops_api_origin_protocol_policy = "https-only"
```

GitHub Actions Secret `ENGOPS_API_ORIGIN_VERIFY_TOKEN` 必須與後端部署載入的同名 Token 一致。CloudFront 轉送 `/api/*` 時會帶入 `X-EngOps-Origin-Verify`；來源驗證啟用後，後端拒絕缺少該 header 或合法內部 Bearer Token 的直接 origin 請求。

這是 origin 邊界驗證，不是使用者登入／授權。不要因此直接公開含真實資料的 API。

若實驗環境的內部 origin 只能使用 HTTP，可將 policy 改為 `http-only`；Token 也會經過該 HTTP 路徑，需先確認網路隔離與可接受的風險。

## 驗證

在此 stack 目錄執行：

```bash
CF_DOMAIN=$(terraform output -raw cloudfront_distribution_domain_name)
UI_BUCKET=$(terraform output -raw ui_bucket_name)

curl -I "https://${CF_DOMAIN}/"
curl -I "https://${UI_BUCKET}.s3.ap-northeast-1.amazonaws.com/index.html"
```

CloudFront 首頁應回傳 `200` 或 `304`，直接存取 S3 應回傳 `403 Forbidden`。UI 深層路由使用 CloudFront Function 重寫，避免把 `/api/*` 的錯誤回應統一改成 `index.html`。

設定 API origin 後，可用 GET 驗證實際 API：

```bash
curl -i "https://${CF_DOMAIN}/api/v1/overview"
```

不要只看 distribution 顯示 `Deployed` 就認定成功。首頁與 API 要分別測試；不允許的方法，例如 `POST /api/v1/approvals`，應回傳拒絕結果而非 UI HTML。未帶來源驗證或合法內部 Token 的直接 origin 請求應回傳 `403`。
