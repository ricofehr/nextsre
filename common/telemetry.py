"""Opt-in OpenTelemetry tracing and W3C context propagation.

When ``OTEL_EXPORTER_OTLP_ENDPOINT`` is unset or blank, ``init_telemetry`` is a
strict no-op: no ``BatchSpanProcessor`` or exporter is registered and no network
socket is opened, keeping offline unit tests and demo mode self-contained.

When ``OTEL_EXPORTER_OTLP_ENDPOINT`` is set (for example to the cluster's
``http://otel-collector.kube-tracing.svc.cluster.local:4317``), a
``TracerProvider`` with a ``BatchSpanProcessor`` is configured for either
``grpc`` (port 4317 default) or ``http/protobuf`` (port 4318 / ``/v1/traces``).

Spans record operational metadata only (service name, route, tool name, status)
and never attach prompt text, model completions, or secret values.
"""

from __future__ import annotations

import functools
import inspect
import os
from collections.abc import Callable, Mapping
from typing import Any, TypeVar
from urllib.parse import urlparse

from opentelemetry import context as otel_context
from opentelemetry import propagate, trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter
from opentelemetry.trace import SpanKind, Status, StatusCode

from common.env import env_flag

F = TypeVar("F", bound=Callable[..., Any])

_SUPPORTED_PROTOCOLS = ("grpc", "http/protobuf")
_ACTIVE_PROVIDER: TracerProvider | None = None
_NOOP_PROVIDER = trace.NoOpTracerProvider()


class _DelegatingTracerProvider(trace.TracerProvider):
    """Routes global ``opentelemetry.trace.get_tracer`` calls to ``_ACTIVE_PROVIDER``."""

    def get_tracer(
        self,
        instrumenting_module_name: str,
        instrumenting_library_version: str | None = None,
        schema_url: str | None = None,
        attributes: Any = None,
    ) -> trace.Tracer:
        target: trace.TracerProvider = _ACTIVE_PROVIDER or _NOOP_PROVIDER
        return target.get_tracer(
            instrumenting_module_name,
            instrumenting_library_version,
            schema_url,
            attributes,
        )


trace.set_tracer_provider(_DelegatingTracerProvider())


def _resolve_protocol(endpoint: str) -> str:
    raw = os.environ.get("OTEL_EXPORTER_OTLP_PROTOCOL", "").strip().lower()
    if raw:
        if raw not in _SUPPORTED_PROTOCOLS:
            raise ValueError(
                f"OTEL_EXPORTER_OTLP_PROTOCOL={raw!r} must be one of {_SUPPORTED_PROTOCOLS}"
            )
        return raw
    parsed = urlparse(endpoint if "://" in endpoint else f"http://{endpoint}")
    if parsed.port == 4318 or parsed.path.rstrip("/").endswith("/v1/traces"):
        return "http/protobuf"
    return "grpc"


def _build_exporter(endpoint: str, protocol: str) -> SpanExporter:
    if "://" in endpoint:
        scheme = urlparse(endpoint).scheme
        if scheme not in ("http", "https"):
            raise ValueError(
                f"OTEL_EXPORTER_OTLP_ENDPOINT={endpoint!r} must use http(s) or host:port"
            )
    if protocol == "http/protobuf":
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        http_url = endpoint if "://" in endpoint else f"http://{endpoint}"
        if not http_url.rstrip("/").endswith("/v1/traces"):
            http_url = f"{http_url.rstrip('/')}/v1/traces"
        return OTLPSpanExporter(endpoint=http_url)

    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

    if "OTEL_EXPORTER_OTLP_INSECURE" in os.environ:
        insecure = env_flag("OTEL_EXPORTER_OTLP_INSECURE", default=True)
    else:
        insecure = not endpoint.startswith("https://")
    return OTLPSpanExporter(endpoint=endpoint, insecure=insecure)


def build_tracer_provider(default_service_name: str) -> TracerProvider | None:
    """Construct a configured ``TracerProvider`` if ``OTEL_EXPORTER_OTLP_ENDPOINT`` is set."""
    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
    if not endpoint:
        return None
    service_name = os.environ.get("OTEL_SERVICE_NAME", "").strip() or default_service_name
    protocol = _resolve_protocol(endpoint)
    exporter = _build_exporter(endpoint, protocol)
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(BatchSpanProcessor(exporter))
    return provider


def init_telemetry(default_service_name: str) -> bool:
    """Initialize OpenTelemetry tracing when ``OTEL_EXPORTER_OTLP_ENDPOINT`` is set."""
    global _ACTIVE_PROVIDER
    provider = build_tracer_provider(default_service_name)
    if provider is None:
        return False
    if _ACTIVE_PROVIDER is not None:
        _ACTIVE_PROVIDER.shutdown()
    _ACTIVE_PROVIDER = provider
    return True


def set_tracer_provider_for_testing(provider: TracerProvider | None) -> None:
    """Override the active ``TracerProvider`` (used by unit tests with in-memory exporters)."""
    global _ACTIVE_PROVIDER
    _ACTIVE_PROVIDER = provider


def current_tracer_provider() -> TracerProvider | None:
    """Return the active ``TracerProvider`` configured by ``init_telemetry``."""
    return _ACTIVE_PROVIDER


def get_tracer(name: str = "nextsre") -> trace.Tracer:
    return trace.get_tracer(name)


def inject_trace_headers(headers: dict[str, str] | None = None) -> dict[str, str]:
    """Inject W3C ``traceparent`` / ``tracestate`` into ``headers`` and return it."""
    carrier: dict[str, str] = dict(headers) if headers else {}
    propagate.inject(carrier)
    return carrier


def extract_trace_context(headers: Mapping[str, str]) -> Any:
    """Extract W3C trace context from an HTTP header mapping."""
    normalized = {k.lower(): v for k, v in headers.items()}
    return propagate.extract(normalized)


