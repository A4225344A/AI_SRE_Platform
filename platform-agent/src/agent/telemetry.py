"""Telemetry support for incident diagnosis."""
from .config import AGENT_VERSION
from opentelemetry import trace as otel_trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs import LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
import logging
import os
otel_resource = Resource.create({
    "service.name": "w3-ai-agent",
    "service.version": AGENT_VERSION,
})
trace_provider = TracerProvider(resource=otel_resource)


trace_provider.add_span_processor(
    BatchSpanProcessor(OTLPSpanExporter())        # Reads OTEL_EXPORTER_OTLP_ENDPOINT
)


otel_trace.set_tracer_provider(trace_provider)
tracer = otel_trace.get_tracer("w3.agent")
log_provider = LoggerProvider(resource=otel_resource)


set_logger_provider(log_provider)
log_handlers = [logging.StreamHandler()]         # Keep `kubectl logs` working


if os.environ.get("OTEL_EXPORTER_OTLP_LOGS_ENDPOINT"):
    log_provider.add_log_record_processor(
        BatchLogRecordProcessor(OTLPLogExporter())   # Reads OTEL_EXPORTER_OTLP_LOGS_ENDPOINT
    )
    log_handlers.append(
        LoggingHandler(level=logging.INFO, logger_provider=log_provider)
    )


logging.basicConfig(
    level=logging.INFO,
    handlers=log_handlers,
)
log = logging.getLogger("agent")
