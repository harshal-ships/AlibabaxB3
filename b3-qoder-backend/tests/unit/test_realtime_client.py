"""Forward Realtime client: REST creation contract + WebSocket leg (§11).

The WS tests run a REAL websockets server on localhost; frames, auth header
and the close handshake are asserted on the wire, not mocked.
"""

import asyncio
import base64
import json

import httpx
import pytest
import respx
from websockets.asyncio.server import serve

from b3_backend.forward.client import ForwardClient
from b3_backend.forward.realtime import (
    MAX_FRAME_BYTES,
    RealtimeConnection,
    RealtimeError,
    connect_realtime,
)

BASE = "https://api.qoder.com/api/v1/forward"
CONV_URL = f"{BASE}/realtime/conversations"


class FakeTokens:
    def __init__(self) -> None:
        self.calls = 0
        self.invalidated: list[str] = []

    async def __call__(self, identity_id: str) -> str:
        self.calls += 1
        return f"sat-{self.calls}"

    def invalidate(self, identity_id: str) -> None:
        self.invalidated.append(identity_id)


def _client(http, tokens: FakeTokens) -> ForwardClient:
    return ForwardClient(
        http,
        tokens,
        "https://api.qoder.com",
        on_auth_error=tokens.invalidate,
        retry_delays=(0.0, 0.0, 0.0),
    )


async def test_create_realtime_conversation_body_and_key():
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(CONV_URL).mock(
            return_value=httpx.Response(201, json={"id": "conv_1", "status": "ready"})
        )
        client = _client(http, tokens)
        conv = await client.create_realtime_conversation(
            "idn_1", "tmpl_1", voice="longanlingxin", idempotency_key="call-c1-1"
        )
        assert conv == "conv_1"
        request = route.calls[0].request
        assert json.loads(request.content) == {
            "identity_id": "idn_1",
            "template_id": "tmpl_1",
            "config": {"audio": {"output": {"voice": "longanlingxin"}}},
        }
        assert request.headers["idempotency-key"] == "call-c1-1"
        assert request.headers["authorization"] == "Bearer sat-1"


async def test_create_realtime_conversation_401_refresh_once():
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(CONV_URL).mock(
            side_effect=[
                httpx.Response(401),
                httpx.Response(201, json={"id": "conv_1"}),
            ]
        )
        client = _client(http, tokens)
        assert (
            await client.create_realtime_conversation("idn_1", "tmpl_1", idempotency_key="k")
            == "conv_1"
        )
        assert tokens.invalidated == ["idn_1"]
        assert route.call_count == 2


async def test_frame_and_text_caps():
    class Recorder:
        def __init__(self) -> None:
            self.frames: list[str] = []

        async def send(self, data: str) -> None:
            self.frames.append(data)

    ws = Recorder()
    conn = RealtimeConnection(ws)
    with pytest.raises(RealtimeError, match="256 KiB"):
        await conn.send("audio.append", {"audio": "x" * MAX_FRAME_BYTES})
    with pytest.raises(RealtimeError, match="16 KiB"):
        await conn.send_text("y" * (16 * 1024 + 1))
    await conn.append_audio(b"")  # empty audio is a no-op, not a frame
    assert ws.frames == []


async def test_playback_receipts_echo_identifiers():
    class Recorder:
        def __init__(self) -> None:
            self.frames: list[dict] = []

        async def send(self, data: str) -> None:
            self.frames.append(json.loads(data))

    rec = Recorder()
    conn = RealtimeConnection(rec)
    await conn.playback_receipt("started", work_id="w1", announcement_id="a1")
    await conn.playback_receipt("ended")
    assert rec.frames[0] == {
        "version": "voice.realtime.v1",
        "type": "playback.started",
        "payload": {"work_id": "w1", "announcement_id": "a1"},
    }
    assert rec.frames[1]["type"] == "playback.ended"
    assert rec.frames[1]["payload"] == {}  # no identifiers -> {}


async def test_ws_ready_append_and_close_handshake():
    seen: list[dict] = []
    request_info: dict = {}

    async def handler(ws):
        request_info["path"] = ws.request.path
        request_info["auth"] = ws.request.headers.get("Authorization")
        await ws.send(json.dumps({"type": "voice.ready"}))
        async for raw in ws:
            frame = json.loads(raw)
            seen.append(frame)
            if frame["type"] == "connection.close":
                await ws.send(
                    json.dumps(
                        {
                            "type": "connection.closed",
                            "payload": {"request_id": frame["payload"]["request_id"]},
                        }
                    )
                )
                return

    async with serve(handler, "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        tokens = FakeTokens()
        async with connect_realtime(
            f"http://127.0.0.1:{port}", "conv_1", "idn_1", tokens
        ) as conn:
            ready = await conn.wait_ready(timeout=5)
            assert ready["type"] == "voice.ready"
            await conn.append_audio(b"\x01\x02\x03\x04")
            await conn.close("req-1", timeout=5)

    assert request_info["path"] == "/api/v1/forward/realtime?conversation_id=conv_1"
    assert request_info["auth"] == "Bearer sat-1"
    append = seen[0]
    # Official envelope: version + type + payload (top-level fields are rejected
    # by the real server with an invalid_event error frame).
    assert append["version"] == "voice.realtime.v1"
    assert append["type"] == "audio.append"
    assert base64.b64decode(append["payload"]["audio"]) == b"\x01\x02\x03\x04"
    assert seen[1] == {
        "version": "voice.realtime.v1",
        "type": "connection.close",
        "payload": {"request_id": "req-1"},
    }


async def test_wait_ready_times_out_without_voice_ready():
    async def handler(ws):
        await asyncio.sleep(10)  # never sends voice.ready

    async with serve(handler, "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        tokens = FakeTokens()
        async with connect_realtime(
            f"http://127.0.0.1:{port}", "conv_1", "idn_1", tokens
        ) as conn:
            with pytest.raises(TimeoutError):
                await conn.wait_ready(timeout=0.1)