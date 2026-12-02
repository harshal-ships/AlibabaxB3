import os

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from b3_backend.config import Settings
from b3_backend.store.models import Base


def pytest_collection_modifyitems(config, items):
    """Contract/chaos lanes are opt-in; unit lane never needs Docker or network."""
    skip_contract = pytest.mark.skip(reason="set RUN_CONTRACT=1 to run contract tests")
    skip_chaos = pytest.mark.skip(reason="set RUN_CHAOS=1 to run chaos tests")
    for item in items:
        if "contract" in item.keywords and os.environ.get("RUN_CONTRACT") != "1":
            item.add_marker(skip_contract)
        if "chaos" in item.keywords and os.environ.get("RUN_CHAOS") != "1":
            item.add_marker(skip_chaos)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        agentduet_api_key="test-api-key",
        agentduet_connector_uuid="00000000-0000-0000-0000-000000000000",
        qoder_sa_key="test-sa-key",
        qoder_pat=None,  # never inherit a shell-exported QODER_PAT
        admin_api_token="test-admin-token-0123456789",
        database_url="sqlite+aiosqlite://",
    )


@pytest.fixture
async def engine():
    eng = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest.fixture
async def db_session(engine):
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session


@pytest.fixture
async def session_maker(engine):
    return async_sessionmaker(engine, expire_on_commit=False)