class TelemetryMiddleware:
    """Extract incoming W3C traceparent headers and wrap HTTP handling in a server span."""

    def __init__(
        self,
        app: Any,
        *,
        service: str | None = None,
        span_name: str = "http.request",
        extra_attributes: Mapping[str, Any] | Callable[[], Mapping[str, Any]] | None = None,
    ) -> None:
        self.app = app
        self._service = service or "nextsre"
        self._span_name = span_name
        self._extra_attributes = extra_attributes

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        raw_headers = scope.get("headers") or []
        headers = {
            k.decode("latin-1"): v.decode("latin-1")
            for k, v in raw_headers
            if isinstance(k, bytes) and isinstance(v, bytes)
        }
        ctx = extract_trace_context(headers)
        attrs: dict[str, Any] = {
            "http.request.method": str(scope.get("method", "")),
            "url.path": str(scope.get("path", "")),
        }
        if callable(self._extra_attributes):
            attrs.update(self._extra_attributes())
        elif self._extra_attributes:
            attrs.update(self._extra_attributes)
        with get_tracer(self._service).start_as_current_span(
            self._span_name,
            context=ctx,
            kind=SpanKind.SERVER,
            attributes=attrs,
            record_exception=False,
        ):
            await self.app(scope, receive, send)


_W3C_TRACE_KEYS = frozenset({"traceparent", "tracestate"})


def _extract_meta_mapping(meta: Any) -> dict[str, str]:
    if meta is None:
        return {}
    raw: Any
    if isinstance(meta, Mapping):
        raw = meta
    elif hasattr(meta, "model_dump"):
        raw = meta.model_dump()
    elif hasattr(meta, "__dict__"):
        raw = vars(meta)
    else:
        return {}
    if not isinstance(raw, Mapping):
        return {}
    return {
        k.lower(): v
        for k, v in raw.items()
        if isinstance(k, str) and isinstance(v, str) and k.lower() in _W3C_TRACE_KEYS
    }


def install_mcp_trace_middleware(server: Any) -> None:
    """Extract W3C trace context from inbound MCP JSON-RPC ``_meta`` into OTel context.

    Preserves an already-active span (such as MCP's built-in ``OpenTelemetryMiddleware``
    ``tools/call`` server span) and ignores ``_meta`` payloads without a valid W3C
    ``traceparent`` so tool spans are never orphaned or detached from their server span.
    """

    async def _trace_middleware(ctx: Any, call_next: Callable[[Any], Any]) -> Any:
        if trace.get_current_span().get_span_context().is_valid:
            return await call_next(ctx)
        carrier = _extract_meta_mapping(getattr(ctx, "meta", None))
        if not carrier:
            return await call_next(ctx)
        extracted = extract_trace_context(carrier)
        if not trace.get_current_span(extracted).get_span_context().is_valid:
            return await call_next(ctx)
        token = otel_context.attach(extracted)
        try:
            return await call_next(ctx)
        finally:
            otel_context.detach(token)

    _trace_middleware._nextsre_trace_middleware = True  # type: ignore[attr-defined]
    server.middleware.append(_trace_middleware)


def traced_tool(fn: F) -> F:
    """Wrap an MCP tool callable in an OpenTelemetry span without recording arguments."""
    span_name = f"mcp.tool.{fn.__name__}"
    attrs = {"mcp.tool.name": fn.__name__}

    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def _async_wrapper(*args: Any, **kwargs: Any) -> Any:
            with get_tracer(fn.__module__).start_as_current_span(
                span_name, attributes=attrs, record_exception=False
            ) as span:
                try:
                    result = await fn(*args, **kwargs)
                except Exception:
                    span.set_attribute("mcp.tool.status", "error")
                    span.set_status(Status(StatusCode.ERROR))
                    raise
                span.set_attribute("mcp.tool.status", "ok")
                span.set_status(Status(StatusCode.OK))
                return result

        return _async_wrapper  # type: ignore[return-value]

    @functools.wraps(fn)
    def _sync_wrapper(*args: Any, **kwargs: Any) -> Any:
        with get_tracer(fn.__module__).start_as_current_span(
            span_name, attributes=attrs, record_exception=False
        ) as span:
            try:
                result = fn(*args, **kwargs)
            except Exception:
                span.set_attribute("mcp.tool.status", "error")
                span.set_status(Status(StatusCode.ERROR))
                raise
            span.set_attribute("mcp.tool.status", "ok")
            span.set_status(Status(StatusCode.OK))
            return result

    return _sync_wrapper  # type: ignore[return-value]


def record_genai_attributes(
    span: trace.Span,
    agent_name: str,
    operation_name: str,
    model: str | None = None,
    system: str = "adk",
) -> None:
    """Record GenAI semantic convention attributes onto an active OpenTelemetry span."""
    if not span.is_recording():
        return
    span.set_attribute("gen_ai.system", system)
    span.set_attribute("gen_ai.agent.name", agent_name)
    span.set_attribute("gen_ai.operation.name", operation_name)
    resolved_model = model or os.environ.get("LLM_MODEL", "local")
    span.set_attribute("gen_ai.request.model", resolved_model)


def record_incident_milestone_event(
    phase: str,
    summary: str,
    attributes: Mapping[str, Any] | None = None,
) -> None:
    """Record an incident milestone event onto the current active span if recording."""
    span = trace.get_current_span()
    if not span.is_recording():
        return
    event_attrs: dict[str, Any] = {"phase": phase, "summary": summary}
    if attributes:
        for k, v in attributes.items():
            if isinstance(v, (str, int, float, bool)):
                event_attrs[k] = v
    span.add_event(f"incident.milestone.{phase}", attributes=event_attrs)
