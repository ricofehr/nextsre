"""Unit tests for circuit breaker and structured remediation validation."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from agents.observer.remediation_tool import validate_remediation_payload
from common.circuit_breaker import CircuitBreakerError, MutationCircuitBreaker
from mcp_servers import k8s_write


def test_validate_remediation_payload_success():
    payload = {
        "action_type": "restart",
        "target_resource": "payments-api",
        "target_namespace": "payments",
        "reason": "CrashLoopBackOff detected",
        "rollback_action": {
            "action_type": "restart",
            "target_resource": "payments-api",
            "target_namespace": "payments",
            "description": "Revert restart",
        },
    }
    proposal = validate_remediation_payload(json.dumps(payload))
    assert proposal.target_resource == "payments-api"
    assert proposal.rollback_action.action_type == "restart"


def test_validate_remediation_payload_missing_rollback():
    payload = {
        "action_type": "restart",
        "target_resource": "payments-api",
        "target_namespace": "payments",
        "reason": "CrashLoopBackOff detected",
    }
    with pytest.raises(ValidationError):
        validate_remediation_payload(json.dumps(payload))


def test_validate_remediation_payload_invalid_json():
    with pytest.raises(ValueError):
        validate_remediation_payload("restart deployment payments-api")


def test_circuit_breaker_cooldown():
    cb = MutationCircuitBreaker(cooldown_seconds=60.0, max_mutations=5)
    cb.check_and_record("payments", "payments-api")

    with pytest.raises(CircuitBreakerError, match="Circuit breaker active"):
        cb.check_and_record("payments", "payments-api")

    # Different resource should succeed
    cb.check_and_record("web", "frontend")


def test_circuit_breaker_budget():
    cb = MutationCircuitBreaker(cooldown_seconds=0.0, max_mutations=2)
    cb.check_and_record("payments", "svc1")
    cb.check_and_record("payments", "svc2")

    with pytest.raises(CircuitBreakerError, match="Incident mutation budget exhausted"):
        cb.check_and_record("payments", "svc3")


def test_k8s_write_trips_circuit_breaker(monkeypatch):
    from common.circuit_breaker import circuit_breaker

    circuit_breaker.reset()
    # First restart passes
    res = k8s_write.restart_deployment("payments-api", "payments")
    assert res["action"] == "restart_deployment"

    # Immediate second restart trips circuit breaker
    with pytest.raises(CircuitBreakerError, match="Circuit breaker active"):
        k8s_write.restart_deployment("payments-api", "payments")

    # Alternating action type on same workload is also blocked by anti-flapping
    with pytest.raises(CircuitBreakerError, match="Circuit breaker active"):
        k8s_write.scale_deployment("payments-api", "payments", 3)


def test_invalid_scale_does_not_trip_circuit_breaker():
    from common.circuit_breaker import circuit_breaker

    circuit_breaker.reset()
    # 999 exceeds MAX_REPLICAS, should raise ValueError without recording in circuit breaker
    with pytest.raises(ValueError):
        k8s_write.scale_deployment("payments-api", "payments", 999)

    # Subsequent valid scale should succeed because circuit breaker was not tripped
    res = k8s_write.scale_deployment("payments-api", "payments", 3)
    assert res["action"] == "scale_deployment"


@pytest.mark.anyio
async def test_incident_context_middleware_isolates_concurrent_requests():
    import asyncio

    from agents.a2a_app import IncidentContextMiddleware, current_incident_id

    observed: dict[str, str | None] = {}

    async def inner_app(scope, receive, send):
        tag = scope["path"]
        await asyncio.sleep(0.02 if tag == "/first" else 0.01)
        observed[tag] = current_incident_id()

    mw = IncidentContextMiddleware(inner_app)

    async def run_req(path: str, raw_id: bytes | None):
        headers = [(b"x-incident-id", raw_id)] if raw_id is not None else []
        await mw({"type": "http", "path": path, "headers": headers}, None, None)

    assert current_incident_id() is None
    await asyncio.gather(
        run_req("/first", b"fp-one\r\nX-Bad: 1"),
        run_req("/second", b"fp-two"),
        run_req("/missing", None),
    )
    assert observed["/first"] == "fp-one X-Bad: 1"
    assert observed["/second"] == "fp-two"
    assert observed["/missing"] is None
    assert current_incident_id() is None


@pytest.mark.anyio
async def test_call_agent_sends_sanitized_incident_id_header(monkeypatch):
    import httpx

    from agents import a2a_app

    captured_headers: dict[str, str] = {}

    class DummyClient:
        async def send_message(self, _req):
            yield object()

        async def close(self):
            return None

    class DummyResolver:
        def __init__(self, http: httpx.AsyncClient, _base_url: str):
            captured_headers.update(dict(http.headers))

        async def get_agent_card(self):
            return object()

    class DummyFactory:
        def __init__(self, _cfg):
            pass

        def create(self, _card):
            return DummyClient()

    monkeypatch.setattr(a2a_app, "A2ACardResolver", DummyResolver)
    monkeypatch.setattr(a2a_app, "ClientFactory", DummyFactory)
    monkeypatch.setattr(a2a_app, "render_event", lambda _ev: ("message", "done"))

    result = await a2a_app.call_agent(
        "http://observer:9300",
        "investigate",
        incident_id="fp-abc\r\ninjected",
    )
    assert result == "done"
    assert captured_headers["x-incident-id"] == "fp-abc injected"


@pytest.mark.anyio
async def test_remediation_milestones_use_propagated_incident_id_and_full_outcome(monkeypatch):
    from unittest.mock import AsyncMock

    from agents import a2a_app
    from agents.observer import remediation_tool

    long_outcome = "Deployment payments-api restarted successfully. " + ("detail " * 40)
    assert len(long_outcome) > 250

    emitted: list[dict] = []

    async def capture_milestone(**kwargs):
        emitted.append(kwargs)
        return True

    fake_call = AsyncMock(return_value=long_outcome)
    monkeypatch.setattr(remediation_tool, "emit_incident_milestone", capture_milestone)
    monkeypatch.setattr(remediation_tool, "call_agent", fake_call)

    payload = json.dumps(
        {
            "action_type": "restart",
            "target_resource": "payments-api",
            "target_namespace": "payments",
            "reason": "CrashLoopBackOff detected",
            "rollback_action": {
                "action_type": "restart",
                "target_resource": "payments-api",
                "target_namespace": "payments",
                "description": "Revert restart",
            },
        }
    )

    token = a2a_app._current_incident_id.set("fp-abc123")
    try:
        res = await remediation_tool._request_remediation(payload)
    finally:
        a2a_app._current_incident_id.reset(token)

    assert res == long_outcome
    assert len(emitted) == 2
    assert emitted[0]["phase"] == "remediation_proposed"
    assert emitted[0]["incident_id"] == "fp-abc123"
    assert emitted[1]["phase"] == "action_executing"
    assert emitted[1]["incident_id"] == "fp-abc123"
    assert emitted[1]["summary"] == long_outcome
    assert fake_call.await_args.kwargs["incident_id"] == "fp-abc123"

    # Fallback when invoked standalone (no propagated incident ID)
    emitted.clear()
    await remediation_tool._request_remediation(payload)
    assert [e["incident_id"] for e in emitted] == ["incident", "incident"]


def test_a2a_round_trip_propagates_incident_id_to_remediation_milestones(monkeypatch):
    import asyncio
    import socket
    import threading
    import time
    from unittest.mock import AsyncMock

    import httpx
    import uvicorn
    from a2a.helpers import new_task_from_user_message
    from a2a.server.agent_execution import AgentExecutor
    from a2a.server.tasks import TaskUpdater
    from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill, Part
    from a2a.utils import TransportProtocol

    from agents.a2a_app import build_app, call_agent, current_incident_id
    from agents.observer import remediation_tool

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    emitted: list[dict] = []
    seen_ids: list[str | None] = []

    async def capture_milestone(**kwargs):
        emitted.append(kwargs)
        return True

    monkeypatch.setattr(remediation_tool, "emit_incident_milestone", capture_milestone)
    monkeypatch.setattr(
        remediation_tool,
        "call_agent",
        AsyncMock(return_value="restarted deployment payments-api"),
    )

    remediation_payload = json.dumps(
        {
            "action_type": "restart",
            "target_resource": "payments-api",
            "target_namespace": "payments",
            "reason": "CrashLoopBackOff detected",
            "rollback_action": {
                "action_type": "restart",
                "target_resource": "payments-api",
                "target_namespace": "payments",
                "description": "Revert restart",
            },
        }
    )

    class RemediationExecutor(AgentExecutor):
        async def execute(self, context, event_queue):
            seen_ids.append(current_incident_id())
            outcome = await remediation_tool._request_remediation(remediation_payload)
            task = context.current_task
            if task is None:
                task = new_task_from_user_message(context.message)
                await event_queue.enqueue_event(task)
            updater = TaskUpdater(event_queue, task.id, task.context_id)
            await updater.start_work()
            await updater.add_artifact([Part(text=outcome)], name="report")
            await updater.complete()

        async def cancel(self, context, event_queue):
            pass

    base_url = f"http://127.0.0.1:{port}"
    card = AgentCard(
        name="IncidentEcho",
        description="test",
        version="1.0.0",
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        capabilities=AgentCapabilities(streaming=True),
        supported_interfaces=[
            AgentInterface(
                url=base_url,
                protocol_binding=TransportProtocol.JSONRPC,
                protocol_version="1.0",
            )
        ],
        skills=[AgentSkill(id="remediate", name="Remediate", description="test", tags=["t"])],
    )
    server = uvicorn.Server(
        uvicorn.Config(
            build_app(card, RemediationExecutor(), service="incident-echo"),
            host="127.0.0.1",
            port=port,
            log_level="warning",
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            try:
                if (
                    httpx.get(f"{base_url}/.well-known/agent-card.json", timeout=0.5).status_code
                    == 200
                ):
                    break
            except Exception:
                time.sleep(0.05)

        res1 = asyncio.run(call_agent(base_url, "investigate", incident_id="fp-abc123"))
        assert res1 == "restarted deployment payments-api"
        assert seen_ids == ["fp-abc123"]
        assert [(e["phase"], e["incident_id"]) for e in emitted] == [
            ("remediation_proposed", "fp-abc123"),
            ("action_executing", "fp-abc123"),
        ]

        emitted.clear()
        asyncio.run(call_agent(base_url, "investigate"))
        assert seen_ids == ["fp-abc123", None]
        assert [(e["phase"], e["incident_id"]) for e in emitted] == [
            ("remediation_proposed", "incident"),
            ("action_executing", "incident"),
        ]
    finally:
        server.should_exit = True
        thread.join(timeout=3.0)
