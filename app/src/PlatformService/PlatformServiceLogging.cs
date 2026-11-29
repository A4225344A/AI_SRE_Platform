using Serilog;
using Serilog.Core;
using Serilog.Events;
using Serilog.Formatting;
using Serilog.Formatting.Compact;

namespace PlatformService;

public static class PlatformServiceLogging
{
    /// <summary>
    /// Creates a logger that emits single-line JSON, enriched with a "service" property.
    /// Writes to Console (stdout) when output is null; tests can pass a custom TextWriter to capture output.
    /// </summary>
    public static Serilog.ILogger CreateLogger(string serviceName, TextWriter? output = null)
    {
        var formatter = new CompactJsonFormatter();

        var config = new LoggerConfiguration()
            .Enrich.WithProperty("service", serviceName);

        config = output is null
            ? config.WriteTo.Console(formatter)
            : config.WriteTo.Sink(new TextWriterSink(output, formatter));

        return config.CreateLogger();
    }

    private sealed class TextWriterSink : ILogEventSink
    {
        private readonly TextWriter _writer;
        private readonly ITextFormatter _formatter;

        public TextWriterSink(TextWriter writer, ITextFormatter formatter)
        {
            _writer = writer;
            _formatter = formatter;
        }

        public void Emit(LogEvent logEvent)
        {
            _formatter.Format(logEvent, _writer);
            _writer.Flush();
        }
    }
}
