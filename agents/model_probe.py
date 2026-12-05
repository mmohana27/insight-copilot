"""Call each candidate Gemini model and report which ones work right now."""
import os
import time
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

CANDIDATES = [
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.6-flash",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
]


class Check(BaseModel):
    answer: Literal["yes", "no"]


print("Testing each model with a plain call and a structured call...\n")
for name in CANDIDATES:
    llm = ChatGoogleGenerativeAI(
        model=name, google_api_key=os.environ["GOOGLE_API_KEY"], max_retries=1, timeout=30
    )
    start = time.time()
    try:
        llm.invoke("Reply with exactly the word: OK")
        plain = f"{time.time() - start:.1f}s"
    except Exception as e:  # noqa: BLE001
        msg = str(e).replace("\n", " ")[:70]
        print(f"[FAIL ] {name:<24} {type(e).__name__}: {msg}")
        continue
    try:
        r = llm.with_structured_output(Check).invoke("Is the sky blue on a clear day? Answer yes or no.")
        print(f"[WORKS] {name:<24} plain {plain}, structured OK ({r.answer})")
    except Exception as e:  # noqa: BLE001
        print(f"[PART ] {name:<24} plain {plain}, structured FAILED ({type(e).__name__})")