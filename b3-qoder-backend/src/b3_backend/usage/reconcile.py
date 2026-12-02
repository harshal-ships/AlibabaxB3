"""Hourly windowed usage reconciliation against the Forward usage API (M5).

Verified contracts (§08 + official usage docs):
- GET /usage/identities and /usage/templates take whole-hour windows in
  Asia/Shanghai (YYYY-MM-DDTHH:00:00, [start, end), <= 744 hours), admin SAT.
- Hour H is aggregated after minute 05 of H+1 and queryable once complete;
  this job ticks at minute 10 and reconciles the last completed hour.
- The ledger (span.model_request_end increments, deduped by event ID) is
  totalled by Identity over the same window and compared with the API row;
  credits are kept to 2 decimal places (server floors, ledger rounds -> a
  1-cent tolerance). session_usage snapshots are a cumulative cross-check.

Crash safety: each hour is a dedup lease (kind="usage_hour", key=hour start
in Shanghai). A failed hour releases its lease and is retried on the next
tick; up to catchup_hours are replayed after downtime, oldest first.
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from b3_backend.admin.client import AdminClient
from b3_backend.config import Settings
from b3_backend.obs.metrics import RECONCILE_MISMATCHES, RECONCILE_RUNS
from b3_backend.store.repos import DedupRepo, LedgerRepo, MappingRepo

logger = logging.getLogger(__name__)

SHANGHAI = ZoneInfo("Asia/Shanghai")
_HOUR = timedelta(hours=1)
_TICK_MINUTE = 10  # safely past the :05 aggregation start of the prior hour


def hour_window(now: datetime) -> tuple[datetime, datetime]:
    """Latest safely-aggregated whole hour [start, end), as UTC instants."""
    local = now.astimezone(SHANGHAI)
    end = local.replace(minute=0, second=0, microsecond=0)
    if local.minute < _TICK_MINUTE:
        end -= _HOUR  # the prior hour may still be aggregating
    return (end - _HOUR).astimezone(UTC), end.astimezone(UTC)


def _fmt(moment: datetime) -> str:
    return moment.astimezone(SHANGHAI).strftime("%Y-%m-%dT%H:00:00")


class UsageReconciler:
    def __init__(
        self,
        admin: AdminClient,
        ledger: LedgerRepo,
        mapping: MappingRepo,
        dedup: DedupRepo,
        settings: Settings,
        *,
        catchup_hours: int = 24,
        tolerance: Decimal = Decimal("0.01"),
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._admin = admin
        self._ledger = ledger
        self._mapping = mapping
        self._dedup = dedup
        self._settings = settings
        self._catchup_hours = catchup_hours
        self._tolerance = tolerance
        self._clock = clock
        self._template_id: str | None = None  # resolved once, not every hour
        self.last_report: dict | None = None

    async def reconcile_hour(self, start: datetime, end: datetime) -> dict | None:
        """One window; None = already reconciled (or in flight elsewhere)."""
        key = _fmt(start)
        if not await self._dedup.claim("usage_hour", key):
            return None
        try:
            report = await self._compare(start, end)
        except Exception:
            await self._dedup.release("usage_hour", key)
            raise
        await self._dedup.mark_done("usage_hour", key)
        self.last_report = report
        return report

    async def _compare(self, start: datetime, end: datetime) -> dict:
        start_at, end_at = _fmt(start), _fmt(end)
        identity_ids = await self._mapping.all_identity_ids()
        rows = (
            await self._admin.list_identity_usage(start_at, end_at, identity_ids=identity_ids)
            if identity_ids
            else []
        )
        server = {row["identity_id"]: Decimal(str(row.get("credits", 0))) for row in rows}
        local = await self._ledger.window_totals(start, end)
        identities: dict[str, dict] = {}
        mismatches = 0
        for identity_id in sorted(set(server) | set(local)):
            server_credits = server.get(identity_id, Decimal(0))
            ledger_credits = local.get(identity_id, Decimal(0))
            delta = ledger_credits - server_credits
            match = abs(delta) <= self._tolerance
            if not match:
                mismatches += 1
                RECONCILE_MISMATCHES.inc()
                logger.warning(
                    "usage mismatch %s in [%s, %s): ledger=%s api=%s",
                    identity_id,
                    start_at,
                    end_at,
                    ledger_credits,
                    server_credits,
                )
            identities[identity_id] = {
                "server_credits": str(server_credits),
                "ledger_credits": str(ledger_credits),
                "delta": str(delta),
                "match": match,
            }
        templates: list[dict] = []
        if self._settings.qoder_environment_id and self._settings.qoder_model:
            if self._template_id is None:
                self._template_id = await self._admin.ensure_template(
                    name=self._settings.qoder_template_name,
                    model=self._settings.qoder_model,
                    environment_id=self._settings.qoder_environment_id,
                )
            templates = await self._admin.list_template_usage(
                start_at, end_at, template_ids=[self._template_id]
            )
        snapshots = await self._ledger.session_totals_by_identity()
        report = {
            "start_at": start_at,
            "end_at": end_at,
            "identities": identities,
            "mismatches": mismatches,
            "templates": templates,
            "session_totals": {key: str(value) for key, value in snapshots.items()},
        }
        RECONCILE_RUNS.labels("ok").inc()
        logger.info(
            "usage reconciliation [%s, %s): %d identities, %d mismatches",
            start_at,
            end_at,
            len(identities),
            mismatches,
        )
        return report

    async def run(self, stop: asyncio.Event) -> None:
        """Tick at minute 10 (Shanghai); catch up missed hours after downtime."""
        while not stop.is_set():
            now = self._clock() if self._clock is not None else datetime.now(UTC)
            _, end = hour_window(now)
            for offset in range(self._catchup_hours, 0, -1):
                if stop.is_set():
                    return
                start = end - offset * _HOUR
                try:
                    await self.reconcile_hour(start, start + _HOUR)
                except Exception as exc:  # noqa: BLE001 - job boundary: retry next tick
                    RECONCILE_RUNS.labels("error").inc()
                    logger.warning("usage reconciliation for %s failed: %s", _fmt(start), exc)
            local = now.astimezone(SHANGHAI)
            next_tick = local.replace(minute=_TICK_MINUTE, second=0, microsecond=0)
            if next_tick <= local:
                next_tick += _HOUR
            delay = (next_tick - local).total_seconds()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=delay)