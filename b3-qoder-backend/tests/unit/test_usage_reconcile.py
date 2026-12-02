"""UsageReconciler: Shanghai hour windows, per-hour dedup, ledger-vs-API diff."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
import respx

from b3_backend.admin.client import AdminClient, AdminError
from b3_backend.obs.metrics import REGISTRY
from b3_backend.store.repos import DedupRepo, LedgerRepo, MappingRepo
from b3_backend.tokens.manager import TokenManager
from b3_backend.usage.reconcile import UsageReconciler, hour_window
from tests.unit.test_token_manager import DictSecrets

BASE = "https://api.qoder.com/api/v1/forward"
EXCHANGE_URL = "https://openapi.qoder.sh/api/v1/serviceToken/exchange"
IDENTITY_USAGE_URL = f"{BASE}/usage/identities"
TEMPLATE_USAGE_URL = f"{BASE}/usage/templates"

T0 = datetime(2026, 12, 2, 3, 0, tzinfo=UTC)  # 11:00 Shanghai
T1 = T0 + timedelta(hours=1)


@pytest.mark.parametrize(
    ("now", "expected_start"),
    [
        # 12:10 Shanghai: hour 11 is aggregated (past :05) -> [11:00, 12:00)
        (datetime(2026, 12, 2, 4, 10, tzinfo=UTC), datetime(2026, 12, 2, 3, 0, tzinfo=UTC)),
        # 12:05 Shanghai: hour 11 may still be aggregating -> [10:00, 11:00)
        (datetime(2026, 12, 2, 4, 5, tzinfo=UTC), datetime(2026, 12, 2, 2, 0, tzinfo=UTC)),
        # 00:10 Shanghai next day: window crosses the UTC date line
        (datetime(2026, 12, 1, 16, 10, tzinfo=UTC), datetime(2026, 12, 1, 15, 0, tzinfo=UTC)),
    ],
)
def test_hour_window(now, expected_start):
    start, end = hour_window(now)
    assert start == expected_start
    assert end == expected_start + timedelta(hours=1)


def _reconciler(http, settings, session_maker, **kwargs) -> UsageReconciler:
    tokens = TokenManager(http, DictSecrets({"QODER_SA_KEY": "sa-key-test"}), settings)
    mapping = MappingRepo(session_maker)
    admin = AdminClient(http, tokens, mapping, settings.qoder_api_base_url, retry_delays=(0.0,))
    return UsageReconciler(
        admin,
        LedgerRepo(session_maker),
        mapping,
        DedupRepo(session_maker),
        settings,
        **kwargs,
    )


def _exchange():
    respx.post(EXCHANGE_URL).mock(
        return_value=httpx.Response(200, json={"access_token": "sat-admin-1"})
    )


async def test_reconcile_hour_compares_ledger_to_api_and_dedups(settings, session_maker):
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("wa_1", "idn_1")
    await mapping.save_identity("wa_2", "idn_2")
    ledger = LedgerRepo(session_maker)
    await ledger.record_increment("e1", "idn_1", "s1", Decimal("0.42"), T0)
    await ledger.record_increment("e2", "idn_2", "s2", Decimal("1.00"), T0)
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange()
        route = respx.get(IDENTITY_USAGE_URL).mock(
            return_value=httpx.Response(
                200,
                json={
                    "data": [
                        {"identity_id": "idn_1", "credits": "0.42"},
                        {"identity_id": "idn_2", "credits": "9.99"},
                    ],
                    "has_more": False,
                },
            )
        )
        reconciler = _reconciler(http, settings, session_maker)
        before = REGISTRY.get_sample_value("b3_usage_reconcile_mismatches_total") or 0
        report = await reconciler.reconcile_hour(T0, T1)
        assert report is not None
        assert report["start_at"] == "2026-12-02T11:00:00"
        assert report["end_at"] == "2026-12-02T12:00:00"
        assert report["mismatches"] == 1
        assert report["identities"]["idn_1"]["match"] is True
        assert report["identities"]["idn_2"]["match"] is False
        assert report["identities"]["idn_2"]["delta"] == "-8.99"
        assert REGISTRY.get_sample_value("b3_usage_reconcile_mismatches_total") == before + 1
        params = route.calls[0].request.url.params
        assert params["start_at"] == "2026-12-02T11:00:00"
        assert params["end_at"] == "2026-12-02T12:00:00"
        assert params["limit"] == "100"
        assert set(params["identity_ids"].split(",")) == {"idn_1", "idn_2"}
        # same hour again: the dedup lease is done -> no second API call
        assert await reconciler.reconcile_hour(T0, T1) is None
        assert route.call_count == 1
        assert reconciler.last_report == report


async def test_reconcile_paginates_with_after_id(settings, session_maker):
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("wa_1", "idn_1")
    await mapping.save_identity("wa_2", "idn_2")
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange()
        route = respx.get(IDENTITY_USAGE_URL).mock(
            side_effect=[
                httpx.Response(
                    200,
                    json={
                        "data": [{"identity_id": "idn_1", "credits": "1.00"}],
                        "has_more": True,
                        "last_id": "idn_1",
                    },
                ),
                httpx.Response(
                    200,
                    json={
                        "data": [{"identity_id": "idn_2", "credits": "2.00"}],
                        "has_more": False,
                    },
                ),
            ]
        )
        reconciler = _reconciler(http, settings, session_maker)
        report = await reconciler.reconcile_hour(T0, T1)
        assert report is not None
        assert set(report["identities"]) == {"idn_1", "idn_2"}
        assert route.call_count == 2
        assert route.calls[1].request.url.params["after_id"] == "idn_1"


async def test_failed_hour_releases_lease_and_retries(settings, session_maker):
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("wa_1", "idn_1")
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange()
        route = respx.get(IDENTITY_USAGE_URL).mock(
            side_effect=[
                httpx.Response(500),
                httpx.Response(500),  # retry_delays=(0.0,) -> AdminError
                httpx.Response(
                    200, json={"data": [{"identity_id": "idn_1", "credits": "0"}]}
                ),
            ]
        )
        reconciler = _reconciler(http, settings, session_maker)
        with pytest.raises(AdminError):
            await reconciler.reconcile_hour(T0, T1)
        # lease released: the next tick reconciles the SAME hour successfully
        report = await reconciler.reconcile_hour(T0, T1)
        assert report is not None and report["mismatches"] == 0
        assert route.call_count == 3


async def test_template_usage_included_when_configured(settings, session_maker):
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("wa_1", "idn_1")
    settings = settings.model_copy(
        update={"qoder_environment_id": "env_1", "qoder_model": "ultimate"}
    )
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange()
        respx.get(IDENTITY_USAGE_URL).mock(return_value=httpx.Response(200, json={"data": []}))
        respx.post(f"{BASE}/templates").mock(
            return_value=httpx.Response(200, json={"id": "tmpl_1"})
        )
        route = respx.get(TEMPLATE_USAGE_URL).mock(
            return_value=httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "template_id": "tmpl_1",
                            "active_identities": 1,
                            "session_count": 2,
                            "active_seconds": 90,
                            "credits": "0.42",
                        }
                    ]
                },
            )
        )
        reconciler = _reconciler(http, settings, session_maker)
        report = await reconciler.reconcile_hour(T0, T1)
        assert report is not None
        assert report["templates"][0]["template_id"] == "tmpl_1"
        assert route.calls[0].request.url.params["template_ids"] == "tmpl_1"


async def test_template_id_resolved_once_across_hours(settings, session_maker):
    """No hourly POST /templates round-trip: the id is cached after hour one."""
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("wa_1", "idn_1")
    settings = settings.model_copy(
        update={"qoder_environment_id": "env_1", "qoder_model": "ultimate"}
    )
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange()
        respx.get(IDENTITY_USAGE_URL).mock(return_value=httpx.Response(200, json={"data": []}))
        ensure = respx.post(f"{BASE}/templates").mock(
            return_value=httpx.Response(200, json={"id": "tmpl_1"})
        )
        usage = respx.get(TEMPLATE_USAGE_URL).mock(
            return_value=httpx.Response(200, json={"data": []})
        )
        reconciler = _reconciler(http, settings, session_maker)
        assert await reconciler.reconcile_hour(T0, T1) is not None
        assert await reconciler.reconcile_hour(T1, T1 + timedelta(hours=1)) is not None
        assert ensure.call_count == 1  # resolved once, cached for later hours
        assert usage.call_count == 2
        assert usage.calls[1].request.url.params["template_ids"] == "tmpl_1"


async def test_run_exits_immediately_when_stopped(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        reconciler = _reconciler(http, settings, session_maker)
        stop = asyncio.Event()
        stop.set()
        await asyncio.wait_for(reconciler.run(stop), timeout=1)