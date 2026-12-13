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
