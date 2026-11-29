# agent-opentelemetry-tracing Specification

## Purpose
Configures opt-in OpenTelemetry distributed tracing across the Observer agent, Operator agent, and MCP tool servers, propagating W3C trace context across A2A and MCP boundaries and exporting spans over OTLP without leaking sensitive prompt or secret data.

## Requirements

### Requirement: Opt-in OpenTelemetry OTLP exporter initialization
Each agent server and MCP server SHALL support OpenTelemetry tracing configured via `common/telemetry.py`. When `OTEL_EXPORTER_OTLP_ENDPOINT` is unset or empty, tracing setup SHALL remain a local no-op with zero network connections. When `OTEL_EXPORTER_OTLP_ENDPOINT` is set, the runtime SHALL configure a `TracerProvider` with `service.name` (overridable by `OTEL_SERVICE_NAME`) and an OTLP span exporter (`grpc` or `http/protobuf`).

#### Scenario: Unset endpoint leaves tracing as a network-free no-op
- **WHEN** `init_telemetry("observer")` is called with `OTEL_EXPORTER_OTLP_ENDPOINT` unset
- **THEN** it returns `False` and registers no network OTLP span processor

#### Scenario: Configured endpoint registers OTLP span export
- **WHEN** `init_telemetry("observer")` is called with `OTEL_EXPORTER_OTLP_ENDPOINT="http://otel-collector.kube-tracing.svc.cluster.local:4317"`
- **THEN** it configures a `TracerProvider` with resource `service.name="observer"` and an OTLP exporter targeting that endpoint

### Requirement: W3C traceparent propagation and span recording across A2A and MCP calls
The A2A client (`call_agent`) SHALL inject W3C `traceparent`/`tracestate` headers in a client span, and the A2A server (`build_app`) SHALL extract them into a server span. MCP servers SHALL extract W3C trace context from inbound JSON-RPC `_meta` fields so `@traced_tool` spans share the caller's `trace_id` with tool name and status, without recording prompts, completions, or secrets.

#### Scenario: A2A round-trip propagates W3C trace context from client to server
- **WHEN** `call_agent` sends a request while an active OpenTelemetry span is current
- **THEN** the outgoing HTTP request carries a valid `traceparent` header with the caller's `trace_id`, and the A2A server extracts that context so its server span shares the same `trace_id`

#### Scenario: MCP server extracts W3C trace context from JSON-RPC meta
- **WHEN** an MCP tool call arrives carrying W3C `traceparent` in its JSON-RPC `_meta` payload
- **THEN** the MCP server extracts that context before invoking the tool so the resulting `mcp.tool.<name>` span shares the caller's `trace_id`

### Requirement: GenAI semantic convention span attributes and incident audit trail
OpenTelemetry tracing SHALL record standardized GenAI attributes including agent role, system name, model identifier, and operational incident phase on spans, and capture milestone events on the root trace.

#### Scenario: Agent execution span records GenAI attributes
- **WHEN** an A2A agent or MCP tool processes an incident step with telemetry enabled
- **THEN** the active span attaches `gen_ai.system`, `gen_ai.agent.name`, and `gen_ai.operation.name` attributes

#### Scenario: Incident milestone records a span event
- **WHEN** an incident phase transition occurs (such as diagnosis or remediation)
- **THEN** a span event is added to the active trace with the phase name and summary metadata

### Requirement: Gateway HTTP ingestion and dispatch tracing
The gateway ASGI application SHALL wrap incoming HTTP requests in a server span (extracting incoming W3C trace context) and execute each background Observer dispatch inside an active span covering both `call_agent` and `emit_incident_milestone`.

#### Scenario: Dispatched alert records gateway span and incident milestone event
- **WHEN** the gateway dispatches an alert investigation to the Observer with telemetry enabled and publishes the resulting milestone
- **THEN** the background dispatch span shares the trace context of the A2A call and carries the `incident.milestone.hypothesis` (or `incident.milestone.failed`) span event
