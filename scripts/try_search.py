"""Session 2: run the same query through every search mode and compare.

Run from the project folder:
    python -m scripts.try_search                    (built-in example queries)
    python -m scripts.try_search "your own query"   (any queries you like)
"""
import asyncio
import sys

from sentineldesk.kb_index import search_kb
from sentineldesk.runner import run

EXAMPLE_QUERIES = [
    "error 868",
    "my emails just sit there and never go out",
]
MODES = ["keyword", "vector", "hybrid", "semantic"]


async def main(queries: list[str]) -> None:
    for query in queries:
        print(f"\n=== {query}")
        for mode in MODES:
            try:
                hits = await search_kb(query, mode=mode)
                line = ", ".join(f"{h['id']} ({h['score']:.3f})" for h in hits)
            except Exception as error:  # semantic may not be available on the free tier
                line = f"not available: {type(error).__name__}: {str(error)[:100]}"
            print(f"  {mode:<9}{line}")


if __name__ == "__main__":
    run(main(sys.argv[1:] or EXAMPLE_QUERIES))
