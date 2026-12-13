"""Session 2: (re)build the KB index from data/kb_articles.json.

Run from the project folder:  python -m scripts.build_index
"""
import asyncio

from sentineldesk.kb_index import rebuild_index

if __name__ == "__main__":
    count = asyncio.run(rebuild_index())
    print(f"Indexed {count} KB articles")
