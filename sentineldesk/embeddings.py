"""Turn text into vectors with the embedding model deployed in Foundry."""
from agent_framework.foundry import FoundryEmbeddingClient

from sentineldesk import config
from sentineldesk.auth import get_credential


async def embed(texts: list[str]) -> list[list[float]]:
    """Return one vector (1536 numbers) per text, in the same order."""
    async with FoundryEmbeddingClient(
        project_endpoint=config.FOUNDRY_PROJECT_ENDPOINT,
        model=config.FOUNDRY_EMBEDDING_MODEL,
        credential=get_credential(),
    ) as client:
        result = await client.get_embeddings(texts)  # one API call for the whole list
    return [item.vector for item in result]
