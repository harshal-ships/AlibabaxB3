"""Forward admin client: template + identity bootstrap (Administrator SAT).

Verified: POST /templates (200/201, name unique -> 409), POST /identities
(200/201, duplicate external_id -> 409), retry 429/5xx/TransportError
1->2->4s x3 with the SAME Idempotency-Key, 401 -> invalidate admin SAT ->
retry once.

ASSUMPTION (not in verified docs, contract lane must confirm): 409 resolution
uses GET /templates and GET /identities?external_id=... list lookups.
"""

import asyncio
from typing import Any

import httpx

from b3_backend.store.repos import MappingRepo
from b3_backend.tokens.manager import TokenManager


class AdminError(RuntimeError):
    """Admin operation failed after bounded retries."""


def _extract_items(body: Any) -> list[dict]:
    if isinstance(body, list):
        return [item for item in body if isinstance(item, dict)]
    if isinstance(body, dict):
        data = body.get("data")
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
    return []


class AdminClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        tokens: TokenManager,
        mapping: MappingRepo,
        base_url: str,
        *,
        retry_delays: tuple[float, ...] = (1.0, 2.0, 4.0),
    ) -> None:
        self._http = http
        self._tokens = tokens
        self._mapping = mapping
        self._base = base_url.rstrip("/") + "/api/v1/forward"
        self._retry_delays = retry_delays

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict | None = None,
        params: dict | None = None,
        idempotency_key: str | None = None,
    ) -> httpx.Response:
        url = self._base + path
        headers = {"Authorization": f"Bearer {await self._tokens.admin_sat()}"}
        if idempotency_key is not None:
            headers["Idempotency-Key"] = idempotency_key
        refreshed = False
        attempt = 0
        while True:
            try:
                resp = await self._http.request(
                    method, url, headers=headers, json=json, params=params
                )
            except httpx.TransportError as exc:
                # Transient connect/reset/timeout: same backoff + same key.
                if attempt >= len(self._retry_delays):
                    raise AdminError(f"{method} {path} transport failure: {exc}") from exc
                await asyncio.sleep(self._retry_delays[attempt])
                attempt += 1
                continue
            if resp.status_code == 401 and not refreshed:
                refreshed = True
                self._tokens.invalidate()
                headers["Authorization"] = f"Bearer {await self._tokens.admin_sat()}"
                continue
            if (resp.status_code == 429 or resp.status_code >= 500) and attempt < len(
                self._retry_delays
            ):
                await asyncio.sleep(self._retry_delays[attempt])
                attempt += 1
                continue
            return resp

    async def ensure_template(
        self, *, name: str, model: str, environment_id: str, **extra: Any
    ) -> str:
        """POST /templates; on 409 (name exists) resolve to the existing template."""
        resp = await self._request(
            "POST",
            "/templates",
            json={"name": name, "model": model, "environment_id": environment_id, **extra},
            idempotency_key=f"tmpl-{name}",
        )
        if resp.status_code in (200, 201):
            return resp.json()["id"]
        if resp.status_code == 409:
            listing = await self._request("GET", "/templates")
            if listing.status_code == 200:
                for item in _extract_items(listing.json()):
                    if item.get("name") == name and item.get("id"):
                        return item["id"]
        raise AdminError(f"ensure_template({name}) failed: HTTP {resp.status_code}")

    async def ensure_identity(
        self,
        external_id: str,
        *,
        name: str | None = None,
        metadata: dict | None = None,
    ) -> str:
        """Local mapping first; POST /identities; 409 -> look up existing record."""
        cached = await self._mapping.get_identity_id(external_id)
        if cached is not None:
            return cached
        body: dict[str, Any] = {"external_id": external_id}
        if name is not None:
            body["name"] = name
        if metadata is not None:
            body["metadata"] = metadata
        resp = await self._request(
            "POST", "/identities", json=body, idempotency_key=f"idn-{external_id}"
        )
        if resp.status_code in (200, 201):
            identity_id = resp.json()["id"]
        elif resp.status_code == 409:
            identity_id = await self._find_identity_by_external_id(external_id)
            if identity_id is None:
                raise AdminError(
                    f"identity conflict for {external_id} but lookup found no record"
                )
        else:
            raise AdminError(f"ensure_identity({external_id}) failed: HTTP {resp.status_code}")
        await self._mapping.save_identity(external_id, identity_id)
        return identity_id

    async def _find_identity_by_external_id(self, external_id: str) -> str | None:
        resp = await self._request("GET", "/identities", params={"external_id": external_id})
        if resp.status_code != 200:
            return None
        for item in _extract_items(resp.json()):
            if item.get("external_id") == external_id and item.get("id"):
                return item["id"]
        return None

    # -- Identity lifecycle (M5, verified against official Forward docs) ------
    # No Idempotency-Key on these: a fixed key would replay a stale response
    # across enable->disable cycles; the operations are naturally idempotent.

    async def _identity_op(self, identity_id: str, op: str) -> dict:
        resp = await self._request("POST", f"/identities/{identity_id}/{op}")
        if resp.status_code != 200:
            raise AdminError(f"{op}_identity({identity_id}) failed: HTTP {resp.status_code}")
        return resp.json()

    async def disable_identity(self, identity_id: str) -> dict:
        """POST /identities/{id}/disable -> {id, enabled: false}. New executions
        return 409 identity_disabled; accepted executions complete normally."""
        return await self._identity_op(identity_id, "disable")

    async def enable_identity(self, identity_id: str) -> dict:
        """POST /identities/{id}/enable -> {id, enabled: true}."""
        return await self._identity_op(identity_id, "enable")

    async def clear_identity(self, identity_id: str, *, reason: str | None = None) -> dict:
        """POST /identities/{id}/clear: Configs/Sessions/Vaults archived, files
        deleted; the Identity itself remains and can create new sessions."""
        resp = await self._request(
            "POST",
            f"/identities/{identity_id}/clear",
            json={"reason": reason} if reason is not None else None,
        )
        if resp.status_code != 200:
            raise AdminError(f"clear_identity({identity_id}) failed: HTTP {resp.status_code}")
        return resp.json()

    async def delete_identity(self, identity_id: str) -> dict:
        """DELETE /identities/{id} -> {id, deleted: true}. No new sessions;
        historical sessions, events and audit records remain."""
        resp = await self._request("DELETE", f"/identities/{identity_id}")
        if resp.status_code != 200:
            raise AdminError(f"delete_identity({identity_id}) failed: HTTP {resp.status_code}")
        return resp.json()

    async def upsert_identity_config(
        self,
        identity_id: str,
        template_id: str,
        identity_config: dict,
        *,
        name: str | None = None,
        metadata: dict | None = None,
    ) -> dict:
        """POST /identities/{id}/templates/{tid}/config (201 create / 200 update).
        Omitted fields keep their value; null restores Template inheritance.
        No fixed Idempotency-Key: successive updates carry different bodies."""
        body: dict[str, Any] = {"identity_config": identity_config}
        if name is not None:
            body["name"] = name
        if metadata is not None:
            body["metadata"] = metadata
        resp = await self._request(
            "POST", f"/identities/{identity_id}/templates/{template_id}/config", json=body
        )
        if resp.status_code not in (200, 201):
            raise AdminError(f"upsert_identity_config({identity_id}) failed: HTTP {resp.status_code}")
        return resp.json()

    # -- Usage (M5, verified: whole-hour Asia/Shanghai windows, admin SAT) ----

    async def _usage_pages(
        self,
        path: str,
        start_at: str,
        end_at: str,
        *,
        identity_ids: list[str] | None = None,
        template_ids: list[str] | None = None,
    ) -> list[dict]:
        # start_at/end_at: YYYY-MM-DDTHH:00:00 Beijing time, [start, end),
        # <= 744h. Filters are comma-separated (never JSON arrays). Pages:
        # limit<=100, after_id = previous last_id while has_more.
        params: dict[str, Any] = {"start_at": start_at, "end_at": end_at, "limit": 100}
        if identity_ids:
            params["identity_ids"] = ",".join(identity_ids)
        if template_ids:
            params["template_ids"] = ",".join(template_ids)
        rows: list[dict] = []
        while True:
            resp = await self._request("GET", path, params=params)
            if resp.status_code != 200:
                raise AdminError(f"GET {path} failed: HTTP {resp.status_code}")
            body = resp.json()
            rows.extend(_extract_items(body))
            if not body.get("has_more") or not body.get("last_id"):
                return rows
            params["after_id"] = body["last_id"]

    async def list_identity_usage(
        self,
        start_at: str,
        end_at: str,
        *,
        identity_ids: list[str] | None = None,
        template_ids: list[str] | None = None,
    ) -> list[dict]:
        """GET /usage/identities: identity_id, session_count, active_seconds,
        credits (floored to 2 decimals server-side)."""
        return await self._usage_pages(
            "/usage/identities", start_at, end_at, identity_ids=identity_ids, template_ids=template_ids
        )

    async def list_template_usage(
        self,
        start_at: str,
        end_at: str,
        *,
        identity_ids: list[str] | None = None,
        template_ids: list[str] | None = None,
    ) -> list[dict]:
        """GET /usage/templates: adds active_identities per Template row."""
        return await self._usage_pages(
            "/usage/templates", start_at, end_at, identity_ids=identity_ids, template_ids=template_ids
        )

    async def identity_stats(self) -> dict:
        """GET /identities/stats: account-level current values (§08)."""
        resp = await self._request("GET", "/identities/stats")
        if resp.status_code != 200:
            raise AdminError(f"identity_stats failed: HTTP {resp.status_code}")
        return resp.json()