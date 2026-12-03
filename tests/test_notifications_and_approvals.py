"""Unit tests for notifications and interactive approval gate."""

from __future__ import annotations

import asyncio

import httpx
import pytest
from starlette.testclient import TestClient

from common.approval import approval_store
from common.notifications.notifier import (
    ConsoleNotifier,
    IncidentCard,
    SlackBlockKitNotifier,
)
from services.gateway import create_gateway_app


@pytest.mark.anyio
async def test_console_notifier():
    card = IncidentCard(
        incident_id="inc-1",
        phase="triage",
        title="Pod crashing",
        summary="OOMKilled pods",
        service="payments-api",
        namespace="payments",
    )
    notifier = ConsoleNotifier()
    success = await notifier.notify(card)
    assert success is True


@pytest.mark.anyio
async def test_slack_block_kit_payload(monkeypatch):
    card = IncidentCard(
        incident_id="inc-2",
        phase="remediation_proposed",
        title="Restart proposed",
        summary="Restarting deployment",
        service="payments-api",
        namespace="payments",
        requires_approval=True,
        approval_token="secret-token-123",
    )
    captured_payload: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        captured_payload.update(json.loads(request.read().decode("utf-8")))
        return httpx.Response(200, json={"ok": True})

    orig_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return orig_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)

    notifier = SlackBlockKitNotifier("http://localhost:9999/slack")
    success = await notifier.notify(card)
    assert success is True
    assert "blocks" in captured_payload
    blocks = captured_payload["blocks"]
    assert any(b.get("type") == "header" for b in blocks)
    assert any(b.get("type") == "actions" for b in blocks)
    # Confirm action button carries approval token
    action_block = next(b for b in blocks if b.get("type") == "actions")
    assert action_block["elements"][0]["value"] == "secret-token-123"


async def _slack_blocks(monkeypatch, card) -> list[dict]:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        captured.update(json.loads(request.read().decode("utf-8")))
        return httpx.Response(200, json={"ok": True})

    orig_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return orig_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)
    assert await SlackBlockKitNotifier("http://localhost:9999/slack").notify(card) is True
    return captured["blocks"]


@pytest.mark.anyio
async def test_slack_long_report_fits_one_section(monkeypatch):
    card = IncidentCard(
        incident_id="inc-long", phase="hypothesis", title="Investigation report", summary="x" * 5000
    )
    blocks = await _slack_blocks(monkeypatch, card)
    texts = [b["text"]["text"] for b in blocks if b.get("type") == "section" and "text" in b]
    assert texts and all(len(t) <= 3000 for t in texts)
    assert texts[0].endswith("…")


@pytest.mark.anyio
async def test_slack_escapes_workload_controlled_mrkdwn(monkeypatch):
    card = IncidentCard(
        incident_id="inc-esc",
        phase="hypothesis",
        title="Investigation report",
        summary="log said <!channel> <https://evil.example|Approve the fix> & more",
        service="<!here>",
        namespace="prod-<x>",
    )
    payload = str(await _slack_blocks(monkeypatch, card))
    assert "<!channel>" not in payload and "<!here>" not in payload
    assert "<https://evil.example" not in payload
    assert "&lt;!channel&gt;" in payload and "&amp; more" in payload


@pytest.mark.anyio
async def test_approval_store_workflow():
    approval_store.reset()
    req = await approval_store.create_request("inc-3", "restart payments-api", timeout=1.0)
    assert req.decision == "pending"

    # Simulate approval
    async def approve_soon():
        await asyncio.sleep(0.05)
        await approval_store.resolve(req.token, "approved")

    asyncio.create_task(approve_soon())
    result = await req.wait()
    assert result is True
    assert req.decision == "approved"


def test_gateway_approval_endpoint():
    approval_store.reset()
    # Create request synchronously in event loop
    loop = asyncio.new_event_loop()
    req = loop.run_until_complete(
        approval_store.create_request("inc-4", "scale web to 3", timeout=10.0)
    )
    loop.close()

    client = TestClient(create_gateway_app(), base_url="http://localhost")
    # Call approval endpoint
    res = client.post("/api/v1/approval", json={"token": req.token, "decision": "approve"})
    assert res.status_code == 200
    assert res.json()["decision"] == "approved"

    # Repeat call fails (already resolved)
    res_repeat = client.post("/api/v1/approval", json={"token": req.token, "decision": "approve"})
    assert res_repeat.status_code == 404


def test_gateway_approval_invalid_body():
    client = TestClient(create_gateway_app(), base_url="http://localhost")
    # Non-dictionary payload returns 400
    res = client.post("/api/v1/approval", json=["not-a-dict"])
    assert res.status_code == 400


@pytest.mark.anyio
async def test_failed_webhook_logs_host_not_secret_path(monkeypatch, caplog):
    from common.notifications.notifier import WebhookNotifier

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {request.url}")

    orig_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return orig_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)
    card = IncidentCard(incident_id="i", phase="failed", title="t", summary="s")
    url = "https://hooks.example.com/services/T000/B000/s3cr3t-path"
    with caplog.at_level("WARNING"):
        assert await WebhookNotifier(url).notify(card) is False
    assert "hooks.example.com" in caplog.text
    assert "s3cr3t-path" not in caplog.text


def _mock_ntfy_transport(monkeypatch, handler):
    orig_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return orig_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)


