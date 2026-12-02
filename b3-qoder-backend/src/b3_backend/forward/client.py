"""Qoder Forward REST + SSE client (httpx + httpx-sse; no qca-sdk).

Verified contracts (architecture guide §06/§07/§12):
- POST /sessions from template_id + identity_id (+ optional budget).
- POST /sessions/{id}/events submits {"events": [{type, ...}]}; 200 -> data[].id
  (the first id is used as Last-Event-ID).
- GET /sessions/{id}/events/stream with Last-Event-ID; event_deltas[]=agent.message
  subscribes to reply text deltas.
- GET /sessions/{id}/events is the gap-fill history endpoint (cursor pages:
  limit<=100, after_id=last_id while has_more; official list-events docs).
- Retries: 429/5xx AND httpx.TransportError with 1->2->4s backoff, max 3,
  SAME Idempotency-Key.
- Request bodies are capped at 4 MB (§05); larger content goes via /files.
- 401: invalidate the Identity SAT, re-fetch, retry ONCE (same key).
- 409 while processing: SessionBusyError -> caller keeps 1 serial queue per
  session and sends after session.status_idle.
- 409 identity_disabled / 400 budget exceeded: terminal for the turn.
- The SSE stream request carries its OWN read timeout: the shared client's
  default (5s) fires whenever the agent is silent for a few seconds, which
  tore the stream down mid-turn (live: ReadTimeout after 27s and 6s).
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import httpx
from httpx_sse import EventSource, aconnect_sse

from b3_backend.forward.events import Event

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 500 * 1024 * 1024  # §10 hard upload limit (500 MiB)
MAX_REQUEST_BYTES = 4 * 1024 * 1024  # §05 request body cap (4 MB)
DEFAULT_SSE_READ_TIMEOUT = 120.0  # seconds of stream silence before reconnect


class ForwardError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, code: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class SessionBusyError(ForwardError):
    """409: session is processing a turn; queue and retry after status_idle."""


class IdentityDisabledError(ForwardError):
    """409 identity_disabled: terminal for this turn; surface, do not retry."""


class BudgetExceededError(ForwardError):
    """400: session Credits budget reached; raise budget via POST /sessions/{id}."""


def _error_code(resp: httpx.Response) -> str | None:
    try:
        body = resp.json()
    except ValueError:
        return None
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and isinstance(error.get("code"), str):
            return error["code"]
        if isinstance(body.get("code"), str):
            return body["code"]
    return None


def _parse_event(item: dict, session_id: str) -> Event:
    return Event(
        id=item["id"],
        type=item.get("type", ""),
        session_id=item.get("session_id", session_id),
        processed_at=item.get("processed_at", ""),
        data=item,
    )


class ForwardClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        token_provider: Callable[[str], Awaitable[str]],
        base_url: str,
        *,
        on_auth_error: Callable[[str], None] | None = None,
        retry_delays: tuple[float, ...] = (1.0, 2.0, 4.0),
        sse_read_timeout: float = DEFAULT_SSE_READ_TIMEOUT,
    ) -> None:
        self._http = http
        self._token_provider = token_provider
        self._base = base_url.rstrip("/") + "/api/v1/forward"
        self._on_auth_error = on_auth_error
        self._retry_delays = retry_delays
        self._sse_read_timeout = sse_read_timeout

    def refresh_auth(self, identity_id: str) -> None:
        """Drop the cached Identity SAT so the next request re-issues it."""
        if self._on_auth_error is not None:
            self._on_auth_error(identity_id)

    async def _request(
        self,
        method: str,
        path: str,
        identity_id: str,
        *,
        json: dict | None = None,
        params: dict | None = None,
        idempotency_key: str | None = None,
        files: dict | None = None,
        form: dict | None = None,
    ) -> httpx.Response:
        url = self._base + path
        headers = {"Authorization": f"Bearer {await self._token_provider(identity_id)}"}
        if idempotency_key is not None:
            headers["Idempotency-Key"] = idempotency_key
        refreshed = False
        attempt = 0
        while True:
            try:
                resp = await self._http.request(
                    method, url, headers=headers, json=json, params=params, files=files, data=form
                )
            except httpx.TransportError as exc:
                # Connect/reset/timeout blips are transient: same backoff budget
                # and SAME Idempotency-Key, so a replayed POST stays deduped.
                if attempt >= len(self._retry_delays):
                    raise ForwardError(f"{method} {path} transport failure: {exc}") from exc
                await asyncio.sleep(self._retry_delays[attempt])
                attempt += 1
                continue
            if resp.status_code == 401 and not refreshed:
                refreshed = True
                self.refresh_auth(identity_id)
                headers["Authorization"] = f"Bearer {await self._token_provider(identity_id)}"
                continue
            if (resp.status_code == 429 or resp.status_code >= 500) and attempt < len(
                self._retry_delays
            ):
                await asyncio.sleep(self._retry_delays[attempt])
                attempt += 1
                continue
            return resp

    def _error(self, resp: httpx.Response, context: str) -> ForwardError:
        code = _error_code(resp)
        message = f"{context} failed: HTTP {resp.status_code} ({code})"
        if resp.status_code == 409 and code == "identity_disabled":
            return IdentityDisabledError(message, status_code=409, code=code)
        if resp.status_code == 409:
            return SessionBusyError(message, status_code=409, code=code)
        if resp.status_code == 400 and code is not None and "budget" in code:
            return BudgetExceededError(message, status_code=400, code=code)
        return ForwardError(message, status_code=resp.status_code, code=code)

    async def create_session(
        self,
        identity_id: str,
        template_id: str,
        *,
        budget: int | None = None,
        file_ids: list[str] | None = None,
        idempotency_key: str,
    ) -> str:
        body: dict[str, Any] = {"template_id": template_id, "identity_id": identity_id}
        if budget is not None:
            body["budget"] = budget
        if file_ids:
            # §10 Session binding: resources array, mounted at /data/workspace/<name>.
            # ASSUMPTION (contract lane): POST /sessions accepts resources like Managed.
            body["resources"] = [{"type": "file", "file_id": fid} for fid in file_ids]
        resp = await self._request(
            "POST", "/sessions", identity_id, json=body, idempotency_key=idempotency_key
        )
        if resp.status_code in (200, 201):
            return resp.json()["id"]
        raise self._error(resp, "create_session")

    async def upload_file(
        self,
        identity_id: str,
        content: bytes,
        filename: str,
        *,
        content_type: str = "application/octet-stream",
        idempotency_key: str | None = None,
    ) -> str:
        """§10: POST /files multipart upload (up to 500 MiB) -> file_… id.

        Bind the returned id via create_session(file_ids=...), the Template
        files map, or identity_config.files.
        """
        if len(content) > MAX_UPLOAD_BYTES:
            raise ForwardError("file exceeds the 500 MiB upload limit")
        resp = await self._request(
            "POST",
            "/files",
            identity_id,
            files={"file": (filename, content, content_type)},
            form={"name": filename},
            idempotency_key=idempotency_key,
        )
        if resp.status_code in (200, 201):
            return resp.json()["id"]
        raise self._error(resp, "upload_file")

    async def create_realtime_conversation(
        self,
        identity_id: str,
        template_id: str,
        *,
        voice: str | None = None,
        idempotency_key: str,
    ) -> str:
        """§11 (Beta): POST /realtime/conversations -> conv_… (status ready).

        Same Template + Identity as the messaging channel; one conversation
        per call. The WebSocket leg lives in forward/realtime.py.
        """
        body: dict[str, Any] = {"identity_id": identity_id, "template_id": template_id}
        if voice is not None:
            body["config"] = {"audio": {"output": {"voice": voice}}}
        resp = await self._request(
            "POST",
            "/realtime/conversations",
            identity_id,
            json=body,
            idempotency_key=idempotency_key,
        )
        if resp.status_code in (200, 201):
            return resp.json()["id"]
        raise self._error(resp, "create_realtime_conversation")

    async def submit_event(
        self,
        identity_id: str,
        session_id: str,
        event_type: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str,
    ) -> list[str]:
        """POST /sessions/{id}/events; returns the created event ids (data[].id).

        The first id seeds Last-Event-ID for the turn's stream (§05 step 6).
        """
        body = {"events": [{"type": event_type, **payload}]}
        if len(json.dumps(body).encode("utf-8")) > MAX_REQUEST_BYTES:
            raise ForwardError("event body exceeds the 4 MB request cap; upload via /files")
        resp = await self._request(
            "POST",
            f"/sessions/{session_id}/events",
            identity_id,
            json=body,
            idempotency_key=idempotency_key,
        )
        if resp.status_code == 200:
            data = resp.json().get("data", [])
            return [item["id"] for item in data if isinstance(item, dict) and item.get("id")]
        raise self._error(resp, f"submit_event({event_type})")

    async def list_events(
        self, identity_id: str, session_id: str, *, after_id: str | None = None
    ) -> list[Event]:
        """Event history for SSE gap recovery: ALL pages after the cursor.

        Verified (official list-events docs): limit<=100 (default 20),
        after_id cursor, has_more + last_id drive pagination.
        """
        params: dict[str, Any] = {"limit": 100}
        if after_id is not None:
            params["after_id"] = after_id
        events: list[Event] = []
        while True:
            resp = await self._request(
                "GET", f"/sessions/{session_id}/events", identity_id, params=params
            )
            if resp.status_code != 200:
                raise self._error(resp, "list_events")
            body = resp.json()
            items = body.get("data", []) if isinstance(body, dict) else body
            events.extend(
                _parse_event(item, session_id) for item in items if isinstance(item, dict)
            )
            if not isinstance(body, dict) or not body.get("has_more") or not body.get("last_id"):
                return events
            params["after_id"] = body["last_id"]

    @asynccontextmanager
    async def stream(
        self, identity_id: str, session_id: str, *, last_event_id: str | None = None
    ) -> AsyncIterator[EventSource]:
        headers = {"Authorization": f"Bearer {await self._token_provider(identity_id)}"}
        if last_event_id is not None:
            headers["Last-Event-ID"] = last_event_id
        async with aconnect_sse(
            self._http,
            "GET",
            f"{self._base}/sessions/{session_id}/events/stream",
            headers=headers,
            params={"event_deltas[]": "agent.message"},
            # Only READ is relaxed; connect/write/pool keep the client's 5s.
            timeout=httpx.Timeout(5.0, read=self._sse_read_timeout),
        ) as source:
            yield source