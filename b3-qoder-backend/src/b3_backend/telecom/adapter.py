import asyncio
import logging

from agentduet import CallAudioConfig, SessionManager, SessionManagerConfig

from b3_backend.config import Settings

logger = logging.getLogger(__name__)


class TelecomAdapter:
    """AgentDuet edge. Lifecycle is structural: no code path exposes bare start().

    - async with connects (__aenter__); handlers registered BEFORE delivery.
    - run_forever(install_signal_handlers=False): app.py owns unified shutdown
      alongside uvicorn (locked fix #4; kwarg verified against 1.1.0b13 README).
    - Handlers do cheap work inline (dedup claim, process_call within 10s)
      and spawn slow work into the shared TaskGroup.
    """

    def __init__(self, settings: Settings) -> None:
        self._config = SessionManagerConfig.create(
            api_key=settings.agentduet_api_key.get_secret_value(),
            connector_uuid=settings.agentduet_connector_uuid,
            base_url=settings.agentduet_base_url,
            call_audio=CallAudioConfig(sample_rate=settings.call_audio_sample_rate),
        )
        self._sm: SessionManager | None = None

    async def run(self, tg: asyncio.TaskGroup) -> None:
        async with SessionManager(self._config) as sm:
            self._sm = sm
            self._register_handlers(sm, tg)
            await sm.run_forever(install_signal_handlers=False)

    async def shutdown(self) -> None:
        """disconnect() wakes a pending run_forever(); idempotent."""
        if self._sm is not None:
            await self._sm.disconnect()

    def _register_handlers(self, sm: SessionManager, tg: asyncio.TaskGroup) -> None:
        # M2: @sm.on_incoming_message -> dedup claim -> mapper -> forward -> reply
        # M4: @sm.on_incoming_call    -> process_call(noti) within 10s -> voice relay
        logger.warning("telecom handlers not implemented yet (M2/M4); inbound events are ignored")