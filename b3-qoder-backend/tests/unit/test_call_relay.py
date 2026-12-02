"""VoiceCallService: call <-> realtime relay against a REAL local WS server.

REST (identity/template/realtime-conversation creation) is RESPX-mocked; the
WebSocket leg, audio resampling on the wire, interruption, back-pressure and
the close handshake are exercised end to end. FakeCall mirrors the verified
agentduet 1.1.0b13 media semantics (audio_stream clean end, send_audio
CallClosedError/BufferFullError, sync on_hangup decorator, idempotent close).
"""

import asyncio
import base64
import json
from http import HTTPStatus

import httpx
import numpy as np
import respx
from agentduet import BufferFullError, CallClosedError
from websockets.asyncio.server import serve

from b3_backend.forward.client import ForwardClient
from b3_backend.obs.metrics import REGISTRY
from b3_backend.voice.call_relay import VoiceCallService

CALLER = "6581234567"
CALL_RATE = 8000  # exercises resampling in BOTH directions (16k up, 24k down)


def _pcm(samples: int, value: int) -> bytes:
    return np.full(samples, value, dtype=np.int16).tobytes()


def _samples(pcm: bytes) -> np.ndarray:
    return np.frombuffer(pcm, dtype=np.int16)


class FakeAdmin:
    def __init__(self) -> None:
        self.identities: list[str] = []
        self.templates: list[dict] = []

    async def ensure_identity(self, external_id: str) -> str:
        self.identities.append(external_id)
        return "idn_1"

    async def ensure_template(self, *, name: str, model: str, environment_id: str) -> str:
        self.templates.append({"name": name, "model": model, "environment_id": environment_id})
        return "tmpl_1"


class FakeTokens:
    def __init__(self) -> None:
        self.invalidated: list[str] = []

    async def __call__(self, identity_id: str) -> str:
        return "sat-1"

    def invalidate(self, identity_id: str) -> None:
        self.invalidated.append(identity_id)


class FakeCall:
    """Scripted caller audio, then silence until termination (clean end)."""

    def __init__(self, chunks: list[bytes]) -> None:
        self.id = "call_1"
        self.caller = self
        self.sent: list[bytes] = []
        self.send_effects: list[Exception] = []
        self.cleared = 0
        self.closed = 0
        self.answered = 0
        self.hangup_handlers: list = []
        self._chunks = chunks
        self._terminated = asyncio.Event()

    async def answer(self):
        self.answered += 1
        return True  # CommandResult is truthy on success

    def on_hangup(self, handler):
        self.hangup_handlers.append(handler)
        return handler

    async def audio_stream(self):
        for chunk in self._chunks:
            yield chunk
        while not self._terminated.is_set():
            yield b"\x00\x00" * 80  # 10 ms of silence at 8 kHz
            await asyncio.sleep(0.005)

    async def send_audio(self, pcm: bytes) -> None:
        if self._terminated.is_set():
            raise CallClosedError("call is over")
        if self.send_effects:
            raise self.send_effects.pop(0)
        self.sent.append(pcm)

    async def clear_send_audio_buffer(self) -> None:
        self.cleared += 1

    async def close(self) -> None:
        self.closed += 1
        self._terminated.set()

    async def hangup(self) -> None:
        """Simulate the remote party hanging up: fires on_hangup once."""
        self._terminated.set()
        for handler in self.hangup_handlers:
            await handler(None)

    def played_bytes(self) -> int:
        return sum(len(chunk) for chunk in self.sent)


def _service(settings, port: int, http: httpx.AsyncClient) -> VoiceCallService:
    tokens = FakeTokens()
    forward = ForwardClient(
        http,
        tokens,  # pyright: ignore[reportArgumentType]
        f"http://127.0.0.1:{port}",
        retry_delays=(0.0,),
    )
    return VoiceCallService(
        FakeAdmin(),  # pyright: ignore[reportArgumentType]
        forward,
        settings.model_copy(
            update={
                "qoder_environment_id": "env_1",
                "qoder_model": "ultimate",
                "qoder_api_base_url": f"http://127.0.0.1:{port}",
                "call_audio_sample_rate": CALL_RATE,
                "qoder_realtime_voice": "longanlingxin",
            }
        ),
        tokens,
        reconnect_delay=0.01,
        play_retry_delay=0.001,
    )


async def _wait_until(predicate, timeout: float = 5.0) -> None:
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.005)


def _b64(pcm: bytes) -> str:
    return base64.b64encode(pcm).decode("ascii")


