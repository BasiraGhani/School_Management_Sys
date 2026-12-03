"""Per-request values that code far from the router needs (the audit log's IP address).

Set by RequestContextMiddleware. Context variables follow the request into FastAPI's
threadpool, so synchronous services see them too. Outside a request (CLI, tests calling
services directly) they are None.
"""

from contextvars import ContextVar

client_ip: ContextVar[str | None] = ContextVar("client_ip", default=None)
