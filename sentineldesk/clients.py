"""Long-lived Azure clients, created on first use and shared by every call.

Opening a connection to Azure (DNS lookup, TLS handshake) from India to Central US costs
a few hundred milliseconds. A new client per call paid that on every search; one shared
client pays it once and reuses the connection.
"""
from agent_framework.foundry import FoundryEmbeddingClient
from azure.search.documents.aio import SearchClient

from sentineldesk import config
from sentineldesk.auth import get_credential

_search: SearchClient | None = None
_embedder: FoundryEmbeddingClient | None = None


def search_client() -> SearchClient:
    global _search
    if _search is None:
        _search = SearchClient(config.SEARCH_ENDPOINT, config.SEARCH_INDEX, get_credential())
    return _search


def embedding_client() -> FoundryEmbeddingClient:
    global _embedder
    if _embedder is None:
        _embedder = FoundryEmbeddingClient(project_endpoint=config.FOUNDRY_PROJECT_ENDPOINT,
                                           model=config.FOUNDRY_EMBEDDING_MODEL, credential=get_credential())
    return _embedder


async def close_clients() -> None:
    """Close the shared connections. Called once when the app or a script finishes."""
    global _search, _embedder
    if _search is not None:
        await _search.close()
        _search = None
    if _embedder is not None:
        await _embedder.close()
        _embedder = None