async def test_happy_path_relay_resampling_and_graceful_close(settings):
    uplink_frames: list[dict] = []
    close_frames: list[dict] = []
    receipts: list[dict] = []
    completed_before = REGISTRY.get_sample_value(
        "b3_voice_calls_total", {"outcome": "completed"}
    ) or 0

    async def handler(ws):
        await ws.send(json.dumps({"type": "voice.ready"}))
        # One spoken reply: 2400 samples @24k -> ~800 samples @8k on the call.
        await ws.send(
            json.dumps({"type": "audio.delta", "payload": {"audio": _b64(_pcm(2400, 500))}})
        )
        await ws.send(json.dumps({"type": "audio.done"}))
        async for raw in ws:
            frame = json.loads(raw)
            if frame["type"] == "audio.append":
                uplink_frames.append(frame)
            elif frame["type"].startswith("playback."):
                receipts.append(frame)
            elif frame["type"] == "connection.close":
                close_frames.append(frame)
                await ws.send(
                    json.dumps(
                        {"type": "connection.closed", "payload": {"request_id": frame["payload"]["request_id"]}}
                    )
                )
                return

    async with serve(handler, "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        call = FakeCall([_pcm(400, 300), _pcm(400, 300)])  # 800 samples @8k
        async with httpx.AsyncClient() as http, respx.mock:
            route = respx.post(
                f"http://127.0.0.1:{port}/api/v1/forward/realtime/conversations"
            ).mock(return_value=httpx.Response(201, json={"id": "conv_1"}))
            service = _service(settings, port, http)

            async def hangup_after_playback():
                # ~800 samples @8k = 1600 bytes; the threshold is only reached
                # after the audio.done flush (soxr total output is exact).
                def uplink_signal_seen() -> bool:
                    up = _samples(
                        b"".join(base64.b64decode(f["payload"]["audio"]) for f in uplink_frames)
                    )
                    # soxr has filter latency: silence pushes the burst through.
                    return bool(np.count_nonzero(np.abs(up.astype(np.int32)) > 100) >= 1500)

                await _wait_until(
                    lambda: call.played_bytes() >= 1584 and uplink_signal_seen()
                )
                await call.hangup()

            async with asyncio.TaskGroup() as tg:
                tg.create_task(hangup_after_playback())
                tg.create_task(
                    asyncio.wait_for(service.run_call(call, external_id=CALLER), 10)  # pyright: ignore[reportArgumentType]
                )

    assert route.call_count == 1
    assert call.answered == 1 and call.closed == 1
    # Downlink: 2400 @24k -> ~800 @8k, signal preserved (value ~500, not silence).
    played = _samples(b"".join(call.sent))
    assert abs(len(played) - 800) <= 16
    assert np.count_nonzero(np.abs(played.astype(np.int32)) > 100) >= 700
    # Uplink: 800 @8k -> ~1600 @16k of non-silence reached the server, in the
    # official envelope (version + payload) -- top-level fields are rejected.
    uplink = _samples(b"".join(base64.b64decode(f["payload"]["audio"]) for f in uplink_frames))
    assert np.count_nonzero(np.abs(uplink.astype(np.int32)) > 100) >= 1500
    assert all(len(f["payload"]["audio"]) <= 4 * 32000 for f in uplink_frames)  # chunked
    assert all(f["version"] == "voice.realtime.v1" for f in uplink_frames)
    # Playback receipts: started before the first chunk, ended after audio.done.
    assert [f["type"] for f in receipts] == ["playback.started", "playback.ended"]
    assert all(f["payload"] == {} for f in receipts)  # no work/announcement ids
    # Graceful §11 close handshake happened before the call was closed.
    assert len(close_frames) == 1
    assert close_frames[0]["payload"]["request_id"].startswith("bye-call_1-")
    assert REGISTRY.get_sample_value(
        "b3_voice_calls_total", {"outcome": "completed"}
    ) == completed_before + 1


async def test_playback_interrupt_clears_send_buffer(settings):
    async def handler(ws):
        await ws.send(json.dumps({"type": "voice.ready"}))
        await ws.send(
            json.dumps({"type": "audio.delta", "payload": {"audio": _b64(_pcm(2400, 500))}})
        )
        await ws.send(json.dumps({"type": "playback.interrupt"}))
        async for raw in ws:
            frame = json.loads(raw)
            if frame["type"] == "connection.close":
                await ws.send(
                    json.dumps(
                        {"type": "connection.closed", "payload": {"request_id": frame["payload"]["request_id"]}}
                    )
                )
                return

    async with serve(handler, "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        call = FakeCall([_pcm(400, 300)])
        async with httpx.AsyncClient() as http, respx.mock:
            respx.post(
                f"http://127.0.0.1:{port}/api/v1/forward/realtime/conversations"
            ).mock(return_value=httpx.Response(201, json={"id": "conv_1"}))
            service = _service(settings, port, http)

            async def hangup_after_interrupt():
                await _wait_until(lambda: call.cleared >= 1)
                await call.hangup()

            async with asyncio.TaskGroup() as tg:
                tg.create_task(hangup_after_interrupt())
                tg.create_task(
                    asyncio.wait_for(service.run_call(call, external_id=CALLER), 10)  # pyright: ignore[reportArgumentType]
                )

    assert call.cleared == 1  # queued playback dropped on server interrupt
    assert call.closed == 1


async def test_error_frame_is_logged_and_call_continues(settings, caplog):
    """Regression: invalid_event errors were silently dropped -> dead silence."""

    async def handler(ws):
        await ws.send(json.dumps({"type": "voice.ready"}))
        await ws.send(
            json.dumps(
                {
                    "type": "error",
                    "payload": {"code": "invalid_event", "message": "bad frame"},
                }
            )
        )
        await ws.send(
            json.dumps({"type": "audio.delta", "payload": {"audio": _b64(_pcm(2400, 500))}})
        )
        await ws.send(json.dumps({"type": "audio.done"}))
        async for raw in ws:
            frame = json.loads(raw)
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
        call = FakeCall([_pcm(400, 300)])
        async with httpx.AsyncClient() as http, respx.mock:
            respx.post(
                f"http://127.0.0.1:{port}/api/v1/forward/realtime/conversations"
            ).mock(return_value=httpx.Response(201, json={"id": "conv_1"}))
            service = _service(settings, port, http)

            async def hangup_after_playback():
                await _wait_until(lambda: call.played_bytes() >= 1584)
                await call.hangup()

            async with asyncio.TaskGroup() as tg:
                tg.create_task(hangup_after_playback())
                tg.create_task(
                    asyncio.wait_for(service.run_call(call, external_id=CALLER), 10)  # pyright: ignore[reportArgumentType]
                )

    assert "invalid_event" in caplog.text  # surfaced, not swallowed
    assert call.played_bytes() >= 1584  # non-fatal error: audio still played
    assert call.closed == 1


async def test_buffer_full_backpressure_retries_same_chunk(settings):
    async def handler(ws):
        await ws.send(json.dumps({"type": "voice.ready"}))
        await ws.send(
            json.dumps({"type": "audio.delta", "payload": {"audio": _b64(_pcm(2400, 500))}})
        )
        await ws.send(json.dumps({"type": "audio.done"}))
        async for raw in ws:
            frame = json.loads(raw)
            if frame["type"] == "connection.close":
                await ws.send(
                    json.dumps(
                        {"type": "connection.closed", "payload": {"request_id": frame["payload"]["request_id"]}}
                    )
                )
                return

    async with serve(handler, "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        call = FakeCall([_pcm(400, 300)])
        call.send_effects = [BufferFullError("outgoing ring buffer full")]
        async with httpx.AsyncClient() as http, respx.mock:
            respx.post(
                f"http://127.0.0.1:{port}/api/v1/forward/realtime/conversations"
            ).mock(return_value=httpx.Response(201, json={"id": "conv_1"}))
            service = _service(settings, port, http)

            async def hangup_after_playback():
                await _wait_until(lambda: call.played_bytes() >= 1584)
                await call.hangup()

            async with asyncio.TaskGroup() as tg:
                tg.create_task(hangup_after_playback())
                tg.create_task(
                    asyncio.wait_for(service.run_call(call, external_id=CALLER), 10)  # pyright: ignore[reportArgumentType]
                )

    assert call.send_effects == []  # the BufferFullError was consumed by a retry
    assert call.played_bytes() >= 1584  # same chunk eventually played, none lost
    assert call.closed == 1


async def test_send_call_closed_stops_relay_and_closes_call(settings):
    async def handler(ws):
        await ws.send(json.dumps({"type": "voice.ready"}))
        await ws.send(
            json.dumps({"type": "audio.delta", "payload": {"audio": _b64(_pcm(2400, 500))}})
        )
        async for raw in ws:
            frame = json.loads(raw)
            if frame["type"] == "connection.close":
                await ws.send(
                    json.dumps(
                        {"type": "connection.closed", "payload": {"request_id": frame["payload"]["request_id"]}}
                    )
                )
                return

    async with serve(handler, "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        call = FakeCall([_pcm(400, 300)])
        call.send_effects = [CallClosedError("call is over")]
        async with httpx.AsyncClient() as http, respx.mock:
            respx.post(
                f"http://127.0.0.1:{port}/api/v1/forward/realtime/conversations"
            ).mock(return_value=httpx.Response(201, json={"id": "conv_1"}))
            service = _service(settings, port, http)
            # No hangup notification needed: CallClosedError IS the stop signal.
            await asyncio.wait_for(service.run_call(call, external_id=CALLER), 10)  # pyright: ignore[reportArgumentType]

    assert call.sent == []  # nothing played after the call ended
    assert call.closed == 1  # finally-block cleanup ran


async def test_ws_drop_reconnects_with_a_new_conversation(settings):
    paths: list[str] = []

    async def handler(ws):
        paths.append(ws.request.path)
        await ws.send(json.dumps({"type": "voice.ready"}))
        if len(paths) == 1:
            await ws.close(code=1011, reason="simulated drop")  # first leg dies
            return
        await ws.send(
            json.dumps({"type": "audio.delta", "payload": {"audio": _b64(_pcm(2400, 500))}})
        )
        await ws.send(json.dumps({"type": "audio.done"}))
        async for raw in ws:
            frame = json.loads(raw)
            if frame["type"] == "connection.close":
                await ws.send(
                    json.dumps(
                        {"type": "connection.closed", "payload": {"request_id": frame["payload"]["request_id"]}}
                    )
                )
                return

    async with serve(handler, "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        call = FakeCall([_pcm(400, 300)])
        async with httpx.AsyncClient() as http, respx.mock:
            route = respx.post(
                f"http://127.0.0.1:{port}/api/v1/forward/realtime/conversations"
            ).mock(
                side_effect=[
                    httpx.Response(201, json={"id": "conv_1"}),
                    httpx.Response(201, json={"id": "conv_2"}),
                ]
            )
            service = _service(settings, port, http)

            async def hangup_after_playback():
                await _wait_until(lambda: call.played_bytes() >= 1584)
                await call.hangup()

            async with asyncio.TaskGroup() as tg:
                tg.create_task(hangup_after_playback())
                tg.create_task(
                    asyncio.wait_for(service.run_call(call, external_id=CALLER), 10)  # pyright: ignore[reportArgumentType]
                )

    assert route.call_count == 2  # a NEW conversation per leg (60-min cap design)
    assert paths == [
        "/api/v1/forward/realtime?conversation_id=conv_1",
        "/api/v1/forward/realtime?conversation_id=conv_2",
    ]
    assert call.closed == 1
    assert call.played_bytes() >= 1584  # audio survived the reconnect


async def test_ws_401_invalidates_sat_before_rollover(settings):
    """Expired/revoked SAT at rollover: the bad token must be dropped, not reused."""
    paths: list[str] = []

    async def process_request(connection, request):
        if "conv_1" in request.path:
            return connection.respond(HTTPStatus.UNAUTHORIZED, "expired SAT\n")
        return None

    async def handler(ws):
        paths.append(ws.request.path)
        await ws.send(json.dumps({"type": "voice.ready"}))
        await ws.send(
            json.dumps({"type": "audio.delta", "payload": {"audio": _b64(_pcm(2400, 500))}})
        )
        await ws.send(json.dumps({"type": "audio.done"}))
        async for raw in ws:
            frame = json.loads(raw)
            if frame["type"] == "connection.close":
                await ws.send(
                    json.dumps(
                        {"type": "connection.closed", "payload": {"request_id": frame["payload"]["request_id"]}}
                    )
                )
                return

    async with serve(
        handler, "127.0.0.1", 0, process_request=process_request
    ) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        call = FakeCall([_pcm(400, 300)])
        async with httpx.AsyncClient() as http, respx.mock:
            route = respx.post(
                f"http://127.0.0.1:{port}/api/v1/forward/realtime/conversations"
            ).mock(
                side_effect=[
                    httpx.Response(201, json={"id": "conv_1"}),
                    httpx.Response(201, json={"id": "conv_2"}),
                ]
            )
            tokens = FakeTokens()
            forward = ForwardClient(
                http,
                tokens,  # pyright: ignore[reportArgumentType]
                f"http://127.0.0.1:{port}",
                on_auth_error=tokens.invalidate,
                retry_delays=(0.0,),
            )
            service = VoiceCallService(
                FakeAdmin(),  # pyright: ignore[reportArgumentType]
                forward,
                settings.model_copy(
                    update={
                        "qoder_environment_id": "env_1",
                        "qoder_model": "ultimate",
                        "qoder_api_base_url": f"http://127.0.0.1:{port}",
                        "call_audio_sample_rate": CALL_RATE,
                        "qoder_realtime_voice": "longanlingxin",
                    }
                ),
                tokens,
                reconnect_delay=0.01,
                play_retry_delay=0.001,
            )

            async def hangup_after_playback():
                await _wait_until(lambda: call.played_bytes() >= 1584)
                await call.hangup()

            async with asyncio.TaskGroup() as tg:
                tg.create_task(hangup_after_playback())
                tg.create_task(
                    asyncio.wait_for(service.run_call(call, external_id=CALLER), 10)  # pyright: ignore[reportArgumentType]
                )

    assert tokens.invalidated == ["idn_1"]  # WS handshake 401 dropped the cached SAT
    assert route.call_count == 2
    assert paths == ["/api/v1/forward/realtime?conversation_id=conv_2"]
    assert call.closed == 1
    assert call.played_bytes() >= 1584  # the call survived the auth rollover