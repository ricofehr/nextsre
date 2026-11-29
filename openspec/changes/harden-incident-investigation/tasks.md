# Tasks

## 1. Alert Workload Target Resolution (Gateway)

- [x] 1.1 Add `_resolve_alert_target(labels)` in `services/gateway.py` prioritizing `deployment`, `statefulset`, `daemonset`, `pod`, `app`, then `service`, then `job`, and wire it into `_format_investigation_prompt`, synthetic fingerprints, and `_dispatch_to_observer` notification metadata; verify with new unit tests in `tests/test_gateway.py` covering `kube-state-metrics` deployment alerts, pod alerts, and service-only fallbacks (`pytest tests/test_gateway.py`).

## 2. Sanitized Kubernetes Read-Only API Errors

- [x] 2.1 Catch Kubernetes client `ApiException` (`403 Forbidden`, `404 Not Found`) in `RealK8sRead` (`mcp_servers/backends/real.py`), translating them into dedicated `K8sReadForbiddenError` and `K8sReadNotFoundError` domain exceptions (`mcp_servers/backends/ports.py`) with concise sanitized messages naming operation and namespace (plus pod name for logs), and map only those in `mcp_servers/k8s_readonly.py` to `mcp.server.mcpserver.exceptions.ToolError`; verify with offline unit tests mocking `RealK8sRead` / `ApiException` in `tests/test_incident_flow.py` (`pytest tests/test_incident_flow.py -k k8s_ro`).

## 3. Hardened Observer Investigation Prompt

- [x] 3.1 Update `INVESTIGATE`, `DELEGATE`, and `RECOMMEND` in `agents/observer/observer_agent.py` to instruct the Observer to report permission errors as visibility gaps (never assuming health), re-verify active alerts or alerting metrics before concluding, verify component namespaces before recommending restarts, and output only the concise structured incident report without intermediate reasoning preamble; verify with unit assertions in `tests/test_privilege_boundary.py` (`pytest tests/test_privilege_boundary.py`).

## 4. End-to-End OpenTelemetry Tracing (Gateway & MCP Servers)

- [x] 4.1 Add reusable ASGI HTTP telemetry middleware and `install_mcp_trace_middleware(server)` in `common/telemetry.py` (reused by `agents/a2a_app.py` and `services/gateway.py`), and register `install_mcp_trace_middleware(mcp)` in `mcp_servers/k8s_readonly.py`, `mcp_servers/prometheus_alerts.py`, `mcp_servers/loki_logs.py`, `mcp_servers/tempo_traces.py`, `mcp_servers/k8s_write.py`, and `mcp_servers/shell_exec.py`; verify with unit tests in `tests/test_genai_telemetry.py` confirming W3C `traceparent` in MCP JSON-RPC `meta` parents `@traced_tool` spans (`pytest tests/test_genai_telemetry.py`).
- [x] 4.2 Attach the HTTP telemetry middleware to `create_gateway_app()` and wrap `_dispatch_to_observer` in `services/gateway.py` inside a `gateway.investigate_incident` span linked/parented from the alert webhook request so both `call_agent` and `emit_incident_milestone` run inside an active span; verify with unit tests in `tests/test_gateway.py` asserting that `incident.milestone.hypothesis` and `incident.milestone.failed` span events attach to the dispatch span (`pytest tests/test_gateway.py`).

## 5. Integration & Quality Verification

- [x] 5.1 Run the full test suite, smoke test, and linters (`pytest`, `python -m tests.smoke_test`, `black --check .`, `isort --check .`, `flake8`) and verify all checks exit green with zero regressions.
