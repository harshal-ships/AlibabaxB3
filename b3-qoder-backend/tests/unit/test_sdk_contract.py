"""Insurance for locked fix #4: the beta SDK must accept install_signal_handlers.

Verified against the 1.1.0b13 README; this test fails fast if a future
version changes the signature before app.py wiring relies on it.
M2 adds the same insurance for the WA inbound/reply surface the adapter uses.
"""

import dataclasses
import inspect


def test_run_forever_accepts_install_signal_handlers():
    from agentduet import SessionManager

    sig = inspect.signature(SessionManager.run_forever)
    assert "install_signal_handlers" in sig.parameters, (
        "agentduet run_forever lost install_signal_handlers; "
        "app.py shutdown design (fix #4) must be revisited"
    )


def test_open_session_adopts_participant():
    from agentduet import SessionManager

    sig = inspect.signature(SessionManager.open_session)
    assert "participant" in sig.parameters
    assert sig.parameters["participant"].kind is inspect.Parameter.KEYWORD_ONLY


def test_send_message_idempotency_and_conversation_kwargs():
    from agentduet import Session

    sig = inspect.signature(Session.send_message)
    for name in ("client_msg_id", "conversation"):
        assert name in sig.parameters
        assert sig.parameters[name].kind is inspect.Parameter.KEYWORD_ONLY


def test_keep_alive_is_async_context_manager():
    from agentduet import Session

    inner = getattr(Session.keep_alive, "__wrapped__", Session.keep_alive)
    assert inspect.isasyncgenfunction(inner), (
        "Session.keep_alive must stay an @asynccontextmanager async generator"
    )


def test_incoming_message_carries_session_and_conversation():
    from agentduet import IncomingMessage

    fields = {f.name for f in dataclasses.fields(IncomingMessage)}
    assert {"id", "subscriber_id", "from_address", "payload", "session_id", "conversation"} <= fields


def test_send_wa_message_shape():
    from agentduet import SendWAMessage

    fields = {f.name for f in dataclasses.fields(SendWAMessage)}
    assert {"api_version", "data"} <= fields
    assert SendWAMessage.WIRE_CHANNEL == "WA"


def test_retryable_send_errors_exist():
    import agentduet
    from agentduet import MessageErrorCode

    assert MessageErrorCode.OUTBOUND_MSG_OVERFLOW == "OUTBOUND_MSG_OVERFLOW"
    assert issubclass(agentduet.OutboundOverflowError, agentduet.AgentDuetError)
    assert issubclass(agentduet.RequestTimeoutError, agentduet.AgentDuetError)
    # Timeout is NOT a TransportError subclass: the adapter catches it explicitly.
    assert not issubclass(agentduet.RequestTimeoutError, agentduet.TransportError)


# --- M4: TELCO call surface the voice relay relies on ---


def test_incoming_call_notification_shape():
    from agentduet import IncomingCallNotification

    fields = {f.name for f in dataclasses.fields(IncomingCallNotification)}
    assert {
        "call_id",
        "subscriber_id",
        "from_address",
        "to_address",
        "session_id",
        "conversation",
    } <= fields
    assert isinstance(IncomingCallNotification.network, property)


def test_process_call_and_call_media_surface():
    from agentduet import Call, CallParty, Session

    assert "noti" in inspect.signature(Session.process_call).parameters
    for name in ("answer", "send_audio", "clear_send_audio_buffer", "close"):
        assert inspect.iscoroutinefunction(getattr(Call, name)), name
    # on_hangup is sync decorator sugar; audio_stream is a plain method
    # returning an async iterator (lazy bind, order-independent).
    assert callable(Call.on_hangup)
    assert not inspect.iscoroutinefunction(CallParty.audio_stream)


def test_call_audio_config_rates_and_errors():
    import agentduet
    from agentduet import CallAudioConfig

    for rate in (8000, 16000, 24000):
        assert CallAudioConfig(sample_rate=rate).sample_rate == rate
    try:
        CallAudioConfig(sample_rate=44100)  # pyright: ignore[reportArgumentType]
    except ValueError:
        pass
    else:
        raise AssertionError("CallAudioConfig must reject non-telephony rates")
    assert issubclass(agentduet.CallClosedError, agentduet.CallError)
    assert hasattr(agentduet, "BufferFullError")


def test_answer_and_close_return_command_result_not_raise():
    from agentduet.call import CommandResult

    assert hasattr(CommandResult, "__bool__")
    assert not bool(CommandResult(success=False))
    assert bool(CommandResult(success=True))