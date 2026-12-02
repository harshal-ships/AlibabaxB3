"""Forward Realtime (Beta) WebSocket leg (§11 Voice Conversations).

Verified against the architecture guide §11:
- GET /realtime?conversation_id=conv_… (WebSocket), Bearer <Identity SAT>.
- Audio/text are sent only after voice.ready; a connection stays open up to
  60 minutes (the relay reconnects with a NEW conversation when it drops).
- Uplink audio.append: PCM16, 16 kHz, mono, Base64. text.message up to 16 KiB.
- Downlink audio.delta: PCM16, 24 kHz, mono, Base64, closed by audio.done;
  transcript.delta/final (role, text); work.* background events; playback
  receipts (started/ended/cancelled).
- Interruption: client sends interrupt, or server sends playback.interrupt;
  either way playback stops and the queue is cleared.
- Close: connection.close with request_id -> connection.closed, same id.
- Frames are UTF-8 JSON text; a client message is up to 256 KiB.

ASSUMPTION (contract lane must confirm): the JSON field keys inside frames
(base64 under "audio", text under "text", "request_id"). §11 names the
events and audio formats but not the field keys, and the official docs
index (docs.qoder.com/llms.txt) has no realtime page yet.
"""

import asyncio
import base64
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from urllib.parse import quote, urlsplit, urlunsplit

from websockets.asyncio.client import connect as ws_connect
from websockets.exceptions import ConnectionClosed

logger = logging.getLogger(__name__)

MAX_FRAME_BYTES = 256 * 1024  # §11 client message cap
MAX_TEXT_BYTES = 16 * 1024  # §11 text.message cap
READY_TIMEOUT_SECONDS = 15.0
CLOSE_TIMEOUT_SECONDS = 5.0


class RealtimeError(RuntimeError):
    """Realtime protocol violation (frame too large, missing voice.ready)."""


class RealtimeConnection:
    """One WebSocket to /realtime; JSON frames in both directions."""

    def __init__(self, ws) -> None:
        self._ws = ws

    async def send(self, frame: dict) -> None:
        data = json.dumps(frame)
        if len(data.encode("utf-8")) > MAX_FRAME_BYTES:
            raise RealtimeError(f"client frame exceeds the 256 KiB cap ({frame.get('type')})")
        await self._ws.send(data)

    async def receive(self) -> dict:
        """Next server frame; raises ConnectionClosed when the socket ends."""
        raw = await self._ws.recv()
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        frame = json.loads(raw)
        if not isinstance(frame, dict):
            raise RealtimeError(f"non-object realtime frame: {raw[:100]!r}")
        return frame

    async def wait_ready(self, timeout: float = READY_TIMEOUT_SECONDS) -> dict:
        async with asyncio.timeout(timeout):
            while True:
                frame = await self.receive()
                if frame.get("type") == "voice.ready":
                    return frame
                logger.debug("pre-ready realtime frame: %s", frame.get("type"))

    async def append_audio(self, pcm16_16k: bytes) -> None:
        if pcm16_16k:
            await self.send(
                {"type": "audio.append", "audio": base64.b64encode(pcm16_16k).decode("ascii")}
            )

    async def send_text(self, text: str) -> None:
        if len(text.encode("utf-8")) > MAX_TEXT_BYTES:
            raise RealtimeError("text.message exceeds the 16 KiB cap")
        await self.send({"type": "text.message", "text": text})

    async def interrupt(self) -> None:
        await self.send({"type": "interrupt"})

    async def close(self, request_id: str, timeout: float = CLOSE_TIMEOUT_SECONDS) -> None:
        """connection.close -> await connection.closed (same request_id)."""
        try:
            await self.send({"type": "connection.close", "request_id": request_id})
            async with asyncio.timeout(timeout):
                while True:
                    frame = await self.receive()
                    if (
                        frame.get("type") == "connection.closed"
                        and frame.get("request_id") == request_id
                    ):
                        return
        except (ConnectionClosed, TimeoutError, RealtimeError):
            # The socket may already be gone (server closed first): the
            # handshake is best-effort; transport teardown follows anyway.
            logger.debug("realtime close handshake incomplete (request %s)", request_id)


@asynccontextmanager
async def connect_realtime(
    base_url: str,
    conversation_id: str,
    identity_id: str,
    token_provider: Callable[[str], Awaitable[str]],
) -> AsyncIterator[RealtimeConnection]:
    parts = urlsplit(base_url)
    scheme = "wss" if parts.scheme == "https" else "ws"
    url = urlunsplit(
        (
            scheme,
            parts.netloc,
            "/api/v1/forward/realtime",
            f"conversation_id={quote(conversation_id)}",
            "",
        )
    )
    token = await token_provider(identity_id)
    async with ws_connect(
        url,
        additional_headers={"Authorization": f"Bearer {token}"},
        max_size=1024 * 1024,
        ping_interval=20,
    ) as ws:
        yield RealtimeConnection(ws)