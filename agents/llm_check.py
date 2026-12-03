"""Check the Gemini connection: one plain call, then a structured 'router' call."""
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agents.llm import get_llm, text_of  # noqa: E402


class Route(BaseModel):
    """Where the answer to a business question has to come from."""
    route: Literal["sql", "documents", "both"] = Field(
        description=(
            "sql = needs numbers from warehouse tables (revenue, orders, counts). "
            "documents = needs policy or definition text (rules, windows, targets). "
            "both = needs numbers AND a rule or definition to interpret them."
        )
    )
    reason: str = Field(description="One short sentence explaining the choice.")


TESTS = [
    ("What was total revenue in the state of SP in November 2017?", "sql"),
    ("How many days do customers have to return a damaged product?", "documents"),
    ("Was our April 2018 operating margin below the level the finance policy warns about?", "both"),
]


def main():
    llm = get_llm()

    print("1) Plain call")
    reply = llm.invoke("Reply with exactly the word: OK")
    print("   model said:", text_of(reply).strip(), "\n")

    print("2) Structured router call")
    router = llm.with_structured_output(Route)
    passed = 0
    for question, expected in TESTS:
        result = router.invoke(f"Classify this business question.\n\nQuestion: {question}")
        ok = result.route == expected
        passed += ok
        print(f"   [{'OK' if ok else 'MISS'}] {result.route:<10} (expected {expected:<9}) {question}")
        print(f"        why: {result.reason}")
    print(f"\n{passed}/{len(TESTS)} routed as expected")


if __name__ == "__main__":
    main()