using Microsoft.AspNetCore.Diagnostics.HealthChecks;
using Microsoft.Extensions.Diagnostics.HealthChecks;
using Microsoft.OpenApi.Models;
using PlatformService.Services;
using Prometheus;
using Serilog;

namespace PlatformService;

public static class PlatformServiceApp
{
    public const string DefaultListenUrl = "http://0.0.0.0:8080";
    public static readonly TimeSpan ShutdownTimeout = TimeSpan.FromSeconds(30);

    public static WebApplication Build(string[] args, string? listenUrl = null)
    {
        var builder = WebApplication.CreateBuilder(args);

        builder.Host.UseSerilog();

        // Listens on 0.0.0.0:8080 (tests can override with a dynamic port to avoid clashing with the real 8080)
        builder.WebHost.UseUrls(listenUrl ?? DefaultListenUrl);

        // Graceful shutdown: on SIGTERM, wait for in-flight requests to finish before exiting
        builder.Host.ConfigureHostOptions(options =>
        {
            options.ShutdownTimeout = ShutdownTimeout;
        });

        // Controller layer
        builder.Services.AddControllers();

        // Swagger: scans controller attributes/routes to generate interactive API documentation
        builder.Services.AddEndpointsApiExplorer();
        builder.Services.AddSwaggerGen(options =>
        {
            options.SwaggerDoc("v1", new OpenApiInfo
            {
                Title = "PlatformService API",
                Version = "v1",
            });
        });

        // Liveness only confirms the process is alive and runs no checks; readiness filters by tag for checks that confirm it can accept traffic
        builder.Services.AddPlatformHealthChecks();

        // Service layer: injected into the controller
        builder.Services.AddScoped<IWeatherForecastService, WeatherForecastService>();

        var app = builder.Build();

        if (app.Environment.IsDevelopment())
        {
            app.UseSwagger();
            app.UseSwaggerUI(options =>
            {
                options.SwaggerEndpoint("/swagger/v1/swagger.json", "PlatformService API v1");
            });
        }

        // prometheus-net: records built-in metrics for every HTTP request (duration, status code, etc.)
        app.UseHttpMetrics();

        // Registers the custom counter with the registry at startup (initial value 0), so it
        // appears in /metrics immediately instead of only after the first call to the business
        // endpoint — letting queries like rate() work correctly from process start.
        _ = BusinessMetrics.RequestsProcessed;

        // Liveness: reports only whether the process is alive, runs no dependency checks
        app.MapHealthChecks("/healthz", new HealthCheckOptions
        {
            Predicate = _ => false,
        });

        // Readiness: runs all checks tagged "ready" to confirm the app can accept traffic
        app.MapHealthChecks("/ready", new HealthCheckOptions
        {
            Predicate = check => check.Tags.Contains(HealthCheckSetup.ReadyTag),
        });

        // /metrics: exposes prometheus-net metrics (including the custom business counter)
        app.MapMetrics("/metrics");

        // Business API: flows through the Controller -> Service -> Model three-tier architecture
        app.MapControllers();

        return app;
    }
}

public static class HealthCheckSetup
{
    public const string ReadyTag = "ready";

    public static IHealthChecksBuilder AddPlatformHealthChecks(this IServiceCollection services)
        => services.AddHealthChecks()
            .AddCheck("self", () => HealthCheckResult.Healthy(), tags: new[] { ReadyTag });
}
