"""TELCO call <-> Forward Realtime audio relay (M4, §11).

One call = one Realtime conversation at a time, under the SAME Identity and
Template as the messaging channel. The relay:
- answers the AgentDuet call, then streams caller audio uplink
  (call_rate -> 16 kHz PCM16 mono Base64 audio.append) and spoken replies
  downlink (24 kHz audio.delta -> call_rate -> call.send_audio);
- honors interruption: server playback.interrupt -> clear_send_audio_buffer
  (drops queued playback and tells the server to stop);
- reconnects with a NEW conversation when the WebSocket drops while the call
  is still live (§11 caps a connection at 60 minutes);
- closes gracefully on hangup: connection.close/request_id handshake, then
  call.close() (idempotent) in finally.

Verified AgentDuet semantics (1.1.0b13): caller.audio_stream() ends cleanly
on termination; send_audio raises CallClosedError when the call is over
(stop signal) and BufferFullError on back-pressure (retry same chunk);
on_hangup fires exactly once; async event handlers run inline on the loop.
"""

import asyncio
import base64
import contextlib
import logging
from uuid import uuid4

import structlog
from agentduet import BufferFullError, Call, CallClosedError
from websockets.exceptions import ConnectionClosed, InvalidStatus

from b3_backend.admin.client import AdminClient
from b3_backend.config import Settings
from b3_backend.forward.client import ForwardClient, ForwardError
from b3_backend.forward.realtime import RealtimeConnection, RealtimeError, connect_realtime
from b3_backend.obs.metrics import VOICE_CALLS
from b3_backend.voice.resample import PcmResampler

logger = logging.getLogger(__name__)

REALTIME_INPUT_RATE = 16000  # §11 audio.append
REALTIME_OUTPUT_RATE = 24000  # §11 audio.delta
UPLINK_CHUNK_BYTES = 32000  # 1s of 16 kHz PCM16; far below the 256 KiB frame cap


