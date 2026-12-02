import os

from b3_backend.secrets.base import SecretNotFoundError


class EnvSecretsProvider:
    """Local-dev SecretsProvider: explicit overrides first, then os.environ.

    Overrides carry values resolved by Settings from .env (pydantic-settings
    does not export them into the process environment).
    """

    def __init__(self, overrides: dict[str, str] | None = None) -> None:
        self._overrides = overrides or {}

    async def get(self, name: str) -> str:
        value = self._overrides.get(name) or os.environ.get(name)
        if value is None or not value.strip():
            raise SecretNotFoundError(name)
        return value