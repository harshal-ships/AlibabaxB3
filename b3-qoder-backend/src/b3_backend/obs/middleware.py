"""ASGI middleware: request correlation + HTTP metrics (M5).

Binds request_id (echoed as X-Request-ID), method and path into structlog
contextvars for the lifetime of the request; downstream handlers add
external_id/session_id/call_id. Metrics use the ROUTE TEMPLATE as the path
label (low cardinality); unmatched paths collapse to "<unmatched>".
"""

import time
from uuid import uuid4

import structlog
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from b3_backend.obs.metrics import HTTP_LATENCY, HTTP_REQUESTS


class ObservabilityMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        request_id = Headers(scope=scope).get("x-request-id") or uuid4().hex
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=request_id, method=scope["method"], path=scope["path"]
        )
        start = time.perf_counter()
        status = 500  # if the app raises before a response starts

        async def send_wrapper(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self._app(scope, receive, send_wrapper)
        finally:
            route = scope.get("route")
            path = getattr(route, "path", "<unmatched>")
            HTTP_REQUESTS.labels(scope["method"], path, str(status)).inc()
            HTTP_LATENCY.labels(scope["method"], path).observe(time.perf_counter() - start)
            structlog.contextvars.unbind_contextvars("request_id", "method", "path")