class VoiceCallService:
    def __init__(
        self,
        admin: AdminClient,
        forward: ForwardClient,
        settings: Settings,
        token_provider,
        *,
        reconnect_delay: float = 1.0,
        play_retry_delay: float = 0.02,
    ) -> None:
        self._admin = admin
        self._forward = forward
        self._settings = settings
        self._token_provider = token_provider
        self._reconnect_delay = reconnect_delay
        self._play_retry_delay = play_retry_delay

    async def _template(self) -> str:
        if not self._settings.qoder_environment_id or not self._settings.qoder_model:
            raise ForwardError(
                "QODER_ENVIRONMENT_ID and QODER_MODEL must be set for template bootstrap"
            )
        # ensure_template is idempotent (409 -> existing) and mapping-cached.
        return await self._admin.ensure_template(
            name=self._settings.qoder_template_name,
            model=self._settings.qoder_model,
            environment_id=self._settings.qoder_environment_id,
        )

    async def run_call(self, call: Call, *, external_id: str) -> None:
        """Relay one answered call until hangup; always closes the call."""
        with structlog.contextvars.bound_contextvars(call_id=call.id, external_id=external_id):
            try:
                await self._run_call(call, external_id=external_id)
            except Exception:
                VOICE_CALLS.labels("error").inc()
                raise
            finally:
                structlog.contextvars.unbind_contextvars("identity_id")
            VOICE_CALLS.labels("completed").inc()

    async def _run_call(self, call: Call, *, external_id: str) -> None:
        identity_id = await self._admin.ensure_identity(external_id)
        template_id = await self._template()
        answered = await call.answer()
        if not answered:
            logger.warning("call %s answer failed; closing", call.id)
            await call.close()
            return
        structlog.contextvars.bind_contextvars(identity_id=identity_id)
        stop = asyncio.Event()

        @call.on_hangup
        async def _hung_up(_data: object) -> None:
            stop.set()

        try:
            while not stop.is_set():
                conversation_id = await self._forward.create_realtime_conversation(
                    identity_id,
                    template_id,
                    voice=self._settings.qoder_realtime_voice,
                    idempotency_key=f"call-{call.id}-{uuid4().hex}",
                )
                try:
                    async with connect_realtime(
                        self._settings.qoder_api_base_url,
                        conversation_id,
                        identity_id,
                        self._token_provider,
                    ) as conn:
                        await conn.wait_ready()
                        await self._relay(call, conn, stop)
                except (ConnectionClosed, OSError, RealtimeError, InvalidStatus) as exc:
                    if stop.is_set():
                        break
                    if isinstance(exc, InvalidStatus) and exc.response.status_code == 401:
                        # Expired/revoked SAT during rollover: drop the cached
                        # token so the next conversation mints a fresh one.
                        self._forward.refresh_auth(identity_id)
                    logger.warning(
                        "realtime link for call %s dropped (%s); new conversation", call.id, exc
                    )
                    await asyncio.sleep(self._reconnect_delay)
                    continue
                if stop.is_set():
                    break
                # Clean server-side end while the call is live (e.g. the
                # 60-minute connection cap): roll over to a new conversation.
                logger.info("realtime conversation for call %s ended; rolling over", call.id)
        finally:
            await call.close()

    async def _relay(self, call: Call, conn: RealtimeConnection, stop: asyncio.Event) -> None:
        ended = asyncio.Event()  # this WebSocket leg is finished
        call_rate = self._settings.call_audio_sample_rate

        async def uplink() -> None:
            up = PcmResampler(call_rate, REALTIME_INPUT_RATE)
            try:
                async for chunk in call.caller.audio_stream():
                    if stop.is_set() or ended.is_set():
                        break
                    pcm = up.process(chunk)
                    for i in range(0, len(pcm), UPLINK_CHUNK_BYTES):
                        await conn.append_audio(pcm[i : i + UPLINK_CHUNK_BYTES])
                if not (stop.is_set() or ended.is_set()):
                    await conn.append_audio(up.flush())
            except ConnectionClosed:
                ended.set()  # socket died under a send: downlink will notice too

        async def downlink() -> None:
            down = PcmResampler(REALTIME_OUTPUT_RATE, call_rate)
            # Active audio segment: (work_id, announcement_id) echoed in the
            # playback receipts; None between segments.
            seg: tuple[str | None, str | None] | None = None
            stop_task = asyncio.create_task(stop.wait())
            try:
                while not ended.is_set():
                    recv_task = asyncio.create_task(conn.receive())
                    done, _ = await asyncio.wait(
                        {recv_task, stop_task}, return_when=asyncio.FIRST_COMPLETED
                    )
                    if recv_task not in done:
                        recv_task.cancel()
                        with contextlib.suppress(asyncio.CancelledError):
                            await recv_task
                        return  # hangup: unwind, graceful close follows
                    try:
                        frame = recv_task.result()
                    except (ConnectionClosed, RealtimeError):
                        # Socket died (or sent garbage): end this leg quietly;
                        # the outer loop rolls over to a new conversation.
                        return
                    kind = frame.get("type", "")
                    payload = conn.payload(frame)
                    if kind == "audio.delta":
                        if seg is None:
                            seg = (frame.get("work_id"), frame.get("announcement_id"))
                            await conn.playback_receipt(
                                "started", work_id=seg[0], announcement_id=seg[1]
                            )
                        pcm = base64.b64decode(payload.get("audio", ""))
                        await self._play(call, down.process(pcm), stop)
                    elif kind == "audio.done":
                        await self._play(call, down.flush(), stop)
                        down = PcmResampler(REALTIME_OUTPUT_RATE, call_rate)
                        if seg is not None:
                            # All chunks were handed to the call (send_audio
                            # awaits with back-pressure): segment is played.
                            await conn.playback_receipt(
                                "ended", work_id=seg[0], announcement_id=seg[1]
                            )
                            seg = None
                    elif kind == "playback.interrupt":
                        # Caller spoke over the reply: drop queued playback.
                        with contextlib.suppress(CallClosedError):
                            await call.clear_send_audio_buffer()
                        down = PcmResampler(REALTIME_OUTPUT_RATE, call_rate)
                        if seg is not None:
                            await conn.playback_receipt(
                                "cancelled", work_id=seg[0], announcement_id=seg[1]
                            )
                            seg = None
                    elif kind == "transcript.final":
                        logger.info(
                            "call %s transcript [%s]: %s",
                            call.id,
                            payload.get("role"),
                            payload.get("text"),
                        )
                    elif kind == "error":
                        # Protocol/service error (e.g. invalid_event): surface
                        # it instead of silently dropping the frame.
                        logger.warning(
                            "call %s realtime error %s: %s",
                            call.id,
                            payload.get("code"),
                            payload.get("message"),
                        )
                    elif kind == "connection.closed":
                        return  # server ended this leg; outer loop rolls over
                    elif kind.startswith("work."):
                        logger.info("call %s background %s: %s", call.id, kind, frame.get("work_id"))
                    else:
                        logger.debug("call %s realtime frame: %s", call.id, kind)
            finally:
                stop_task.cancel()
                ended.set()

        async with asyncio.TaskGroup() as tg:
            tg.create_task(uplink(), name=f"up-{call.id}")
            tg.create_task(downlink(), name=f"down-{call.id}")
        if stop.is_set():
            # §11 close handshake while the socket may still be open.
            await conn.close(f"bye-{call.id}-{uuid4().hex}")

    async def _play(self, call: Call, pcm: bytes, stop: asyncio.Event) -> None:
        if not pcm:
            return
        while not stop.is_set():
            try:
                await call.send_audio(pcm)
                return
            except BufferFullError:
                # Outgoing ring buffer full: back-pressure, retry same chunk.
                await asyncio.sleep(self._play_retry_delay)
            except CallClosedError:
                stop.set()  # the call is over: stop producing audio
                return