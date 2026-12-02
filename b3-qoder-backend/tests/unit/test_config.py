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