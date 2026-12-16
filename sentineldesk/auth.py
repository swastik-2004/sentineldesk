"""One shared, caching Azure credential for the whole app.

Which identity: in Azure the app uses its managed identity (Azure gives the
container an identity with no password; we grant it roles). On a laptop it uses
your `az login`. We pick one explicitly instead of DefaultAzureCredential, which
tries several in turn and could quietly use an identity we never gave roles to.

AzureCliCredential gets a token by running the Azure CLI, and it does NOT cache:
every call starts `az` again, which takes seconds on Windows. Azure SDK clients
cache tokens themselves, but only inside one client object, and we create
short-lived clients. So we wrap the credential with a small cache: each token
is fetched once and reused until 5 minutes before it expires.
"""
import asyncio
import logging
import time
from functools import lru_cache

from azure.core.credentials import AccessToken
from azure.identity.aio import AzureCliCredential, ManagedIdentityCredential

from sentineldesk import config

log = logging.getLogger(__name__)

REFRESH_MARGIN_SECONDS = 300  # get a new token when less than 5 minutes are left


class CachedCredential:
    """Wraps an async credential and reuses tokens per scope."""

    def __init__(self, inner) -> None:
        self._inner = inner
        self._tokens: dict[tuple[str, ...], AccessToken] = {}
        self._lock = asyncio.Lock()

    def _fresh(self, scopes: tuple[str, ...]) -> AccessToken | None:
        token = self._tokens.get(scopes)
        if token and token.expires_on - time.time() > REFRESH_MARGIN_SECONDS:
            return token
        return None

    async def get_token(self, *scopes: str, **kwargs) -> AccessToken:
        token = self._fresh(scopes)
        if token:
            return token
        async with self._lock:  # if several calls need a token at once, only one runs `az`
            token = self._fresh(scopes)
            if token is None:
                started = time.perf_counter()
                token = await self._inner.get_token(*scopes, **kwargs)
                # Logged because a slow first request is usually a slow token fetch.
                log.info("new token for %s in %.1f s", scopes[0], time.perf_counter() - started)
                self._tokens[scopes] = token
            return token

    async def close(self) -> None:
        await self._inner.close()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args) -> None:
        pass  # shared for the whole run; don't close when one client finishes


@lru_cache(maxsize=1)
def get_credential() -> CachedCredential:
    if config.USE_MANAGED_IDENTITY:
        inner = ManagedIdentityCredential()  # system-assigned identity of the Container App
    else:
        inner = AzureCliCredential(process_timeout=60)
    return CachedCredential(inner)
