"""One place to create the LLM, with automatic fallback to other models."""
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DEFAULT_MODEL = "gemini-3.1-flash-lite"
FALLBACK_MODELS = ["gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-3.5-flash"]


def model_chain() -> list[str]:
    """The model from .env first, then the fallbacks (no duplicates)."""
    primary = os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    return [primary] + [m for m in FALLBACK_MODELS if m != primary]


@lru_cache(maxsize=8)
def get_llm(model: str | None = None) -> ChatGoogleGenerativeAI:
    key = os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError("GOOGLE_API_KEY is missing. Add it to your .env file.")
    return ChatGoogleGenerativeAI(
        model=model or model_chain()[0],
        google_api_key=key,
        max_retries=2,   # a couple of quick retries, then we move on to the next model
        timeout=60,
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


def invoke_text(prompt) -> str:
    """Ask the LLM for text. If a model is overloaded or fails, try the next one."""
    last_error = None
    for name in model_chain():
        try:
            return text_of(get_llm(name).invoke(prompt))
        except Exception as e:  # noqa: BLE001 - any failure means "try the next model"
            last_error = e
            print(f"[llm] {name} failed ({type(e).__name__}); trying next model")
    raise last_error


def invoke_structured(schema, prompt):
    """Ask the LLM for a reply in the shape of a Pydantic class, with the same fallback."""
    last_error = None
    for name in model_chain():
        try:
            return get_llm(name).with_structured_output(schema).invoke(prompt)
        except Exception as e:  # noqa: BLE001
            last_error = e
            print(f"[llm] {name} failed ({type(e).__name__}); trying next model")
    raise last_error