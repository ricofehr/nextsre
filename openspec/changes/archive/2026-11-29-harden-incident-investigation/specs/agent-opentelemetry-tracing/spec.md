# Spec Delta

## MODIFIED Requirements

### Requirement: W3C traceparent propagation and span recording across A2A and MCP calls
The A2A client (`call_agent`) SHALL inject W3C `traceparent`/`tracestate` headers in a client span, and the A2A server (`build_app`) SHALL extract them into a server span. MCP servers SHALL extract W3C trace context from inbound JSON-RPC `_meta` fields so `@traced_tool` spans share the caller's `trace_id` with tool name and status, without recording prompts, completions, or secrets.

#### Scenario: A2A round-trip propagates W3C trace context from client to server
- **WHEN** `call_agent` sends a request while an active OpenTelemetry span is current
- **THEN** the outgoing HTTP request carries a valid `traceparent` header with the caller's `trace_id`, and the A2A server extracts that context so its server span shares the same `trace_id`

#### Scenario: MCP server extracts W3C trace context from JSON-RPC meta
- **WHEN** an MCP tool call arrives carrying W3C `traceparent` in its JSON-RPC `_meta` payload
- **THEN** the MCP server extracts that context before invoking the tool so the resulting `mcp.tool.<name>` span shares the caller's `trace_id`

## ADDED Requirements

### Requirement: Gateway HTTP ingestion and dispatch tracing
The gateway ASGI application SHALL wrap incoming HTTP requests in a server span (extracting incoming W3C trace context) and execute each background Observer dispatch inside an active span covering both `call_agent` and `emit_incident_milestone`.

#### Scenario: Dispatched alert records gateway span and incident milestone event
- **WHEN** the gateway dispatches an alert investigation to the Observer with telemetry enabled and publishes the resulting milestone
- **THEN** the background dispatch span shares the trace context of the A2A call and carries the `incident.milestone.hypothesis` (or `incident.milestone.failed`) span event
