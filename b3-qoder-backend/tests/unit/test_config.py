"""Settings validation regressions (env values arrive as strings)."""

import pytest
from pydantic import ValidationError

from b3_backend.config import Settings


@pytest.fixture
def required_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENTDUET_API_KEY", "sk-test-0123456789")
    monkeypatch.setenv("AGENTDUET_CONNECTOR_UUID", "conn-test")
    monkeypatch.setenv("ADMIN_API_TOKEN", "test-admin-token-0123456789")


@pytest.mark.usefixtures("required_env")
@pytest.mark.parametrize("rate", ["8000", "16000", "24000"])
def test_sample_rate_accepts_env_string(rate: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # Regression: .env delivers strings; int Literals must not reject them.
    monkeypatch.setenv("CALL_AUDIO_SAMPLE_RATE", rate)
    assert Settings().call_audio_sample_rate == int(rate)  # pyright: ignore[reportCallIssue]


@pytest.mark.usefixtures("required_env")
def test_sample_rate_rejects_invalid_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CALL_AUDIO_SAMPLE_RATE", "44100")
    with pytest.raises(ValidationError):
        Settings()  # pyright: ignore[reportCallIssue]


@pytest.mark.usefixtures("required_env")
def test_admin_token_min_length(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADMIN_API_TOKEN", "short")
    with pytest.raises(ValidationError):
        Settings()  # pyright: ignore[reportCallIssue]


@pytest.mark.usefixtures("required_env")
def test_pat_accepted_in_local_without_sa_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("QODER_SA_KEY", raising=False)
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        environment="local",
        qoder_pat="pt-test-token",
    )
    assert settings.qoder_pat is not None
    assert settings.qoder_pat.get_secret_value() == "pt-test-token"
    assert settings.qoder_sa_key is None


@pytest.mark.usefixtures("required_env")
@pytest.mark.parametrize("env", ["staging", "prod"])
def test_pat_rejected_outside_local(env: str) -> None:
    with pytest.raises(ValidationError, match="local-only"):
        Settings(
            _env_file=None,  # pyright: ignore[reportCallIssue]
            environment=env,
            qoder_pat="pt-test-token",
        )


@pytest.mark.usefixtures("required_env")
def test_staging_without_pat_boots(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("QODER_PAT", raising=False)
    settings = Settings(_env_file=None, environment="staging")  # pyright: ignore[reportCallIssue]
    assert settings.qoder_pat is None


@pytest.mark.usefixtures("required_env")
def test_empty_pat_means_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    # `QODER_PAT=` in .env must not trip the local-only gate in staging.
    monkeypatch.setenv("QODER_PAT", "")
    settings = Settings(_env_file=None, environment="staging")  # pyright: ignore[reportCallIssue]
    assert settings.qoder_pat is None


@pytest.mark.usefixtures("required_env")
def test_pat_requires_pt_prefix() -> None:
    with pytest.raises(ValidationError, match="pt-"):
        Settings(
            _env_file=None,  # pyright: ignore[reportCallIssue]
            environment="local",
            qoder_pat="sa-not-a-pat",
        )


@pytest.mark.usefixtures("required_env")
def test_realtime_voice_rejects_non_preset() -> None:
    # Regression: live call failed with 400 invalid_voice for "alloy".
    with pytest.raises(ValidationError, match="preset"):
        Settings(
            _env_file=None,  # pyright: ignore[reportCallIssue]
            qoder_realtime_voice="alloy",
        )


@pytest.mark.usefixtures("required_env")
def test_realtime_voice_accepts_preset_and_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        qoder_realtime_voice="longanlingxin",
    )
    assert settings.qoder_realtime_voice == "longanlingxin"
    monkeypatch.setenv("QODER_REALTIME_VOICE", "")
    assert Settings(_env_file=None).qoder_realtime_voice is None  # pyright: ignore[reportCallIssue]


@pytest.mark.usefixtures("required_env")
def test_sse_read_timeout_accepts_env_string_with_floor(monkeypatch: pytest.MonkeyPatch) -> None:
    # Regression: the shared httpx 5s default tore the SSE stream down mid-turn.
    monkeypatch.setenv("FORWARD_SSE_READ_TIMEOUT_SECONDS", "90")
    assert Settings(_env_file=None).forward_sse_read_timeout_seconds == 90  # pyright: ignore[reportCallIssue]
    monkeypatch.setenv("FORWARD_SSE_READ_TIMEOUT_SECONDS", "5")
    with pytest.raises(ValidationError, match=">= 30"):
        Settings(_env_file=None)  # pyright: ignore[reportCallIssue]