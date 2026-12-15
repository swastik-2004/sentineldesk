"""The KB search index: its shape, how articles get loaded, and how it's searched."""
import json

from azure.core.exceptions import ResourceNotFoundError
from azure.search.documents.aio import SearchClient
from azure.search.documents.indexes.aio import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchableField,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SemanticConfiguration,
    SemanticField,
    SemanticPrioritizedFields,
    SemanticSearch,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)
from azure.search.documents.models import VectorizedQuery

from sentineldesk import config
from sentineldesk.auth import get_credential
from sentineldesk.embeddings import embed

VECTOR_FIELD = "content_vector"
SEMANTIC_CONFIG = "kb-semantic"
ARTICLE_FIELDS = ["id", "title", "category", "error_codes", "symptoms", "steps", "escalate_when"]


def index_schema() -> SearchIndex:
    """One search document per KB article. Articles are short, so no chunking."""
    fields = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True),
        SearchableField(name="title"),
        SimpleField(name="category", type=SearchFieldDataType.String, filterable=True),
        SearchableField(name="error_codes", collection=True),  # keyword search finds exact codes
        SearchableField(name="symptoms"),
        SearchableField(name="steps", collection=True),
        SimpleField(name="escalate_when", type=SearchFieldDataType.String),  # stored, not searched
        SearchField(
            name=VECTOR_FIELD,
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            vector_search_dimensions=config.EMBEDDING_DIMS,
            vector_search_profile_name="vector-profile",
        ),
    ]
    vector_search = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="hnsw")],
        profiles=[VectorSearchProfile(name="vector-profile", algorithm_configuration_name="hnsw")],
    )
    semantic_search = SemanticSearch(  # only used by mode="semantic", to test the semantic ranker
        configurations=[
            SemanticConfiguration(
                name=SEMANTIC_CONFIG,
                prioritized_fields=SemanticPrioritizedFields(
                    title_field=SemanticField(field_name="title"),
                    content_fields=[SemanticField(field_name="symptoms"), SemanticField(field_name="steps")],
                ),
            )
        ]
    )
    return SearchIndex(
        name=config.SEARCH_INDEX,
        fields=fields,
        vector_search=vector_search,
        semantic_search=semantic_search,
    )


def text_to_embed(article: dict) -> str:
    """What the vector represents: how the problem looks to a user, not how to fix it."""
    return f"{article['title']}\n{article['symptoms']}"


async def rebuild_index() -> int:
    """Delete and recreate the index, then load every KB article. Returns how many were loaded."""
    articles = json.loads((config.DATA_DIR / "kb_articles.json").read_text(encoding="utf-8"))
    vectors = await embed([text_to_embed(a) for a in articles])
    docs = [{**article, VECTOR_FIELD: vector} for article, vector in zip(articles, vectors)]

    credential = get_credential()
    async with SearchIndexClient(config.SEARCH_ENDPOINT, credential) as index_client:
        try:
            await index_client.delete_index(config.SEARCH_INDEX)  # start clean every run
        except ResourceNotFoundError:
            pass
        await index_client.create_index(index_schema())

    async with SearchClient(config.SEARCH_ENDPOINT, config.SEARCH_INDEX, credential) as search_client:
        results = await search_client.upload_documents(documents=docs)

    failed = [r.key for r in results if not r.succeeded]
    if failed:
        raise RuntimeError(f"These articles failed to upload: {failed}")
    return len(docs)


async def search_kb(
    query: str, mode: str = "hybrid", top: int = 3, vector: list[float] | None = None
) -> list[dict]:
    """Search the KB.

    mode: "keyword"  -> BM25 only (exact words and codes)
          "vector"   -> embeddings only (meaning)
          "hybrid"   -> both, merged with Reciprocal Rank Fusion
          "semantic" -> hybrid, then re-ranked by the semantic ranker
    vector: the query's embedding, if already computed (saves an API call)
    """
    if mode not in ("keyword", "vector", "hybrid", "semantic"):
        raise ValueError(f"Unknown mode: {mode}")

    kwargs: dict = {"top": top, "select": ARTICLE_FIELDS}
    kwargs["search_text"] = None if mode == "vector" else query
    if mode != "keyword":
        if vector is None:
            [vector] = await embed([query])
        kwargs["vector_queries"] = [
            VectorizedQuery(vector=vector, k_nearest_neighbors=10, fields=VECTOR_FIELD)
        ]
    if mode == "semantic":
        kwargs["query_type"] = "semantic"
        kwargs["semantic_configuration_name"] = SEMANTIC_CONFIG

    hits = []
    async with SearchClient(config.SEARCH_ENDPOINT, config.SEARCH_INDEX, get_credential()) as client:
        results = await client.search(**kwargs)
        async for r in results:
            score = r.get("@search.reranker_score") or r.get("@search.rerankerScore") or r["@search.score"]
            hits.append({**{f: r[f] for f in ARTICLE_FIELDS}, "score": score})
    return hits
