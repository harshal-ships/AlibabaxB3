import hmac

from fastapi import Header, HTTPException

from b3_backend.config import get_settings


def _authorized(authorization: str) -> bool:
    expected = get_settings().admin_api_token.get_secret_value()
    scheme, _, token = authorization.partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(
        token.encode("utf-8"), expected.encode("utf-8")
    )


async def require_bearer(authorization: str = Header(default="")) -> None:
    """Locked fix #4: explicit Bearer auth on /admin/* route dependencies.

    Constant-time compare; no default token (Settings rejects missing/short).
    """
    if not _authorized(authorization):
        raise HTTPException(status_code=401, detail="unauthorized")