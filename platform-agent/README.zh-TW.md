# 平台事件處理 Agent

[English](README.md) | 繁體中文 | [專案首頁](../README.md)

這是需要自行設定的架構實驗專案。請先閱讀[實驗設定與限制](../docs/EXPERIMENT-SETUP.md)；雲端操作與映像發布預設停用。

Agent 接收平台監控訊號、補充診斷資訊、呼叫 LLM 工具，並依安全設定提出或執行修復操作。它需要實際的服務依賴，不能只執行單一 Python 檔案就完成整個平台的啟動。


## 目錄與功能

```text
platform-agent/
  Dockerfile
  requirements.in / requirements.lock
  tests/ / pytest.ini
  eval_judge.py / replay.py
  src/agent/
    app.py / config.py / clients.py / telemetry.py
    db.py / queue.py / sanitize.py / prom.py
    k8s.py / llm.py / notify.py / diagnose.py
    genai_semconv.py / __main__.py
```

- `src/agent/app.py` 接收 Alertmanager webhook 並處理告警佇列。
- `genai_semconv.py` 集中管理 GenAI 遙測語意欄位。
- `Dockerfile` 從 `src/` 建置以 Python 3.11 執行的容器。
- `requirements.lock` 由 `requirements.in` 產生，使用 hash 固定依賴；產生環境須與 Docker／CI 一致。

## 安全控制

- `/alert` 要求 `Authorization: Bearer $ALERT_WEBHOOK_TOKEN`。
- `GET /incidents/<incident_id>/ask` 使用獨立的 `ASK_TOKEN`，需依部署 manifest 設定。
- `REQUIRE_HUMAN_APPROVAL` 預設為 `true`；未具備相應核准流程時，模型選擇的修復會降級為通知。
- 遮罩處理會保留 Kubernetes 資源名稱，避免 Pod、Deployment、Service 名稱被當成個資遮掉。

遮罩與人工核准不能取代資料分類、IAM／RBAC 及網路隔離。只使用合成資料，並檢查送往模型與遙測服務的內容。

## 依賴與本機檢查

需要設定 Kubernetes、PostgreSQL、Prometheus、Presidio、LiteLLM 與 OTel 端點。`.env.example` 僅為範例，實際 Secrets 以 [GitOps 部署設定](../platform-gitops/apps/ai-agent.yaml) 的引用為準。

以下指令在 `platform-agent/` 目錄及已安裝依賴的 Python 環境執行：

```bash
python -m py_compile src/agent/app.py src/agent/genai_semconv.py
python eval_judge.py --replay
python -m pytest
```

這些是語法、匯入與特定行為檢查，不代表已驗證完整叢集部署。

## 更新依賴鎖定檔

請在與容器一致的 Linux／Python 3.11 環境操作，先修改 `requirements.in`：

```bash
python -m pip install --upgrade pip-tools==7.6.1 pip-audit==2.10.1
pip-compile --generate-hashes --output-file requirements.lock requirements.in
python -m pip install --require-hashes -r requirements.lock
python -m pip check
pip-audit -r requirements.lock
```

不要提交真實 `.env` 或憑證。CI 定義位於根目錄 `.github/workflows/agent-ci-cd.yml`；測試保留，映像發布需另外啟用 `EXPERIMENTAL_PUBLISH_ENABLED`。
