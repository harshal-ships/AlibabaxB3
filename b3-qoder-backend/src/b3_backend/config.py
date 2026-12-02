from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# §11 (beta) preset voices for config.audio.output.voice; the API rejects
# anything else with 400 invalid_voice (verified: create-conversation docs).
_REALTIME_VOICES = {"longanqian", "longanlingxin", "longanlingxi", "longanxiaoxin", "longanlufeng"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["local", "staging", "prod"] = "local"
    log_level: str = "INFO"
    log_format: Literal["json", "console"] = "json"

    database_url: str = "sqlite+aiosqlite:///./b3_backend.db"
    secrets_backend: Literal["env", "aws"] = "env"

    agentduet_api_key: SecretStr
    agentduet_connector_uuid: str
    agentduet_base_url: str | None = None
    call_audio_sample_rate: Literal[8000, 16000, 24000] = 16000
    wa_api_version: str = "v23.0"
    qoder_realtime_voice: str | None = None

    qoder_sa_key: SecretStr | None = None
    # §03: development/testing may use a PAT (pt-...) instead of the SA Key.
    # LOCAL ONLY: startup fails if set in staging/prod; SA Key always wins.
    qoder_pat: SecretStr | None = None
    qoder_api_base_url: str = "https://api.qoder.com"
    qoder_openapi_base_url: str = "https://openapi.qoder.sh"
    qoder_environment_id: str | None = None
    qoder_template_name: str = "b3-default"
    qoder_model: str | None = None
    sat_ttl_seconds: int = 43200
    sat_refresh_skew_seconds: int = 60

    admin_api_token: SecretStr
    http_host: str = "0.0.0.0"
    http_port: int = 8080
    mcp_mount_path: str = "/mcp"
    # Vault static_bearer credentials (§06/§13): workspace token = shared
    # service credential (Administrator SAT-created); identity tokens map
    # token -> external_id (Identity SAT-created, one per end user).
    mcp_workspace_token: SecretStr | None = None
    mcp_identity_tokens: dict[str, str] = {}
    # Host header allowlist for DNS-rebinding protection when deployed behind
    # a public domain; empty keeps the SDK localhost-only default.
    mcp_allowed_hosts: list[str] = []

    b3_business_api_base_url: str | None = None
    b3_business_api_token: SecretStr | None = None

    session_silence_window_seconds: int = 1800
    dedup_processing_stale_seconds: int = 300
    forward_turn_timeout_seconds: int = 300
    # SSE stream silence tolerated before a reconnect (cursor-resumed, so a
    # reconnect is lossless -- but it adds latency and warning noise). The
    # shared httpx client's 5s default fired mid-turn on every quiet model call.
    forward_sse_read_timeout_seconds: int = 120

    # §08 hourly usage reconciliation (Asia/Shanghai windows, admin SAT).
    usage_reconcile_enabled: bool = True
    usage_reconcile_catchup_hours: int = 24

    @field_validator("call_audio_sample_rate", mode="before")
    @classmethod
    def _sample_rate_int(cls, v: object) -> object:
        # env/.env values arrive as strings; int Literals don't coerce them.
        return int(v) if isinstance(v, str) else v

    @field_validator("agentduet_connector_uuid")
    @classmethod
    def _connector_uuid_nonempty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("AGENTDUET_CONNECTOR_UUID must not be empty")
        return v.strip()

    @field_validator("admin_api_token")
    @classmethod
    def _admin_token_strong(cls, v: SecretStr) -> SecretStr:
        if len(v.get_secret_value()) < 16:
            raise ValueError("ADMIN_API_TOKEN must be set and >= 16 chars (no default token)")
        return v

    @field_validator("sat_ttl_seconds")
    @classmethod
    def _ttl_cap(cls, v: int) -> int:
        if not 1 <= v <= 43200:
            raise ValueError("SAT ttl_seconds must be 1..43200 (12h)")
        return v

    @field_validator("usage_reconcile_catchup_hours")
    @classmethod
    def _catchup_cap(cls, v: int) -> int:
        if not 1 <= v <= 744:
            raise ValueError("USAGE_RECONCILE_CATCHUP_HOURS must be 1..744 (API window cap)")
        return v

    @field_validator("forward_sse_read_timeout_seconds")
    @classmethod
    def _sse_read_timeout_floor(cls, v: int) -> int:
        # Below ~30s we are back to reconnect churn on slow turns.
        if v < 30:
            raise ValueError("FORWARD_SSE_READ_TIMEOUT_SECONDS must be >= 30")
        return v

    @field_validator("qoder_realtime_voice", mode="before")
    @classmethod
    def _voice_preset(cls, v: object) -> object:
        # empty .env value = unset -> server default voice (longanqian)
        if isinstance(v, str) and not v.strip():
            return None
        if isinstance(v, str) and v not in _REALTIME_VOICES:
            raise ValueError(
                "QODER_REALTIME_VOICE must be a preset: "
                f"{', '.join(sorted(_REALTIME_VOICES))} (or empty for the default)"
            )
        return v

    @field_validator("qoder_pat", mode="before")
    @classmethod
    def _pat_empty_is_unset(cls, v: object) -> object:
        # `QODER_PAT=` in .env must mean "unset", not SecretStr("").
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @field_validator("qoder_pat")
    @classmethod
    def _pat_prefix(cls, v: SecretStr | None) -> SecretStr | None:
        if v is not None and not v.get_secret_value().startswith("pt-"):
            raise ValueError("QODER_PAT must be a personal access token starting with 'pt-'")
        return v

    @model_validator(mode="after")
    def _pat_local_only(self) -> "Settings":
        if self.qoder_pat is not None and self.environment != "local":
            raise ValueError(
                "QODER_PAT is local-only (§03 dev/testing); "
                "use QODER_SA_KEY in staging/prod"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    # Required fields are sourced from env/.env by pydantic-settings at runtime.
    return Settings()  # pyright: ignore[reportCallIssue]