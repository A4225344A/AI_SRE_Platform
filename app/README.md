# PlatformService

[English](README.md) | [繁體中文](README.zh-TW.md)

> Architecture experiment requiring manual configuration. Read the [project overview](../README.md) and [setup constraints](../docs/EXPERIMENT-SETUP.md) first. Cloud operations and image publishing are disabled by default.

A production-ready ASP.NET Core (.NET 8) sample service providing structured logging, liveness/readiness health checks, Prometheus metrics, and graceful shutdown. The project lives under `app/src`, with `PlatformService.sln` tying together the main project and the test project.

## Directory Structure

```
app/
├── .gitignore
├── .dockerignore
├── Dockerfile                         # Multi-stage build, non-root, Alpine base (<150MB)
├── LICENSE
├── CONTRIBUTING.md                    # Branch strategy, PR process, recommended branch protection settings
├── README.md                          # This file
└── src/
    ├── PlatformService.sln            # Solution file, includes the two projects below
    │
    ├── PlatformService/               # Main project (the executable Web API; all namespaces are PlatformService.*)
    │   ├── PlatformService.csproj
    │   ├── Program.cs                 # Entry point: configures the static Serilog logger, calls PlatformServiceApp.Build() and Run()
    │   ├── PlatformServiceApp.cs      # Assembles the WebApplication: middleware, health checks, Swagger, /metrics, MapControllers
    │   ├── PlatformServiceLogging.cs  # Serilog logger factory (emits single-line JSON; a TextWriter can be injected for tests to capture output)
    │   │
    │   ├── Controllers/                # Controller layer: handles only HTTP binding and responses, no business logic
    │   │   └── WeatherForecastController.cs
    │   ├── Services/                   # Service layer: business logic + metrics
    │   │   ├── IWeatherForecastService.cs
    │   │   ├── WeatherForecastService.cs
    │   │   └── BusinessMetrics.cs      # Custom Prometheus Counter
    │   ├── Models/                     # Model layer: data structures
    │   │   └── WeatherForecast.cs
    │   │
    │   ├── appsettings.json
    │   ├── appsettings.Development.json
    │   ├── PlatformService.http       # Manual test script for the VS/Rider built-in REST client
    │   └── Properties/
    │       └── launchSettings.json
    │
    └── PlatformService.Tests/         # xUnit test project
        ├── PlatformService.Tests.csproj
        ├── xunit.runner.json          # parallelizeTestCollections: false (see the "Testing" section below)
        ├── Unit/                      # Unit tests that don't spin up a full host
        │   ├── LoggingTests.cs
        │   ├── HealthCheckSetupTests.cs
        │   ├── BusinessMetricsTests.cs
        │   ├── HostConfigurationTests.cs
        │   ├── WeatherForecastTests.cs
        │   ├── WeatherForecastServiceTests.cs      # Tests the Service layer directly, bypassing HTTP
        │   └── WeatherForecastControllerTests.cs   # Tests the Controller layer in isolation using a fake IWeatherForecastService
        └── Integration/                # Integration tests that start a real host (WebApplicationFactory or real Kestrel)
            ├── HealthEndpointsTests.cs
            ├── MetricsEndpointTests.cs
            ├── WeatherForecastEndpointTests.cs
            └── HostBindingTests.cs
```

## Architecture and Request Flow

```mermaid
flowchart TB
    subgraph Entry["Program.cs (entry point)"]
        A["Read SERVICE_NAME environment variable"] --> B["PlatformServiceLogging.CreateLogger()<br/>assigned to Serilog.Log.Logger"]
        B --> C["PlatformServiceApp.Build(args)"]
        C --> D["app.Run()"]
    end

    subgraph Build["PlatformServiceApp.Build()"]
        E["WebApplication.CreateBuilder"] --> F["builder.Host.UseSerilog()"]
        F --> G["builder.WebHost.UseUrls<br/>listens on 0.0.0.0:8080"]
        G --> H["ConfigureHostOptions<br/>ShutdownTimeout = 30s"]
        H --> I["AddControllers()<br/>AddSwaggerGen()<br/>AddPlatformHealthChecks()<br/>AddScoped&lt;IWeatherForecastService&gt;()"]
        I --> J["builder.Build()"]
        J --> K["UseSwagger()/UseSwaggerUI() (Development only)<br/>UseHttpMetrics()<br/>+ pre-touch BusinessMetrics"]
        K --> L["Map endpoints"]
    end

    D --> E
    L --> M{{"Incoming HTTP request"}}

    M -->|GET /healthz| N["Predicate: _ => false<br/>runs no checks, just proves the process is alive"]
    M -->|GET /ready| O["Predicate: tag == ready<br/>runs self checks"]
    M -->|GET /metrics| P["prometheus-net exports<br/>all registered metrics"]
    M -->|GET /swagger| SW["Swagger UI / swagger.json<br/>interactive API docs and testing"]
    M -->|GET /weatherforecast| Q

    subgraph MVC["Three-tier architecture (business API)"]
        Q["Controller: WeatherForecastController.Get()<br/>handles only HTTP binding, delegates to Service"] --> SVC["Service: WeatherForecastService.GetForecast()<br/>business logic + BusinessMetrics.Inc()"]
        SVC --> MDL["Model: WeatherForecast (record)<br/>serialized into the response JSON"]
    end

    N --> R["200 Healthy"]
    O --> R
    P --> S["200 text/plain<br/>Prometheus exposition format"]
    MDL --> T["200 application/json"]

    subgraph Shutdown["Graceful shutdown"]
        U["OS sends SIGTERM<br/>(when a container/K8s terminates the pod)"] --> V["ASP.NET Core Generic Host<br/>intercepts the signal, stops accepting new connections"]
        V --> W["Waits for in-flight requests to finish<br/>(up to 30s, ShutdownTimeout)"]
        W --> X["Process exits"]
    end
```

