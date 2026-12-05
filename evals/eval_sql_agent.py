"""Measure the SQL agent: does its result match the trusted reference result?"""
import json
import sys
import time
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agents.db import run_query  # noqa: E402
from agents.sql_agent import ask_sql  # noqa: E402

QUESTIONS = json.loads((ROOT / "evals" / "sql_questions.json").read_text(encoding="utf-8"))
PAUSE_SECONDS = 1.0   # small pause between questions to be kind to the free tier


def norm(value):
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return float(value)
    return str(value)


def same(a, b):
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= 0.011
    return a == b


def rows_match(reference_rows, agent_rows) -> bool:
    """Same number of rows, and every reference row's values appear in a distinct agent row.
    Extra columns, different column names and different column order are allowed."""
    if len(reference_rows) != len(agent_rows):
        return False
    unused = [[norm(v) for v in row] for row in agent_rows]
    for ref_row in reference_rows:
        ref_values = [norm(v) for v in ref_row]
        for i, candidate in enumerate(unused):
            if all(any(same(rv, cv) for cv in candidate) for rv in ref_values):
                unused.pop(i)
                break
        else:
            return False
    return True


def main():
    results = []
    print(f"{len(QUESTIONS)} questions\n")

    for q in QUESTIONS:
        start = time.time()
        try:
            out = ask_sql(q["question"], with_answer=False)
        except Exception as e:  # noqa: BLE001
            out = {"status": "error", "explanation": f"{type(e).__name__}: {str(e)[:100]}", "attempts": 0}
        seconds = time.time() - start

        if q.get("expect_refusal"):
            passed = out["status"] in ("not_answerable", "failed")
            expected = "refuse"
        else:
            _, ref_rows = run_query(q["reference_sql"])
            passed = out["status"] == "ok" and rows_match(ref_rows, out["rows"])
            expected = ref_rows[:3]

        results.append({"q": q, "out": out, "passed": passed, "expected": expected, "seconds": seconds})
        print(f"[{'PASS' if passed else 'FAIL'}] attempts={out['attempts']} {seconds:4.1f}s  {q['question']}")
        time.sleep(PAUSE_SECONDS)

    data = [r for r in results if not r["q"].get("expect_refusal")]
    refusals = [r for r in results if r["q"].get("expect_refusal")]
    data_pass = sum(r["passed"] for r in data)
    first_try = sum(r["passed"] and r["out"]["attempts"] == 1 for r in data)
    refusal_pass = sum(r["passed"] for r in refusals)
    attempts = [r["out"]["attempts"] for r in data if r["out"]["attempts"]]

    print("\n" + "=" * 62)
    print(f"Correct results:       {data_pass}/{len(data)}  ({data_pass / len(data):.0%})")
    print(f"Correct on 1st try:    {first_try}/{len(data)}  ({first_try / len(data):.0%})")
    print(f"Correct refusals:      {refusal_pass}/{len(refusals)}")
    if attempts:
        print(f"Average attempts:      {sum(attempts) / len(attempts):.2f}")
    print(f"Average time:          {sum(r['seconds'] for r in results) / len(results):.1f}s per question")

    failures = [r for r in results if not r["passed"]]
    if failures:
        print("\nFAILURES")
        for r in failures:
            print(f"\n- {r['q']['question']}")
            print(f"  status: {r['out']['status']}")
            if r["out"]["status"] == "ok":
                print(f"  agent SQL:   {r['out']['sql']}")
                print(f"  agent rows:  {r['out']['rows'][:3]}")
                print(f"  expected:    {r['expected']}")
            else:
                print(f"  detail: {r['out'].get('explanation', '')[:200]}")


if __name__ == "__main__":
    main()