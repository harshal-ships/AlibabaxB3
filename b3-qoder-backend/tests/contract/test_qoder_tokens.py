"""Real-endpoint contract lane (RUN_CONTRACT=1 + credentials in env).

These tests hit live Qoder endpoints and exist to catch the class of bug that
mock-only tests masked before: assumed request/response shapes. Run:
    RUN_CONTRACT=1 QODER_SA_KEY=... uv run pytest -m contract
Optionally set QODER_TEST_IDENTITY_ID to also exercise identity SAT issuance.
"""

import os

import httpx
import pytest

from b3_backend.config import Settings
from b3_backend.secrets.env import EnvSecretsProvider
from b3_backend.tokens.manager import TokenManager

pytestmark = pytest.mark.contract


def _settings() -> Settings:
    return Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        agentduet_api_key="contract-lane",
        agentduet_connector_uuid="contract-lane",
        admin_api_token="contract-lane-token-0123456789",
    )


async def test_admin_sat_exchange_real():
    if not os.environ.get("QODER_SA_KEY"):
        pytest.skip("QODER_SA_KEY not set")
    async with httpx.AsyncClient() as http:
        tm = TokenManager(http, EnvSecretsProvider(), _settings())
        token = await tm.admin_sat()
        assert isinstance(token, str) and token


async def test_identity_sat_real():
    identity_id = os.environ.get("QODER_TEST_IDENTITY_ID")
    if not os.environ.get("QODER_SA_KEY") or not identity_id:
        pytest.skip("QODER_SA_KEY / QODER_TEST_IDENTITY_ID not set")
    async with httpx.AsyncClient() as http:
        tm = TokenManager(http, EnvSecretsProvider(), _settings())
        token = await tm.identity_sat(identity_id)
        assert isinstance(token, str) and token