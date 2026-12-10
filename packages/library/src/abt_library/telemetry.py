"""Process telemetry: JSON logs, OpenTelemetry traces, metrics and logs over OTLP/HTTP."""

import json
import logging
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from temporalio import activity
from temporalio.client import Client
from temporalio.contrib.opentelemetry import TracingInterceptor
from temporalio.runtime import OpenTelemetryConfig, Runtime, TelemetryConfig

from abt_library.settings import AppSettings, TelemetrySettings

SERVICE_NAMESPACE = "abt"
_TRACES_PATH = "/v1/traces"
_METRICS_PATH = "/v1/metrics"
_LOGS_PATH = "/v1/logs"
_LOG_FORMAT_FIELDS = ("workflow_id", "activity_type", "book_id", "correlation_id")
_QUIET_LOGGERS = ("httpx", "httpcore")
_ACCESS_LOGGER = "uvicorn.access"
_UNLOGGED_PATHS = ("/api/health", "/api/ready")


class ActivityContextFilter(logging.Filter):
    """Add ``workflow_id`` and ``activity_type`` to records logged inside a Temporal activity."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Annotate the record and keep it."""
        if activity.in_activity():
            info = activity.info()
            record.workflow_id = info.workflow_id
            record.activity_type = info.activity_type
        return True


class ProbeAccessFilter(logging.Filter):
    """Drop access log records of the health and readiness probes."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Return whether the record is not a probe request."""
        message = record.getMessage()
        return not any(f" {path} " in message for path in _UNLOGGED_PATHS)


class JsonFormatter(logging.Formatter):
    """Format log records as one JSON object per line with the current trace ids."""

    def format(self, record: logging.LogRecord) -> str:
        """Return the JSON line of a record.

        Args:
            record: Log record.

        Returns:
            JSON object with time, level, logger, message, trace ids and the
            ``workflow_id``, ``activity_type``, ``book_id`` and ``correlation_id`` extras.
        """
        entry: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        context = trace.get_current_span().get_span_context()
        if context.is_valid:
            entry["trace_id"] = format(context.trace_id, "032x")
            entry["span_id"] = format(context.span_id, "016x")
        for name in _LOG_FORMAT_FIELDS:
            value = getattr(record, name, None)
            if value is not None:
                entry[name] = value
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


@dataclass
class Telemetry:
    """Providers of a process, flushed on shutdown.

    Attributes:
        tracer_provider: Trace provider.
        meter_provider: Metric provider.
        logger_provider: Log provider.
    """

    tracer_provider: TracerProvider
    meter_provider: MeterProvider
    logger_provider: LoggerProvider

    def shutdown(self) -> None:
        """Flush and stop every provider."""
        self.tracer_provider.shutdown()
        self.meter_provider.shutdown()
        self.logger_provider.shutdown()


def configure_logging() -> None:
    """Send INFO and higher log records and Python warnings to stderr as JSON lines."""
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(ActivityContextFilter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    for name in _QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    logging.getLogger(_ACCESS_LOGGER).addFilter(ProbeAccessFilter())
    logging.captureWarnings(True)


def setup_telemetry(settings: TelemetrySettings, service_name: str) -> Telemetry | None:
    """Configure JSON logs and, when an OTLP endpoint is set, OpenTelemetry export.

    Args:
        settings: Telemetry settings.
        service_name: ``service.name`` resource attribute of the process.

    Returns:
        The providers, or ``None`` when ``settings.otlp_endpoint`` is empty.
    """
    configure_logging()
    if not settings.otlp_endpoint:
        return None
    base = settings.otlp_endpoint.rstrip("/")
    resource = Resource.create(
        {
            "service.name": service_name,
            "service.namespace": SERVICE_NAMESPACE,
            "deployment.environment.name": settings.environment,
        }
    )
    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{base}{_TRACES_PATH}"))
    )
    trace.set_tracer_provider(tracer_provider)
    meter_provider = MeterProvider(
        resource=resource,
        metric_readers=[
            PeriodicExportingMetricReader(
                OTLPMetricExporter(endpoint=f"{base}{_METRICS_PATH}"),
                export_interval_millis=settings.export_interval_s * 1000,
            )
        ],
    )
    metrics.set_meter_provider(meter_provider)
    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(
        BatchLogRecordProcessor(OTLPLogExporter(endpoint=f"{base}{_LOGS_PATH}"))
    )
    set_logger_provider(logger_provider)
    otlp_handler = LoggingHandler(logger_provider=logger_provider)
    otlp_handler.addFilter(ActivityContextFilter())
    logging.getLogger().addHandler(otlp_handler)
    HTTPXClientInstrumentor().instrument()
    return Telemetry(tracer_provider, meter_provider, logger_provider)


def temporal_runtime(settings: TelemetrySettings) -> Runtime | None:
    """Return a Temporal runtime exporting SDK metrics over OTLP/HTTP.

    Args:
        settings: Telemetry settings.

    Returns:
        The runtime, or ``None`` when ``settings.otlp_endpoint`` is empty.
    """
    if not settings.otlp_endpoint:
        return None
    config = OpenTelemetryConfig(
        url=f"{settings.otlp_endpoint.rstrip('/')}{_METRICS_PATH}",
        http=True,
        metric_periodicity=timedelta(seconds=settings.export_interval_s),
        durations_as_seconds=True,
    )
    return Runtime(telemetry=TelemetryConfig(metrics=config))


async def connect_temporal(settings: AppSettings) -> Client:
    """Connect to Temporal with trace propagation and, when enabled, SDK metric export.

    Args:
        settings: Application settings.

    Returns:
        Connected Temporal client.
    """
    temporal = settings.infrastructure.temporal
    runtime = temporal_runtime(settings.telemetry)
    return await Client.connect(
        temporal.address,
        namespace=temporal.namespace,
        interceptors=[TracingInterceptor()],
        runtime=runtime or Runtime.default(),
    )
