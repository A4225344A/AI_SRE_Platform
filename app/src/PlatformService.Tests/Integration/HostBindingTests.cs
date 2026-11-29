using System.Diagnostics;
using Microsoft.AspNetCore.Hosting.Server;
using Microsoft.AspNetCore.Hosting.Server.Features;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Options;

namespace PlatformService.Tests.Integration;

/// <summary>
/// Uses a real Kestrel instance (rather than WebApplicationFactory's TestServer) to verify the
/// listen address and graceful-shutdown behavior. Port 0 lets the OS assign a dynamic port,
/// avoiding conflicts with the real 8080 port or with other tests.
/// </summary>
public class HostBindingTests
{
    [Fact]
    public async Task Build_BindsToAllInterfaces()
    {
        var app = PlatformServiceApp.Build(Array.Empty<string>(), listenUrl: "http://0.0.0.0:0");

        await app.StartAsync();
        try
        {
            var addressesFeature = app.Services
                .GetRequiredService<IServer>()
                .Features
                .Get<IServerAddressesFeature>();

            Assert.NotNull(addressesFeature);
            Assert.Contains(addressesFeature!.Addresses, address => address.Contains("0.0.0.0"));
        }
        finally
        {
            await app.StopAsync();
        }
    }

    [Fact]
    public async Task Build_ConfiguresShutdownTimeoutTo30Seconds()
    {
        await using var app = PlatformServiceApp.Build(Array.Empty<string>(), listenUrl: "http://127.0.0.1:0");

        var hostOptions = app.Services.GetRequiredService<IOptions<HostOptions>>().Value;

        Assert.Equal(TimeSpan.FromSeconds(30), hostOptions.ShutdownTimeout);
    }

    [Fact]
    public async Task Build_StartsAndStopsGracefullyWithinShutdownTimeout()
    {
        var app = PlatformServiceApp.Build(Array.Empty<string>(), listenUrl: "http://127.0.0.1:0");
        await app.StartAsync();

        var stopwatch = Stopwatch.StartNew();
        await app.StopAsync(TimeSpan.FromSeconds(35));
        stopwatch.Stop();

        // With no in-flight requests, shutdown should be fast — well under the 30s ShutdownTimeout ceiling
        Assert.True(stopwatch.Elapsed < PlatformServiceApp.ShutdownTimeout);
    }
}
