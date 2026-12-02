"""Forward admin client: template + identity bootstrap (Administrator SAT).

Verified: POST /templates (200, name unique -> 409), POST /identities
(201, duplicate external_id -> 409), retry 429/5xx 1->2->4s x3 with the SAME
Idempotency-Key, 401 -> invalidate admin SAT -> retry once.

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
            resp = await self._http.request(method, url, headers=headers, json=json, params=params)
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
        if resp.status_code == 200:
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
        if resp.status_code == 201:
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