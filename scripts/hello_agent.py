"""Session 1: prove this machine can call our Foundry model with keyless auth."""
import asyncio
import os

from dotenv import load_dotenv
from agent_framework import Agent
from agent_framework.foundry import FoundryChatClient
from azure.identity import AzureCliCredential

load_dotenv()  # reads FOUNDRY_PROJECT_ENDPOINT and FOUNDRY_MODEL from .env


async def main() -> None:
    client = FoundryChatClient(
        project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        model=os.environ["FOUNDRY_MODEL"],  # deployment name: swap models without touching code
        credential=AzureCliCredential(),    # uses your `az login` token, no API key
    )
    agent = Agent(
        client=client,
        name="HelloAgent",
        instructions="You are an IT helpdesk assistant. Only give the severity code from P1-P4.",
    )
    result = await agent.run("Outlook won't open for one user.")
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