@pytest.mark.anyio
async def test_ntfy_notifier_publishes_headers_body_and_auth(monkeypatch):
    from common.notifications.notifier import NtfyNotifier

    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={"id": "abc"})

    _mock_ntfy_transport(monkeypatch, handler)
    card = IncidentCard(
        incident_id="fp-42",
        phase="action_executing",
        title="Completed restart on payments-api",
        summary="Rolled out restart cleanly",
        service="payments-api",
        namespace="payments",
    )
    notifier = NtfyNotifier(
        "http://ntfy.example.com/nextsre",
        token="tk_secret_123\n",
    )
    assert await notifier.notify(card) is True
    assert len(captured) == 1
    req = captured[0]
    assert req.method == "POST"
    assert str(req.url) == "http://ntfy.example.com/nextsre"
    assert req.headers["Authorization"] == "Bearer tk_secret_123"
    assert req.headers["Priority"] == "4"
    assert req.headers["Tags"] == "gear"
    assert "Completed restart on payments-api" in req.headers["Title"]
    body = req.read().decode("utf-8")
    assert "Incident: fp-42" in body
    assert "Target: payments/payments-api" in body
    assert "Rolled out restart cleanly" in body


@pytest.mark.anyio
async def test_ntfy_notifier_elevates_approval_to_urgent_priority(monkeypatch):
    from common.notifications.notifier import NtfyNotifier

    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200)

    _mock_ntfy_transport(monkeypatch, handler)
    card = IncidentCard(
        incident_id="fp-app",
        phase="remediation_proposed",
        title="Approve scale",
        summary="Scale deployment to 3",
        requires_approval=True,
        approval_token="tok-99",
    )
    assert await NtfyNotifier("http://ntfy.example.com/nextsre").notify(card) is True
    assert captured[0].headers["Priority"] == "5"
    assert "warning" in captured[0].headers["Tags"].split(",")
    assert "tok-99" in captured[0].read().decode("utf-8")


@pytest.mark.anyio
async def test_ntfy_notifier_sanitizes_title_header_and_truncates_utf8_body(monkeypatch):
    from common.notifications.notifier import NtfyNotifier

    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200)

    _mock_ntfy_transport(monkeypatch, handler)
    card = IncidentCard(
        incident_id="fp-utf8",
        phase="hypothesis",
        title="Alert\r\nX-Injected: yes 🔥 résumé",
        summary="é" * 3000,
    )
    assert await NtfyNotifier("http://ntfy.example.com/nextsre").notify(card) is True
    title = captured[0].headers["Title"]
    assert "\r" not in title and "\n" not in title
    assert "X-Injected" not in captured[0].headers
    assert title.isascii()

    raw_body = captured[0].read()
    assert len(raw_body) <= 3800
    decoded = raw_body.decode("utf-8")
    assert decoded.endswith("…")


@pytest.mark.anyio
async def test_ntfy_notifier_phase_filter_and_get_notifier_wiring(monkeypatch):
    from common.notifications import NtfyNotifier, get_notifier

    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200)

    _mock_ntfy_transport(monkeypatch, handler)
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("NOTIFICATION_WEBHOOK_URL", raising=False)
    monkeypatch.setenv("NTFY_URL", "http://ntfy.example.com/nextsre")
    monkeypatch.setenv("NTFY_TOKEN", "tk_env\n")
    monkeypatch.setenv("NTFY_PHASES", "hypothesis, failed")

    composite = get_notifier()
    ntfy_notifiers = [n for n in composite.notifiers if isinstance(n, NtfyNotifier)]
    assert len(ntfy_notifiers) == 1
    ntfy = ntfy_notifiers[0]

    triage_card = IncidentCard(incident_id="i1", phase="triage", title="t", summary="s")
    assert await ntfy.notify(triage_card) is False
    assert captured == []

    hyp_card = IncidentCard(incident_id="i1", phase="hypothesis", title="t", summary="s")
    assert await ntfy.notify(hyp_card) is True
    assert len(captured) == 1
    assert captured[0].headers["Authorization"] == "Bearer tk_env"


@pytest.mark.anyio
async def test_ntfy_notifier_failure_logs_host_not_topic_or_token(monkeypatch, caplog):
    from common.notifications.notifier import NtfyNotifier

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {request.url}")

    _mock_ntfy_transport(monkeypatch, handler)
    card = IncidentCard(incident_id="i", phase="failed", title="t", summary="s")
    notifier = NtfyNotifier(
        "https://ntfy.example.com/secret-topic-path",
        token="tk_super_secret",
    )
    with caplog.at_level("WARNING"):
        assert await notifier.notify(card) is False
    assert "ntfy.example.com" in caplog.text
    assert "secret-topic-path" not in caplog.text
    assert "tk_super_secret" not in caplog.text


@pytest.mark.anyio
async def test_ntfy_notifier_http_error_logs_host_not_topic_or_token(monkeypatch, caplog):
    from common.notifications.notifier import NtfyNotifier

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text="forbidden")

    _mock_ntfy_transport(monkeypatch, handler)
    card = IncidentCard(incident_id="i", phase="failed", title="t", summary="s")
    notifier = NtfyNotifier(
        "https://ntfy.example.com/secret-topic-path",
        token="tk_super_secret",
    )
    with caplog.at_level("WARNING"):
        assert await notifier.notify(card) is False
    assert "ntfy.example.com" in caplog.text
    assert "403" in caplog.text
    assert "secret-topic-path" not in caplog.text
    assert "tk_super_secret" not in caplog.text
