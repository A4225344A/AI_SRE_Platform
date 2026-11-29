# EngOps 控制台 UI

[English](README.md) | 繁體中文 | [專案首頁](../README.md)

這是需要自行設定的架構實驗專案。請先閱讀[實驗設定與限制](../docs/EXPERIMENT-SETUP.md)；雲端部署預設停用。

前端使用 React、TypeScript 與 Vite，展示平台總覽、事故資訊與設定操作介面。

## 本機開發

先讓後端在本機 `127.0.0.1:8000` 可用。若已部署到自己的 Kubernetes 實驗叢集，可執行：

```bash
kubectl port-forward svc/engops-api 8000:8000
```

也可以依[後端中文版文件](../platform-backend/README.zh-TW.md)在本機啟動 API。接著於 `platform-ui/` 安裝依賴並啟動：

```bash
npm ci
npm run dev
```

Node.js 版本可對照 `.github/workflows/ui-deploy-ui.yml`；目前 CI 使用 `22.12.0`。Vite 會將 `/api/*` 代理到 `http://127.0.0.1:8000`，前端程式使用同來源 API 路徑。

## 路由與語系

| 路由 | 用途 |
| --- | --- |
| `/` | 平台總覽 |
| `/incidents/:id` | 事故明細 |
| `/settings/log-sink` | 日誌目的地設定 |

未知路徑會回到總覽；正式託管 SPA 時仍需處理深層連結的 fallback。

語系由 `i18next` 與 `react-i18next` 管理，翻譯放在 `src/i18n.ts`，元件透過 `useTranslation()` 讀取。介面提供 `EN`、`中`、`Both`；雙語模式會同時讀取英文與繁體中文內容。

## 寫入模式

UI 預設唯讀。要在私人實驗環境測試日誌目的地提案表單，可在 Bash 執行：

```bash
VITE_ENABLE_WRITES=true npm run dev
```

PowerShell 對應指令：

```powershell
$env:VITE_ENABLE_WRITES = "true"
npm run dev
```

這只是前端功能開關，不是後端授權。不要把 `ENGOPS_API_TOKEN` 或其他機器用 Token 放進 SPA、瀏覽器儲存空間或任何 `VITE_*` 變數。

## 檢查與建置

```bash
npm run lint
npm run build
```

建置輸出在 `dist/`。執行 `npm run preview` 可以預覽建置產物，但不能用它取代正式部署驗證。

## 部署

根目錄的 `.github/workflows/ui-deploy-ui.yml` 建置 UI，部署到自行建立的 S3／CloudFront stack。Repository Variables 至少需要：

- `AWS_REGION`
- `GHA_APP_DEPLOY_ROLE_ARN`
- `UI_BUCKET`
- `CLOUDFRONT_DISTRIBUTION_ID`

PR／push 保留建置與 lint；實際部署另需 `EXPERIMENTAL_DEPLOYMENT_ENABLED=true`，並從 `main` 手動執行。只有改程式或 push 不會自動部署。

部署流程上傳不快取的 `version.json`，執行 CloudFront invalidation 後再驗證版本：

```bash
curl -fsS "https://<cloudfront-domain>/version.json"
```

`commit` 應對應實際部署的提交。如果版本資料仍舊，檢查 Actions；如果版本資料已更新但畫面仍舊，再檢查瀏覽器快取。
