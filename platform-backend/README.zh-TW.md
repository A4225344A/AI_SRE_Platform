# EngOps API 後端

[English](README.md) | 繁體中文 | [專案首頁](../README.md)

這是需要自行設定的架構實驗專案。請先閱讀[實驗設定與限制](../docs/EXPERIMENT-SETUP.md)；雲端操作與映像發布預設停用。

後端彙整既有 W3 PostgreSQL 資料，提供 REST 查詢、日誌目的地變更提案及評分卡評估觸發功能。執行時不直接呼叫 AWS API，也不持有 Kubernetes 寫入權限。

## 本機執行條件

需要 Python 3.12、可連線的 PostgreSQL，以及既有資料表／extension。`migrations/001_engops.sql` 是其中一部分，不代表能單獨建立整個平台需要的所有資料。

請依環境設定 `PGHOST`、`PGPORT`、`PGDATABASE`、`PGUSER`、`PGPASSWORD`。密碼只放在本機安全設定或部署 Secrets，不要提交到 Git。

鎖定檔以 Linux／Python 3.12 產生；本機可使用相同的 Linux 環境或 WSL。以下指令在 `platform-backend/` 執行：

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.lock
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --reload
```

原生 Windows 的 `.venv\Scripts\python` 路徑不同，且 Linux 鎖定檔可能包含不支援 Windows 的依賴。不要為了本機安裝而覆寫共同鎖定檔，請改用與 CI 一致的環境。

## API 與安全邊界

| 端點 | 用途 |
| --- | --- |
| `GET /healthz` | 存活檢查 |
| `GET /readyz` | 就緒檢查 |
| `GET /metrics` | Prometheus 指標 |
| `GET /api/v1/overview` | 平台總覽 |
| `GET /api/v1/incidents/{id}` | 事故明細 |
| `POST /api/v1/scorecards/{id}/evaluate` | 觸發評分卡評估，要求機器用 Bearer Token |

評分卡評估使用 `Authorization: Bearer $ENGOPS_API_TOKEN`。API 的來源邊界可用 `ENGOPS_API_ORIGIN_VERIFY_TOKEN` 設定，但它不等於使用者登入與授權；未設定來源 Token 時，來源邊界檢查會放行。

`POST /api/v1/approvals` 應僅用於私人實驗存取路徑。`requested_by` 可由呼叫端指定，預設為 `lab-ui`；`requested_by`／`decided_by` 尚未綁定經驗證的登入身分。因此不能把這些欄位當成可靠的操作者身分證明。

GitOps PR 連結的目標由 `GITOPS_REPO` 指定，格式為 `owner/repository`；範例預設是 `your-org/platform`，請改成自己的部署 repository。

## 依賴管理

`requirements.lock` 由 pip-tools 從 `requirements.in` 產生，固定版本與 hash。要更新依賴，先改 `requirements.in`，再於與 CI 相同的 Linux／Python 3.12 環境重新產生。

根目錄提供 `.github/workflows/backend-sync-requirements-lock.yml` 作為手動同步流程；該流程會提交鎖定檔變更。只要本機修改、不希望產生 Git 提交時，就不要觸發該流程。

安裝後可檢查套件一致性與漏洞：

```bash
.venv/bin/python -m pip check
.venv/bin/python -m pip install pip-audit==2.10.1
.venv/bin/python -m pip_audit -r requirements.lock
```

## 測試與部署

```bash
.venv/bin/python -m pytest
```

測試通過不代表已驗證實際 AWS 或 Kubernetes 環境。部署 manifests 位於同一個 monorepo 的 [platform-gitops/apps/engops-api](../platform-gitops/apps/engops-api/)，由自行設定的 Argo CD 管理；CI/CD 位於根目錄 `.github/workflows/backend-ci-cd.yml`。
