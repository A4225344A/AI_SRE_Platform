using PlatformService;
using Serilog;

var serviceName = Environment.GetEnvironmentVariable("SERVICE_NAME") ?? "platform-service";

Log.Logger = PlatformServiceLogging.CreateLogger(serviceName);

try
{
    var app = PlatformServiceApp.Build(args);
    app.Run();
}
finally
{
    Log.CloseAndFlush();
}

// Allows WebApplicationFactory<Program> to boot this entry point from the test project
public partial class Program { }
