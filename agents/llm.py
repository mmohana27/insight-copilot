"""One place to create the LLM, so every agent in the project uses the same settings."""
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DEFAULT_MODEL = "gemini-3.5-flash"


@lru_cache(maxsize=1)
def get_llm() -> ChatGoogleGenerativeAI:
    key = os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError("GOOGLE_API_KEY is missing. Add it to your .env file.")
    return ChatGoogleGenerativeAI(
        model=os.environ.get("GEMINI_MODEL", DEFAULT_MODEL),
        google_api_key=key,
        max_retries=4,   # retry automatically on temporary errors and rate limits
        timeout=60,      # give up on a single call after 60 seconds
    )


def text_of(message) -> str:
    """Return the plain text of a model reply (the reply can be a string or a list of blocks)."""
    content = message.content
    if isinstance(content, str):
        return content
    parts = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "".join(parts)