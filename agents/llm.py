"""One place to create the LLM, with automatic fallback to other models."""
import os
import time
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DEFAULT_MODEL = "gemini-3.1-flash-lite"
DEFAULT_FALLBACKS = "gemini-3.5-flash"
ROUNDS = 3                          # how many times we go through the whole model list
_unavailable: set[str] = set()      # models that do not exist for this key


def model_chain() -> list[str]:
    """GEMINI_MODEL first, then GEMINI_FALLBACKS (comma-separated), no duplicates."""
    primary = os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    fallbacks = os.environ.get("GEMINI_FALLBACKS", DEFAULT_FALLBACKS).split(",")
    chain = []
    for name in [primary] + [m.strip() for m in fallbacks]:
        if name and name not in chain:
            chain.append(name)
    return chain


@lru_cache(maxsize=8)
def get_llm(model: str | None = None) -> ChatGoogleGenerativeAI:
    key = os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError("GOOGLE_API_KEY is missing. Add it to your .env file.")
    return ChatGoogleGenerativeAI(
        model=model or model_chain()[0],
        google_api_key=key,
        max_retries=1,   # one quick retry, then we move on to the next model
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


def _run(make_call):
    """Try each model in turn. If all fail, wait a little and go round again."""
    last_error = None
    for round_no in range(ROUNDS):
        if all(name in _unavailable for name in model_chain()):
            break
        for name in model_chain():
            if name in _unavailable:
                continue
            try:
                return make_call(get_llm(name))
            except Exception as e:  # noqa: BLE001 - any failure means "try the next model"
                last_error = e
                if "NotFound" in type(e).__name__ or "404" in str(e):
                    _unavailable.add(name)
                    print(f"[llm] {name} does not exist for this key; skipping it")
                else:
                    print(f"[llm] {name} failed ({type(e).__name__}); trying next model")
        if round_no < ROUNDS - 1:
            wait = 5 * (3 ** round_no)   # 5 seconds, then 15 seconds
            print(f"[llm] all models failed; waiting {wait}s, then trying again")
            time.sleep(wait)
    raise last_error or RuntimeError("No usable Gemini model. Check GEMINI_MODEL in .env.")


def invoke_text(prompt) -> str:
    """Ask the LLM for text, with fallback across models."""
    return _run(lambda llm: text_of(llm.invoke(prompt)))


def invoke_structured(schema, prompt):
    """Ask the LLM for a reply in the shape of a Pydantic class, with the same fallback."""
    return _run(lambda llm: llm.with_structured_output(schema).invoke(prompt))