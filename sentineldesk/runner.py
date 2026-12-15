"""Run a script's async main() and always close the shared Azure clients afterwards."""
import asyncio

from sentineldesk.clients import close_clients


def run(coro):
    async def wrapped():
        try:
            return await coro
        finally:
            await close_clients()
    return asyncio.run(wrapped())
