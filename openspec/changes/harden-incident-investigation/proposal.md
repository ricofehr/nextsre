# Proposal

## Why

Live Kubernetes alert investigations revealed four gaps that degrade root-cause accuracy and end-to-end observability: `gateway` labels `kube-state-metrics` alerts with the exporter's `service` name instead of the target workload, `k8s-ro` masks Kubernetes `403`/`404` API errors as opaque `UnexpectedToolError` crashes, the Observer can misdiagnose transient post-recovery states or leak reasoning prose ahead of its report, and OpenTelemetry traces break across the gateway dispatch boundary and MCP server calls. Hardening these boundaries now ensures accurate incident reports and connected distributed traces before expanding RBAC or enabling remediation.

## What Changes

- **Alert workload target resolution (`services/gateway.py`)**: Resolve the affected workload from Alertmanager labels in priority order (`deployment`, `statefulset`, `daemonset`, `pod`, `app`, then `service`, then `job`) for both the Observer prompt and notification cards, avoiding misattribution when scrape-target labels such as `prometheus-kube-state-metrics` appear alongside workload labels.
- **Sanitized Kubernetes read-only API error handling (`mcp_servers/backends/real.py`, `mcp_servers/k8s_readonly.py`)**: Catch Kubernetes client `ApiException` responses (specifically `403 Forbidden` and `404 Not Found`) in read-only tools and raise a sanitized MCP `ToolError` naming the action, namespace, and reason so the Observer sees missing visibility instead of an opaque tool crash.
- **Hardened Observer investigation instructions (`agents/observer/observer_agent.py`)**: Instruct the Observer to (1) treat RBAC/tool errors as missing visibility rather than evidence of health, (2) re-verify active alerts or alerting metrics before concluding after multi-step investigations to catch self-resolved transients, (3) verify the actual namespace of any component before recommending a restart, and (4) emit only the concise structured incident report in its final response without intermediate reasoning preamble.
- **End-to-end OpenTelemetry tracing (`services/gateway.py`, `common/telemetry.py`, `mcp_servers/*.py`)**:
  - Wrap gateway HTTP requests in server spans and wrap background Observer dispatches in a span covering both `call_agent` and `emit_incident_milestone` so `incident.milestone.*` events record on an active trace.
  - Register an MCP server middleware helper in `common/telemetry.py` across all MCP servers (`k8s_readonly`, `prometheus_alerts`, `loki_logs`, `tempo_traces`, `k8s_write`, `shell_exec`) that extracts W3C `traceparent`/`tracestate` from inbound MCP JSON-RPC `meta` (injected by ADK's `McpTool`) so `@traced_tool` spans share the caller's trace without churning MCP HTTP sessions.

## Capabilities

### New Capabilities
- `k8s-readonly-observability`: Read-only Kubernetes MCP tools surface expected Kubernetes API access and lookup errors (`403 Forbidden`, `404 Not Found`) as clear, sanitized MCP `ToolError` responses instead of opaque unhandled exceptions.

### Modified Capabilities
- `incident-ingestion-gateway`: Extract the target workload from Kubernetes workload labels before scrape-target `service`/`job` labels for both the Observer prompt and published incident notifications.
- `observe-only-mode`: Harden Observer investigation and reporting instructions to handle missing tool visibility, re-verify transient states, confirm target namespaces, and suppress intermediate reasoning prose in the final report.
- `agent-opentelemetry-tracing`: Trace gateway HTTP ingestion and background Observer dispatch so incident milestone span events attach to an active span, and extract W3C trace context from inbound MCP JSON-RPC `_meta` on MCP servers so tool spans share the caller's trace.

## Impact

- Branch: `fix/harden-incident-investigation`
- Affected code:
  - `services/gateway.py`
  - `common/telemetry.py`
  - `agents/observer/observer_agent.py`
  - `mcp_servers/backends/real.py`
  - `mcp_servers/k8s_readonly.py`, `mcp_servers/prometheus_alerts.py`, `mcp_servers/loki_logs.py`, `mcp_servers/tempo_traces.py`, `mcp_servers/k8s_write.py`, `mcp_servers/shell_exec.py`
- Affected tests:
  - `tests/test_gateway.py`
  - `tests/test_genai_telemetry.py`
  - `tests/test_incident_flow.py` (or dedicated unit tests for `RealK8sRead` error translation and MCP trace middleware)
- Out of scope for this change: Kubernetes Helm chart image bumps, cluster RBAC manifests, and Alertmanager routing configuration (handled in separate infrastructure repositories).
