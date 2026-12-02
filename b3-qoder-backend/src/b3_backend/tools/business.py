"""Internal B3 business API client, caller-scoped (M3).

ASSUMPTION (contract lane must confirm): /orders/{id} and /kb/search are
placeholder paths for the real internal APIs. Caller scoping is enforced
HERE regardless of server behavior: the caller's external_id is always sent,
and an order owned by a different customer is rejected locally.
"""

import httpx


class BusinessError(RuntimeError):
    """Business API failure (surfaced to the agent as a tool error result)."""


class PermissionDeniedError(BusinessError):
    """Caller is not allowed to access the requested resource."""


class BusinessClient:
    def __init__(
        self, http: httpx.AsyncClient, base_url: str, *, token: str | None = None
    ) -> None:
        self._http = http
        self._base = base_url.rstrip("/")
        self._token = token

    def _headers(self) -> dict[str, str]:
        if self._token is not None:
            return {"Authorization": f"Bearer {self._token}"}
        return {}

    async def lookup_order(self, external_id: str, order_id: str) -> dict:
        resp = await self._http.get(
            f"{self._base}/orders/{order_id}",
            params={"customer_id": external_id},
            headers=self._headers(),
        )
        if resp.status_code == 403:
            raise PermissionDeniedError("order access denied for this customer")
        if resp.status_code == 404:
            raise BusinessError("order_not_found")
        if resp.status_code != 200:
            raise BusinessError(f"lookup_order failed: HTTP {resp.status_code}")
        body = resp.json()
        owner = body.get("customer_id")
        if owner is not None and owner != external_id:
            # Never leak another customer's order through the agent.
            raise PermissionDeniedError("order belongs to another customer")
        return body

    async def search_kb(self, external_id: str, query: str) -> dict:
        resp = await self._http.post(
            f"{self._base}/kb/search",
            json={"query": query, "customer_id": external_id},
            headers=self._headers(),
        )
        if resp.status_code == 403:
            raise PermissionDeniedError("KB access denied for this customer")
        if resp.status_code != 200:
            raise BusinessError(f"search_kb failed: HTTP {resp.status_code}")
        return resp.json()