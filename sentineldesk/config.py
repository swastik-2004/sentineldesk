"""All settings, read once from .env."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
load_dotenv(ROOT / ".env")

FOUNDRY_PROJECT_ENDPOINT = os.environ["FOUNDRY_PROJECT_ENDPOINT"]
FOUNDRY_MODEL = os.environ["FOUNDRY_MODEL"]
FOUNDRY_EMBEDDING_MODEL = os.environ["FOUNDRY_EMBEDDING_MODEL"]
SEARCH_ENDPOINT = os.environ["SEARCH_ENDPOINT"]
SEARCH_INDEX = os.environ["SEARCH_INDEX"]

EMBEDDING_DIMS = 1536  # output size of text-embedding-3-small

# "1" only in Azure (set on the Container App). On a laptop the Azure CLI login is used.
USE_MANAGED_IDENTITY = os.getenv("USE_MANAGED_IDENTITY", "0") == "1"

# Demo limits, enforced by guard.py. Read from env vars so they can be changed on
# the Container App without rebuilding the image.
# Each ticket costs roughly Rs 1 and 1 of the 1,000 free semantic queries a month.
# 10 a day keeps a fully used month near Rs 300 and 300 queries, leaving room for evals.
PER_IP_LIMIT = int(os.getenv("PER_IP_LIMIT", "3"))                       # a visitor can try 3 tickets...
PER_IP_WINDOW_SECONDS = float(os.getenv("PER_IP_WINDOW_SECONDS", "3600"))  # ...per hour
DAILY_CAP = int(os.getenv("DAILY_CAP", "10"))                             # all visitors together, rolling 24 h