## Five Production-Readiness Features

| # | Feature | Implementation Highlights | File |
|---|------|----------|----------|
| 1 | Structured logging | Serilog + `CompactJsonFormatter` emits single-line JSON to stdout; `Enrich.WithProperty("service", ...)` reads the `SERVICE_NAME` environment variable (defaults to `platform-service`) | `PlatformServiceLogging.cs` |
| 2 | Health check separation | `/healthz` (liveness) uses `Predicate = _ => false` to skip all checks and simply prove the process is alive; `/ready` (readiness) filters checks by the `"ready"` tag to confirm the service can accept traffic | `PlatformServiceApp.cs` (`HealthCheckSetup`) |
| 3 | Prometheus metrics | `prometheus-net.AspNetCore`'s `UseHttpMetrics()` + `MapMetrics("/metrics")`; a custom business counter `platformservice_requests_processed_total` increments whenever the Service layer's `GetForecast()` is called, and is pre-registered at startup so the counter shows up before the first request rather than only after it | `Services/BusinessMetrics.cs`, `Services/WeatherForecastService.cs` |
| 4 | Listen address | `builder.WebHost.UseUrls("http://0.0.0.0:8080")`, listening on port 8080 across all network interfaces (required for containerized deployments) | `PlatformServiceApp.cs` |
| 5 | Graceful shutdown | `ConfigureHostOptions(o => o.ShutdownTimeout = TimeSpan.FromSeconds(30))`, combined with .NET Generic Host's built-in SIGTERM handling, lets in-flight requests finish within 30 seconds before the process actually exits | `PlatformServiceApp.cs` |

## Three-Tier Architecture (Controller / Service / Model) + Swagger

The business API (currently `/weatherforecast`) follows a standard three-tier architecture. `/healthz`, `/ready`, and `/metrics` are infrastructure endpoints and stay mounted as middleware rather than living in a controller:

- **Controller** (`Controllers/WeatherForecastController.cs`): `[ApiController]` + `[Route("[controller]")]`, responsible only for receiving the HTTP request, calling the injected `IWeatherForecastService`, and wrapping the result as an `ActionResult` — no business logic.
- **Service** (`Services/IWeatherForecastService.cs` / `WeatherForecastService.cs`): the actual business logic (generating forecast data, incrementing the `BusinessMetrics` counter), wired through an interface + `builder.Services.AddScoped<IWeatherForecastService, WeatherForecastService>()` for dependency injection, so it can be swapped for a fake in tests.
- **Model** (`Models/WeatherForecast.cs`): a pure data structure (record) with no logic, serving as the API's request/response DTO.

