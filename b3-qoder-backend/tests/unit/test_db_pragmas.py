"""SQLite connections get WAL + busy_timeout automatically (file-backed DB)."""

from b3_backend.store.db import build_engine


async def test_sqlite_pragmas(tmp_path, settings):
    cfg = settings.model_copy(
        update={"database_url": f"sqlite+aiosqlite:///{tmp_path}/pragma.db"}
    )
    engine = build_engine(cfg)
    try:
        async with engine.connect() as conn:
            journal = (await conn.exec_driver_sql("PRAGMA journal_mode")).scalar_one()
            busy = (await conn.exec_driver_sql("PRAGMA busy_timeout")).scalar_one()
        assert journal == "wal"
        assert busy == 5000
    finally:
        await engine.dispose()