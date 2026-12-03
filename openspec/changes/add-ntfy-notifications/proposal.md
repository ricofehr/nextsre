# Proposal

## Why

NextSRE currently publishes incident notifications only to pod logs, Slack Block Kit, or an unauthenticated generic webhook, and only after the Observer finishes investigating—which can take several minutes on a local LLM. Operators running a self-hosted `ntfy` server need immediate, authenticated push notifications when an alert enters triage, when the Observer proposes or executes a remediation with the real incident identifier, and when the investigation completes or fails.

## What Changes

- Add an `NtfyNotifier` implementation in `common/notifications/notifier.py` wired into `get_notifier()`, configured via:
  - `NTFY_URL` — target topic URL (e.g. `http://ntfy.nextsre.svc.cluster.local/nextsre`)
  - `NTFY_TOKEN` (optional) — Bearer token sent via `Authorization: Bearer <token>`, whitespace-stripped so Secret files with trailing newlines work reliably
  - `NTFY_PHASES` (optional) — comma-separated list of `IncidentPhase` names to publish (defaults to all phases; lets operators mute `triage` when Alertmanager also pushes raw firing alerts to a shared topic)
- Map `IncidentPhase` values to `ntfy` priorities and emoji tags (elevating `remediation_proposed`, `action_executing`, and `failed` to priority `4`, and `requires_approval=True` to priority `5`), sanitize header values against CRLF/control-character injection, truncate bodies to fit `ntfy`'s inline UTF-8 byte limit (≤ 3800 bytes), and log only the target hostname on delivery failures.
- Emit a `triage` milestone in `services/gateway.py` as soon as a firing alert is accepted and dispatched to the Observer.
- Propagate the alert's `incident_id` from `gateway` to `observer` over A2A via an `X-Incident-Id` HTTP header stored in a request-scoped `ContextVar`, so `agents/observer/remediation_tool.py` publishes `remediation_proposed` and `action_executing` cards with the real incident ID instead of the hardcoded `"incident"` string and preserves the full remediation outcome (bounded by each notifier) instead of slicing at 150 characters.
- Document the new `NTFY_*` environment variables on both `gateway` and `observer` in `docs/deploy-kubernetes.md` and `.env.example`.

## Capabilities

### New Capabilities
<!-- None — this change extends existing notification and gateway capabilities. -->

### Modified Capabilities
- `chatops-notifications`: Add `ntfy` push-notification delivery (`NTFY_URL`, optional `NTFY_TOKEN` Bearer auth, optional `NTFY_PHASES` filter, per-phase priority/tags, UTF-8 inline size budget, sanitized headers, host-only failure logging) and propagate the real `incident_id` and full remediation outcome to remediation milestone cards.
- `incident-ingestion-gateway`: Emit a `triage` milestone notification when dispatching a firing alert to the Observer, and forward `X-Incident-Id` on the A2A call so downstream agent milestones correlate to the same incident.

## Impact

- **Branch:** `feat/add-ntfy-notifications`
- **Code:**
  - `common/notifications/notifier.py`, `common/notifications/__init__.py`
  - `agents/a2a_app.py` (optional `incident_id` header injection in `call_agent` and Starlette middleware capturing `X-Incident-Id` into a `ContextVar`)
  - `services/gateway.py` (emit `triage` card; pass `incident_id` to `call_agent`)
  - `agents/observer/remediation_tool.py` (read propagated `incident_id`; drop 150-char truncation)
- **Docs & config:** `docs/deploy-kubernetes.md`, `.env.example`
- **Tests:** `tests/test_notifications_and_approvals.py`, `tests/test_gateway.py`, `tests/test_circuit_breaker_and_remediation.py`
- **Dependencies:** None (reuses `httpx`).
- **Out of scope:** Deploying the `ntfy` pod or updating Alertmanager routes (handled in separate infrastructure/GitOps repositories).
