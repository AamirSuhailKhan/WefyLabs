"""Compatibility shim; authenticated services own durable idempotency.

Pre-authentication response replay can bypass revocation and tenant authority.
Process-local caching also cannot deduplicate transactions across API workers.
Imports, action authorizations and booking intents enforce their own scoped
idempotency inside the authenticated operation and database transaction.
"""
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

class IdempotencyMiddleware(BaseHTTPMiddleware):
    """
    Retained for import compatibility. Always run current route authorization.
    Never retain bodies, tokens, cookies or responses across requests.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        return await call_next(request)
