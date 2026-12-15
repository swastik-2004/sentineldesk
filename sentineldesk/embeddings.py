"""Turn text into vectors with the embedding model deployed in Foundry."""
from sentineldesk.clients import embedding_client


async def embed(texts: list[str]) -> list[list[float]]:
    """Return one vector (1536 numbers) per text, in the same order."""
    result = await embedding_client().get_embeddings(texts)  # one API call for the whole list
    return [item.vector for item in result]
