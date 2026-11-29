"""Unit tests for GenAI telemetry conventions and incident milestone events."""

from __future__ import annotations

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common import telemetry


def test_genai_attributes_and_milestone_event():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    telemetry.set_tracer_provider_for_testing(provider)

    try:
        tracer = telemetry.get_tracer("test")
        with tracer.start_as_current_span("agent.investigate") as span:
            telemetry.record_genai_attributes(
                span,
                agent_name="observer",
                operation_name="triage",
                model="test-model",
            )
            telemetry.record_incident_milestone_event(
                phase="triage",
                summary="Investigating CrashLoopBackOff",
                attributes={"service": "payments-api"},
            )

        spans = exporter.get_finished_spans()
        assert len(spans) == 1
        recorded = spans[0]
        assert recorded.attributes["gen_ai.system"] == "adk"
        assert recorded.attributes["gen_ai.agent.name"] == "observer"
        assert recorded.attributes["gen_ai.operation.name"] == "triage"
        assert recorded.attributes["gen_ai.request.model"] == "test-model"

        # Verify span event
        assert len(recorded.events) == 1
        event = recorded.events[0]
        assert event.name == "incident.milestone.triage"
        assert event.attributes["phase"] == "triage"
        assert event.attributes["summary"] == "Investigating CrashLoopBackOff"
        assert event.attributes["service"] == "payments-api"
    finally:
        provider.shutdown()
        telemetry.set_tracer_provider_for_testing(None)


def test_mcp_trace_middleware_parents_traced_tool_spans():
    import asyncio
    from types import SimpleNamespace

    from mcp.server.mcpserver import MCPServer
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    from mcp_servers import (
        k8s_readonly,
        k8s_write,
        loki_logs,
        prometheus_alerts,
        shell_exec,
        tempo_traces,
    )

    for module in (
        k8s_readonly,
        prometheus_alerts,
        loki_logs,
        tempo_traces,
        k8s_write,
        shell_exec,
    ):
        assert any(
            getattr(mw, "_nextsre_trace_middleware", False) for mw in module.mcp.middleware
        ), module.__name__

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    telemetry.set_tracer_provider_for_testing(provider)

    class _FakeMeta:
        def __init__(self, payload: dict[str, str]) -> None:
            self._payload = payload

        def model_dump(self) -> dict[str, str]:
            return dict(self._payload)

    @telemetry.traced_tool
    def sample_tool() -> str:
        return "ok"

    try:
        with telemetry.get_tracer("caller").start_as_current_span("observer.call") as root:
            carrier = telemetry.inject_trace_headers()
            root_trace_id = root.get_span_context().trace_id

        fake_server = SimpleNamespace(middleware=[])
        telemetry.install_mcp_trace_middleware(fake_server)
        mw = fake_server.middleware[0]

        async def call_next(_ctx):
            return sample_tool()

        # Works with Pydantic-style meta (model_dump) and plain dict meta when no span is active
        for meta in (_FakeMeta(carrier), carrier):
            assert asyncio.run(mw(SimpleNamespace(meta=meta), call_next)) == "ok"

        # Absent or non-trace meta falls back cleanly without failing
        assert asyncio.run(mw(SimpleNamespace(meta=None), call_next)) == "ok"
        assert asyncio.run(mw(SimpleNamespace(meta={"progressToken": "tok-1"}), call_next)) == "ok"

        # Under a real MCPServer middleware stack (with OpenTelemetryMiddleware active):
        # 1) valid traceparent keeps mcp.tool.* as child of the server span
        # 2) non-trace _meta (e.g. progressToken) does NOT orphan mcp.tool.* from the server span
        real_server = MCPServer("trace-test")
        telemetry.install_mcp_trace_middleware(real_server)
        nextsre_mw = [
            m for m in real_server.middleware if getattr(m, "_nextsre_trace_middleware", False)
        ][0]

        async def _run_inside_server_span(meta):
            ctx = telemetry.extract_trace_context(meta) if isinstance(meta, dict) else None
            with telemetry.get_tracer("mcp").start_as_current_span(
                "tools/call sample_tool", context=ctx
            ) as srv_span:
                srv_id = srv_span.get_span_context().span_id
                await nextsre_mw(SimpleNamespace(meta=meta), call_next)
                return srv_id

        srv_span_id_traced = asyncio.run(_run_inside_server_span(carrier))
        srv_span_id_progress = asyncio.run(_run_inside_server_span({"progressToken": "tok-1"}))

        tool_spans = [s for s in exporter.get_finished_spans() if s.name == "mcp.tool.sample_tool"]
        assert len(tool_spans) == 6
        assert tool_spans[0].context.trace_id == root_trace_id
        assert tool_spans[1].context.trace_id == root_trace_id
        assert tool_spans[2].context.trace_id != root_trace_id
        assert tool_spans[3].context.trace_id != root_trace_id
        # Under server span with valid traceparent: child of server span, same root trace_id
        assert tool_spans[4].context.trace_id == root_trace_id
        assert tool_spans[4].parent is not None
        assert tool_spans[4].parent.span_id == srv_span_id_traced
        # Under server span with non-trace meta: still child of server span (not orphaned)
        assert tool_spans[5].parent is not None
        assert tool_spans[5].parent.span_id == srv_span_id_progress
    finally:
        provider.shutdown()
        telemetry.set_tracer_provider_for_testing(None)
