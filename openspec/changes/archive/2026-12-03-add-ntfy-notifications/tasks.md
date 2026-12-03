# Tasks

## 1. ntfy Notification Channel

- [x] 1.1 Implement `NtfyNotifier` and phase-filter parsing in `common/notifications/notifier.py` (exporting `NtfyNotifier` in `common/notifications/__init__.py`) and wire `NTFY_URL`, optional stripped `NTFY_TOKEN`, and optional `NTFY_PHASES` into `get_notifier()`; verify with unit tests in `tests/test_notifications_and_approvals.py` covering priority/tag mapping, approval elevation to priority 5, whitespace-stripped Bearer auth, header CR/LF and non-ASCII sanitization, UTF-8 byte-boundary truncation at ≤ 3800 bytes, `NTFY_PHASES` filtering, and host-only error logging (`pytest tests/test_notifications_and_approvals.py`).
- [x] 1.2 Document `NTFY_URL`, `NTFY_TOKEN`, and `NTFY_PHASES` for `gateway` and `observer` (including the recommended two-topic Alertmanager/NextSRE layout) in `docs/deploy-kubernetes.md` and `.env.example`; verify with `rg "NTFY_URL|NTFY_TOKEN|NTFY_PHASES" docs/deploy-kubernetes.md .env.example`.

## 2. Incident ID Propagation and Remediation Milestones

- [x] 2.1 Add request-scoped `incident_id` context (`current_incident_id()`, `IncidentContextMiddleware`, and optional `incident_id` header injection in `call_agent`) in `agents/a2a_app.py`, sanitizing `X-Incident-Id` to single-line ASCII (≤ 128 chars); verify via unit tests in `tests/test_circuit_breaker_and_remediation.py` that `X-Incident-Id` is sent by `call_agent` and bound/reset per ASGI request without leaking across concurrent tasks (`pytest tests/test_circuit_breaker_and_remediation.py`).
- [x] 2.2 Update `agents/observer/remediation_tool.py` to emit `remediation_proposed` and `action_executing` cards using `current_incident_id() or "incident"` and the full Operator result (removing the 150-character slice); verify with unit tests in `tests/test_circuit_breaker_and_remediation.py` covering both propagated and fallback incident IDs and outcomes longer than 150 characters (`pytest tests/test_circuit_breaker_and_remediation.py`).

## 3. Gateway Triage Milestone and Forwarding

- [x] 3.1 Update `services/gateway.py` to pass `alertname`, `severity`, and sanitized alert summary into `_dispatch_to_observer`, emit a `triage` milestone inside `gateway.investigate_incident` before awaiting `call_agent`, and pass `incident_id=incident_id` to `call_agent`; verify with updated and new unit tests in `tests/test_gateway.py` confirming `triage` fires before `hypothesis`/`failed`, deduplicated alerts do not emit `triage`, `X-Incident-Id` is forwarded, and OTel span events record `[triage, hypothesis]` / `[triage, failed]` without leaking sensitive text (`pytest tests/test_gateway.py`).

## 4. Full Verification

- [x] 4.1 Run the full offline test suite and linters (`pytest && black --check . && isort --check . && flake8`) and verify zero failures or style issues.
