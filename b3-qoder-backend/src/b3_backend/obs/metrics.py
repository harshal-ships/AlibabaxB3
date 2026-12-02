"""Prometheus metrics on a DEDICATED registry (M5).

A custom CollectorRegistry keeps /metrics deterministic in tests (no default
registry cross-talk) and exposes only this service's series.
"""

from prometheus_client import CollectorRegistry, Counter, Histogram

REGISTRY = CollectorRegistry()

HTTP_REQUESTS = Counter(
    "b3_http_requests_total",
    "HTTP requests by method, route template and status",
    ["method", "path", "status"],
    registry=REGISTRY,
)
HTTP_LATENCY = Histogram(
    "b3_http_request_duration_seconds",
    "HTTP request latency by method and route template",
    ["method", "path"],
    registry=REGISTRY,
)
TURNS = Counter(
    "b3_turns_total",
    "WhatsApp turns by outcome (success/timeout/error)",
    ["outcome"],
    registry=REGISTRY,
)
TURN_LATENCY = Histogram(
    "b3_turn_duration_seconds",
    "Inbound message to agent reply latency",
    registry=REGISTRY,
)
VOICE_CALLS = Counter(
    "b3_voice_calls_total",
    "TELCO voice calls by outcome (completed/error)",
    ["outcome"],
    registry=REGISTRY,
)
RECONCILE_RUNS = Counter(
    "b3_usage_reconcile_runs_total",
    "Hourly usage reconciliation runs by outcome (ok/error)",
    ["outcome"],
    registry=REGISTRY,
)
RECONCILE_MISMATCHES = Counter(
    "b3_usage_reconcile_mismatches_total",
    "Identity credit mismatches between the ledger and the usage API",
    registry=REGISTRY,
)