# Design

## Context

See `proposal.md` for the four gaps observed during live cluster incident investigations. All four live in existing boundaries (`services/gateway.py`, `agents/observer/observer_agent.py`, `common/telemetry.py`, `mcp_servers/backends/real.py`, and the MCP server entrypoints) and can be fixed without adding new dependencies or changing external HTTP/A2A wire contracts.

## Goals / Non-Goals

**Goals:**
- Resolve Kubernetes workload targets accurately from Alertmanager labels so prompts and notifications name the failing workload instead of scrape-exporter services.
- Surface Kubernetes `403`/`404` API errors cleanly from `k8s-ro` through MCP's `ToolError` mechanism while keeping tool return types unchanged.
- Harden the Observer system prompt against RBAC blind spots, multi-minute metric staleness, namespace confusion, and leaked intermediate reasoning.
- Connect the full distributed trace (`gateway` HTTP → `gateway` dispatch span + milestone event → A2A `observer` → MCP tool spans) without breaking MCP HTTP session pooling.

**Non-Goals:**
- Changing cluster RBAC, Helm charts, or Alertmanager routing rules (handled in separate deployment repos).
- Adding response post-processing regexes to strip arbitrary LLM prose (prompt discipline keeps the boundary simple and avoids silently truncating legitimate reports).
- Modifying `DEMO_MODE=1` synthetic state behavior.

## Decisions

### 1. Workload target extraction in `services/gateway.py`
- Introduce a pure helper `_resolve_alert_target(labels: Mapping[str, str]) -> str | None` checking keys in order: `("deployment", "statefulset", "daemonset", "pod", "app", "service", "job")`, returning the first non-empty stripped value.
- Use `_resolve_alert_target` in both `_format_investigation_prompt` (falling back to `"unknown-service"`) and `handle_alerts` when passing `service=` to `_dispatch_to_observer` and building synthetic fingerprints.
- **Alternative considered:** Hardcoding a denylist for `"prometheus-kube-state-metrics"`. Rejected because other exporters (e.g., node-exporter, blackbox-exporter) also populate `service` with the exporter name while carrying workload labels; prioritizing workload labels handles all of them cleanly.

### 2. Kubernetes API error translation via MCP `ToolError`
- In `mcp_servers/backends/ports.py`, define dedicated domain exceptions `K8sReadForbiddenError` and `K8sReadNotFoundError`. In `mcp_servers/backends/real.py`, translate `kubernetes.client.exceptions.ApiException` (`403`/`404`) in `RealK8sRead` (`list_pods`, `pod_logs`, `warning_events`) into those domain exceptions (`from None` so raw HTTP headers/bodies are never chained), and map only those two in `mcp_servers/k8s_readonly.py` to `mcp.server.mcpserver.exceptions.ToolError` with concise, sanitized messages:
  - `403`: `"Forbidden: k8s-ro lacks RBAC permission to <action> in namespace '<ns>'."`
  - `404`: `"Not found: <resource> in namespace '<ns>' does not exist."`
- **Why this split (Clean Architecture):** `mcp_servers/backends/real.py` stays independent of MCP SDK exception types, while `mcp_servers/k8s_readonly.py` maps only the explicit K8s domain errors to `ToolError` so unrelated OS `PermissionError` / `KeyError` / `IndexError` failures remain redacted by MCP's `UnexpectedToolError`.
- **Why `ToolError` over returning `{"error": ...}`:** Tool return annotations (`list[dict]`, `str`) stay intact for MCP schema generation and existing callers, and MCP 2.3.0's `_handle_call_tool` logs `ToolError` at `INFO` (no traceback) and delivers the message directly to the LLM via `CallToolResult(is_error=True)`.

### 3. Observer prompt hardening in `agents/observer/observer_agent.py`
- Extend `INVESTIGATE` with concise operational rules:
  - If a tool reports a permission/access error (`Forbidden`), record it as a visibility gap — never treat missing data as proof the workload is healthy.
  - Before finalizing a multi-step investigation, re-check active alerts or the primary alerting metric so transient or self-resolved issues (such as post-reboot recoveries) are reported accurately.
  - Before recommending a restart or action on any component, verify which namespace that component actually runs in.
- Tighten `RECOMMEND` and `DELEGATE` closing instructions to return **only** the concise structured incident report in the final response, with no intermediate scratchpad or chain-of-thought preamble.

### 4. End-to-end OTel tracing across Gateway and MCP servers
- **Gateway HTTP + background dispatch (`services/gateway.py` + `common/telemetry.py`):**
  - Extract a reusable ASGI `_TelemetryMiddleware` (or `TelemetryMiddleware` in `common/telemetry.py`, reused by both `agents/a2a_app.py` and `services/gateway.py` so there is no duplication).
  - In `handle_alerts`, capture the current trace context (`inject_trace_headers()`) before scheduling `_dispatch_to_observer` on `asyncio.create_task` (or pass the parent context explicitly), and wrap `_dispatch_to_observer` in `with get_tracer("gateway").start_as_current_span("gateway.investigate_incident", context=parent_ctx, attributes=...)` spanning both `call_agent(...)` and `emit_incident_milestone(...)`.
  - Result: `a2a.call_agent` becomes a child of `gateway.investigate_incident`, and `record_incident_milestone_event(...)` inside `emit_incident_milestone` records `incident.milestone.hypothesis` / `incident.milestone.failed` on the active dispatch span instead of silently no-oping.
- **MCP server trace extraction (`common/telemetry.py` + all 6 `mcp_servers/*.py`):**
  - ADK 2.14.0's `McpTool._run_async_impl` already injects W3C `traceparent`/`tracestate` into MCP JSON-RPC `params._meta` on every `session.call_tool(...)`.
  - **Alternative considered:** Passing `header_provider=lambda _: inject_trace_headers()` to `McpToolset`. Rejected because ADK's `MCPSessionManager` keys pooled HTTP sessions on merged headers, so a per-trace `traceparent` header would create a brand-new MCP session on every trace and leak/churn sessions.
  - Instead, add `install_mcp_trace_middleware(server: MCPServer)` in `common/telemetry.py` that appends an async middleware `async (ctx, call_next)` to `server.middleware`. For each inbound message, if `ctx.meta` contains W3C trace keys (extracted via `model_dump()` / attribute lookup), attach the extracted OTel context around `await call_next(ctx)` and detach in `finally`. Because `anyio.to_thread.run_sync` copies `contextvars`, both sync and async `@traced_tool` functions inherit the parent trace automatically.
  - Call `install_mcp_trace_middleware(mcp)` in `k8s_readonly.py`, `prometheus_alerts.py`, `loki_logs.py`, `tempo_traces.py`, `k8s_write.py`, and `shell_exec.py` (when constructing the `MCPServer`).

## Risks / Trade-offs

- **`MCPServer.middleware` is marked provisional in MCP 2.3.0** → `pyproject.toml` already pins `mcp==2.3.0`, and `install_mcp_trace_middleware` isolates the hook in one helper in `common/telemetry.py` with graceful fallback if `ctx.meta` is absent or non-dict.
- **Prompt instructions alone cannot cryptographically prevent an LLM from emitting preamble** → Keeping the prompt concise, explicit, and deterministic (`temperature=0`) avoids brittle post-processing while addressing the observed failure mode directly.
- **Local `.venv` may predate `mcp==2.3.0` / `google-adk==2.14.0`** → Re-sync dev environment with `pip install -e ".[dev]"` before running `pytest`, `black`, `isort`, and `flake8`.