**Swagger**: `AddEndpointsApiExplorer()` + `AddSwaggerGen()` scan the controller routes and types to generate OpenAPI documentation automatically, and `UseSwagger()` + `UseSwaggerUI()` are mounted in the development environment (`IsDevelopment()`). Once the app is running, open `http://localhost:8080/swagger` to send test requests against `/weatherforecast` directly from the browser and inspect the request/response schema (the `WeatherForecast` model's schema is listed automatically) — no need to write separate curl commands to validate the API.

## Packages Used

### PlatformService (main project)

| Package | Version | Purpose |
|------|------|------|
| `Microsoft.AspNetCore.OpenApi` | 8.0.26 | OpenAPI middleware for Minimal APIs (used by Swagger) |
| `Swashbuckle.AspNetCore` | 6.6.2 | Swagger UI for the development environment (mounted only when `IsDevelopment()`) |
| `Serilog.AspNetCore` | 10.0.0 | Routes ASP.NET Core's built-in logging through Serilog and provides `UseSerilog()` |
| `Serilog.Formatting.Compact` | 3.0.0 | `CompactJsonFormatter`, producing single-line JSON logs |
| `prometheus-net.AspNetCore` | 8.2.1 | `/metrics` endpoint, built-in HTTP request metrics, custom Counter |

### PlatformService.Tests (test project)

| Package | Version | Purpose |
|------|------|------|
| `xunit` | 2.5.3 | Test framework |
| `xunit.runner.visualstudio` | 2.5.3 | Test runner (used by `dotnet test` / the IDE) |
| `Microsoft.NET.Test.Sdk` | 17.8.0 | .NET test SDK |
| `Microsoft.AspNetCore.Mvc.Testing` | 8.0.15 | Provides `WebApplicationFactory<Program>`, spinning up an in-memory `TestServer` for integration tests |
| `coverlet.collector` | 6.0.0 | Code coverage collection |

## CI/CD and Containerization

CI/CD lives in the monorepo root's `.github/workflows/`, not under `app/`; this directory only holds the application code. Building and testing this service needs no AWS credentials at all:

| Workflow | Trigger | What it does |
|----------|----------|--------|
| `.github/workflows/app-ci.yml` | Every PR, push to `main` (path-filtered to `app/**`) | `dotnet build` + `dotnet test`, with test results uploaded as an artifact |
| `.github/workflows/app-docker-publish.yml` | Push to `main` or a `vX.Y.Z` tag, or manual dispatch — but only actually builds/pushes when the repo variable `EXPERIMENTAL_PUBLISH_ENABLED=true` is set | Builds an image using the root `Dockerfile` and pushes it to `ghcr.io/<owner>/platform-service`, tagged with the short SHA, semver (for tags), and `latest` (on `main` only) |

**Why publish to GHCR instead of pushing directly to ECR**: this service is only responsible for building and validating itself — it isn't tied to any particular cloud vendor. The built-in `GITHUB_TOKEN` is enough to push to GHCR, so no AWS credentials need to be involved in that step. Promoting a specific image version into a real environment (AWS ECR, or a GCP Artifact Registry after a cloud migration) is the responsibility of the deployment/infrastructure layer (`platform-infra`). This boundary is intentional: the Terraform layer's cloud-portability boundary is already fully isolated, and while the CI-script layer still carries a small amount of cloud-specific glue at the deploy boundary (gated behind `EXPERIMENTAL_DEPLOYMENT_ENABLED`, see [`platform-infra/README.md`](../platform-infra/README.md)), that glue is not part of this service's own code.

The `Dockerfile` uses a multi-stage build (`sdk:8.0-alpine` to build → `aspnet:8.0-alpine` to run), uses the non-root `app` user built into .NET 8+ (`USER $APP_UID`), and targets a final image under 150MB:

```bash
docker build -t platform-service:local .
docker run --rm -p 8080:8080 platform-service:local
curl http://localhost:8080/healthz
```

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for branch strategy, the PR process, and recommended branch protection settings.

## Testing

26 tests in total; each of the five production-readiness features and each tier of the three-tier architecture is covered by both unit and integration tests:

| Feature | Unit tests (`Unit/`) | Integration tests (`Integration/`) |
|------|---------------------|----------------------------|
| Log JSON + service field | `LoggingTests` | — (indirectly verified via integration-test request logs) |
| `/healthz` vs `/ready` | `HealthCheckSetupTests` | `HealthEndpointsTests` |
| `/metrics` + custom counter | `BusinessMetricsTests` | `MetricsEndpointTests` |
| Listening on 0.0.0.0:8080 | `HostConfigurationTests` | `HostBindingTests` (real Kestrel, dynamic port) |
| Graceful shutdown | `HostConfigurationTests` | `HostBindingTests` |
| Model (`WeatherForecast`) | `WeatherForecastTests` | — |
| Service (`WeatherForecastService`) | `WeatherForecastServiceTests` | — |
| Controller (`WeatherForecastController`) | `WeatherForecastControllerTests` (fake Service injected) | `WeatherForecastEndpointTests` (actual HTTP → Controller → Service flow) |

How to run:

```bash
cd app/src
dotnet build PlatformService.sln
dotnet test PlatformService.sln
```

**Why parallel test execution is disabled (`xunit.runner.json`'s `parallelizeTestCollections: false`)**: the custom counter `BusinessMetrics.RequestsProcessed` is a static object in prometheus-net's global registry, so running multiple test classes in parallel would let them interfere with each other's counts (and multiple hosts would compete for resources). Disabling cross-collection parallelism keeps tests running sequentially and deterministically within a single process.

## Running the Service

```bash
cd app/src/PlatformService
SERVICE_NAME=platform-service ASPNETCORE_ENVIRONMENT=Development dotnet run
```

Once it's running, verify it with:

```bash
curl http://localhost:8080/healthz
curl http://localhost:8080/ready
curl http://localhost:8080/metrics
curl http://localhost:8080/weatherforecast
```

In the development environment you can also open the Swagger UI directly in a browser for interactive testing: `http://localhost:8080/swagger`
