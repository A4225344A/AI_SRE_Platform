# PlatformService 範例服務

[English](README.md) | 繁體中文 | [專案首頁](../README.md)

這是需要自行設定的架構實驗專案。請先閱讀[實驗設定與限制](../docs/EXPERIMENT-SETUP.md)；雲端操作與映像發布預設停用。本文依目前 monorepo 結構整理，修正英文舊文中的獨立儲存庫路徑及自動發布敘述。

PlatformService 是 ASP.NET Core（.NET 8）範例服務，展示結構化日誌、存活與就緒檢查、Prometheus 指標及優雅關閉。這些功能不代表整個平台已通過正式環境安全驗證。

## 目錄結構

```text
app/
├── Dockerfile
├── .dockerignore
├── LICENSE
├── CONTRIBUTING.md
└── src/
    ├── PlatformService.sln
    ├── PlatformService/
    │   ├── Program.cs
    │   ├── PlatformServiceApp.cs
    │   ├── PlatformServiceLogging.cs
    │   ├── Controllers/WeatherForecastController.cs
    │   ├── Services/
    │   │   ├── IWeatherForecastService.cs
    │   │   ├── WeatherForecastService.cs
    │   │   └── BusinessMetrics.cs
    │   ├── Models/WeatherForecast.cs
    │   ├── appsettings.json
    │   └── Properties/launchSettings.json
    └── PlatformService.Tests/
        ├── Unit/
        ├── Integration/
        └── xunit.runner.json
```

CI/CD 位於整個專案根目錄的 `.github/workflows/`，不是 `app/.github/`。

## 架構與請求流程

```mermaid
flowchart TD
  Start[Program.cs] --> Log[建立 Serilog Logger]
  Log --> Build[PlatformServiceApp.Build]
  Build --> Host[註冊服務、健康檢查與中介軟體]
  Host --> Request[HTTP 請求]
  Request --> Health[healthz / ready / metrics]
  Request --> Controller[WeatherForecastController]
  Controller --> Service[WeatherForecastService]
  Service --> Counter[累加業務指標]
  Service --> Model[WeatherForecast 資料模型]
  Model --> Response[JSON 回應]
```

`Program.cs` 建立日誌工具後呼叫 `PlatformServiceApp.Build()`，再執行服務。建置階段註冊 Controller、Swagger、健康檢查與 `IWeatherForecastService`，預設監聽 `0.0.0.0:8080`。

業務 API 採三層結構：Controller 處理 HTTP 輸入輸出；Service 產生天氣資料並累加業務計數器；Model 定義回傳資料。測試可以透過介面注入假的 Service，單獨驗證 Controller。

## 可觀測性與生命週期

| 功能 | 實作 |
| --- | --- |
| 結構化日誌 | Serilog 搭配 `CompactJsonFormatter`，向 stdout 輸出單行 JSON；`service` 欄位讀取 `SERVICE_NAME`，預設為 `platform-service`。 |
| 存活檢查 | `/healthz` 不執行依賴檢查，只確認程序能回應。 |
| 就緒檢查 | `/ready` 執行標記為 `ready` 的檢查。 |
| HTTP 指標 | `UseHttpMetrics()` 記錄請求資訊，`/metrics` 匯出 Prometheus 指標。 |
| 業務指標 | `platformservice_requests_processed_total` 在 Service 處理請求時累加，啟動時即註冊。 |
| 優雅關閉 | 收到終止訊號後，由 .NET Host 處理關閉流程，設定的等待上限為 30 秒。 |

Swagger 僅在 `Development` 環境啟用，網址為 `http://localhost:8080/swagger`，可檢查 `/weatherforecast` 的請求與回應結構。

## 使用套件

下列版本來自目前的 `.csproj`，更新時以專案檔為準。

| 主要套件 | 版本 | 用途 |
| --- | --- | --- |
| `Microsoft.AspNetCore.OpenApi` | 8.0.26 | OpenAPI 支援 |
| `Swashbuckle.AspNetCore` | 6.6.2 | Swagger 文件與操作介面 |
| `Serilog.AspNetCore` | 10.0.0 | ASP.NET Core 日誌整合 |
| `Serilog.Formatting.Compact` | 3.0.0 | 精簡 JSON 日誌格式 |
| `prometheus-net.AspNetCore` | 8.2.1 | HTTP 與業務指標 |

測試使用 xUnit 2.5.3、xunit.runner.visualstudio 2.5.3、Microsoft.NET.Test.Sdk 17.8.0、Microsoft.AspNetCore.Mvc.Testing 8.0.15 及 coverlet.collector 6.0.0。

## 本機啟動

需先安裝 .NET 8 SDK。以下 Bash 指令從整個專案根目錄執行：

```bash
cd app/src/PlatformService
SERVICE_NAME=platform-service ASPNETCORE_ENVIRONMENT=Development dotnet run
```

PowerShell 可在相同目錄執行：

```powershell
$env:SERVICE_NAME = "platform-service"
$env:ASPNETCORE_ENVIRONMENT = "Development"
dotnet run
```

服務啟動後可檢查：

```bash
curl http://localhost:8080/healthz
curl http://localhost:8080/ready
curl http://localhost:8080/metrics
curl http://localhost:8080/weatherforecast
```

預設會監聽所有網路介面；請在隔離的實驗環境使用。啟動這個範例服務不會同時啟動整個平台。

## 容器化與 CI/CD

Dockerfile 使用多階段建置，以 .NET SDK Alpine 映像建置，再以 ASP.NET Alpine 映像及非 root 使用者執行。

以下指令從專案根目錄執行，容器連接埠僅映射到本機：

```bash
docker build -t platform-service:local app
docker run --rm -p 127.0.0.1:8080:8080 platform-service:local
```

| Workflow | 行為 |
| --- | --- |
| `app-ci.yml` | 對符合路徑條件的 PR／main push 執行建置與測試。 |
| `app-docker-publish.yml` | 需 `EXPERIMENTAL_PUBLISH_ENABLED=true`，才允許 main／版本標籤的 GHCR 發布；main 發布可能更新 GitOps manifests。 |
| 同一發布 workflow 的 ECR 步驟 | 另需 `EXPERIMENTAL_DEPLOYMENT_ENABLED=true`，並從 main 手動執行。 |

一般 CI 不需要 AWS 憑證；GHCR 使用 GitHub Token，ECR 步驟則使用自行設定的 AWS OIDC role。分支與 PR 流程可參考 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 測試

從專案根目錄執行：

```bash
cd app/src
dotnet build PlatformService.sln
dotnet test PlatformService.sln
```

單元測試涵蓋 JSON 日誌、健康檢查設定、業務指標、Host 設定及 Controller／Service／Model。整合測試涵蓋健康檢查、指標、業務 API，以及使用真實 Kestrel 的監聽行為。

`xunit.runner.json` 停用跨測試集合的平行執行，因為 Prometheus 業務計數器使用全域 registry 中的靜態物件，平行測試可能互相影響。

此子專案的授權見 [LICENSE](LICENSE)；其授權範圍不應直接套用到其他子專案。
