# Design

## Context

See `proposal.md` for motivation and scope. NextSRE's notification pipeline (`common/notifications/notifier.py`) fans out `IncidentCard` milestones across configured `BaseNotifier` instances built per call in `get_notifier()`. Today `gateway` emits only `hypothesis` and `failed` cards after the Observer completes, while `agents/observer/remediation_tool.py` emits `remediation_proposed` and `action_executing` cards with a hardcoded `incident_id="incident"` and a 150-character truncation. A2A HTTP requests between `gateway` and `observer` already pass custom headers (`traceparent`) in `agents/a2a_app.py`.

## Goals / Non-Goals

**Goals:**
- Provide a first-class, zero-new-dependency `NtfyNotifier` supporting topic URLs, optional Bearer token auth, optional phase filtering, per-phase priority/tags, UTF-8 inline size limiting, and safe header/log handling.
- Emit a `triage` milestone as soon as `gateway` starts investigating a new alert.
- Correlate Observer remediation milestones with the originating alert's `incident_id` over A2A without modifying the LLM prompt or `RemediationProposal` schema.

**Non-Goals:**
- Adding interactive `ntfy` action buttons wired to `/api/v1/approval` (human approval gate wiring is separate work).
- Adding authentication headers to the generic `WebhookNotifier` or changing `SlackBlockKitNotifier`.
- Deploying `ntfy` or editing Alertmanager configuration (handled in separate infrastructure repositories).

## Decisions

### 1. Publish to `NTFY_URL` via HTTP `POST` with plain UTF-8 body and ASCII headers
- **Choice:** `POST <NTFY_URL>` with UTF-8 plain-text body and `Title`, `Priority`, `Tags` (plus optional `Authorization: Bearer <token>`) headers.
- **Rationale:** Works behind any reverse-proxy path prefix without parsing the topic out of the URL, matches `ntfy`'s primary publish endpoint, and keeps configuration to a single `NTFY_URL` variable (consistent with `SLACK_WEBHOOK_URL` and `NOTIFICATION_WEBHOOK_URL`).
- **Sanitization:** Strip `\r`, `\n`, and non-printable/non-ASCII characters from `Title` (bounded to 150 chars) so untrusted alert labels or workload names cannot inject HTTP headers or raise Latin-1 encoding errors in `httpx`. Emojis are delivered via `ntfy`'s native `Tags` header instead.
- **Alternative considered:** `ntfy`'s JSON publish endpoint (`POST <base_url>` with `{"topic": ...}`) — rejected because splitting `<base_url>` and `<topic>` breaks when `ntfy` is mounted under a path prefix or rewritten by a proxy.

### 2. Inline UTF-8 body budget of 3800 bytes
- **Choice:** Encode the formatted body as UTF-8; if it exceeds 3800 bytes, truncate on a valid UTF-8 character boundary and append `…` (`\xe2\x80\xa6`), staying safely under `ntfy`'s default 4096-byte attachment threshold.
- **Rationale:** Long Observer reports would otherwise be converted into downloadable attachments by `ntfy`, degrading mobile readability.

### 3. Phase priority, tags, and optional `NTFY_PHASES` filter
- **Priority / tags mapping:**
  - `triage`: priority `3`, tags `mag`
  - `hypothesis`: priority `3`, tags `bulb`
  - `remediation_proposed`: priority `4`, tags `clipboard`
  - `action_executing`: priority `4`, tags `gear`
  - `verification`: priority `3`, tags `test_tube`
  - `resolved`: priority `3`, tags `white_check_mark`
  - `failed`: priority `4`, tags `x`
  - `requires_approval=True`: elevates priority to `5` and adds tag `warning`.
- **Phase filter (`NTFY_PHASES`):** Optional comma-separated list (lowercased, trimmed). When unset or empty, all phases are allowed. Unrecognized phase tokens log a warning so typos surface in pod logs. When a card's phase is filtered out, `NtfyNotifier.notify()` skips the HTTP POST and returns `False` (matching "did not deliver", while `ConsoleNotifier` still returns `True` in `CompositeNotifier`).

### 4. Incident ID propagation via `X-Incident-Id` and `ContextVar`
- **Choice:** Add an optional `incident_id: str | None = None` parameter to `agents.a2a_app.call_agent` that adds `X-Incident-Id` (sanitized single-line ASCII, max 128 chars) to the outgoing HTTP headers. Add a small ASGI middleware (`IncidentContextMiddleware`) in `agents/a2a_app.py` wired into `build_app()` that reads `X-Incident-Id` and binds it to a module-level `ContextVar[str | None]` for the lifetime of the request (reset in `finally`). Expose `current_incident_id()` so `agents/observer/remediation_tool.py` reads `current_incident_id() or "incident"`.
- **Rationale:** Avoids leaking infrastructure correlation metadata into the LLM prompt or forcing the LLM to echo an ID in `RemediationProposal`, and isolates concurrent async requests cleanly via `contextvars`.
- **Alternative considered:** Embedding `incident_id` inside the prompt text and parsing it back — rejected because it mixes control metadata with untrusted telemetry and relies on LLM compliance.

### 5. Emit `triage` inside `_dispatch_to_observer`
- **Choice:** Pass `alertname`, `severity`, and sanitized `alert_summary` into `_dispatch_to_observer` (with safe defaults so existing callers/tests calling `_dispatch_to_observer` directly stay backwards-compatible) and emit `triage` inside the `gateway.investigate_incident` OTel span right before calling `call_agent`.
- **Rationale:** Alertmanager still receives HTTP `202` immediately without blocking on outbound notification latency, and the `incident.milestone.triage` span event is recorded on the same `gateway.investigate_incident` trace span as `hypothesis`/`failed`.

## Risks / Trade-offs

- **Untrusted text in `X-Incident-Id`:** Alertmanager fingerprints are hex hashes, while synthetic fallback fingerprints include label values. → Sanitize `X-Incident-Id` (strip CR/LF/control chars, cap length) before sending and when accepting in middleware.
- **Double alerts if Alertmanager and NextSRE share one `ntfy` topic:** → Document the recommended two-topic layout (`alerts` for Alertmanager, `nextsre` for NextSRE) and provide `NTFY_PHASES` so operators on a single topic can exclude `triage`.
- **Existing gateway OTel test assertions:** `tests/test_gateway.py::test_gateway_dispatch_span_records_milestone_events` currently asserts a single milestone event per span. → Update it to expect `["incident.milestone.triage", "incident.milestone.hypothesis"]` and `["incident.milestone.triage", "incident.milestone.failed"]` while preserving the no-sensitive-leakage assertions.
