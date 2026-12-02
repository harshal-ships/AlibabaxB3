from typing import Protocol, runtime_checkable


class SecretNotFoundError(KeyError):
    """Raised when a requested secret does not exist in the backend."""


@runtime_checkable
class SecretsProvider(Protocol):
    async def get(self, name: str) -> str:
        """Return the secret value for `name`; raise SecretNotFoundError if absent."""
        ...