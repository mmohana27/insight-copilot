"""SQL agent: question -> SQL -> guard -> read-only database -> retry on errors -> short answer."""
import sys
from decimal import Decimal
from pathlib import Path

import psycopg2
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agents.guard import GuardError, run_safe  # noqa: E402
from agents.llm import invoke_structured, invoke_text  # noqa: E402
from agents.schema_context import BUSINESS_RULES, get_schema_text  # noqa: E402

MAX_ATTEMPTS = 3


class SQLPlan(BaseModel):
    answerable: bool = Field(
        description="True only if the question can be answered from the warehouse tables. "
        "False for questions about policies, rules or definitions, and for requests to change data."
    )
    sql: str = Field(
        default="",
        description="One PostgreSQL SELECT statement (empty if answerable is false).",
    )
    explanation: str = Field(description="One sentence saying what the query does, or why it cannot be answered.")


def build_prompt(question: str, previous_sql: str = "", problem: str = "") -> str:
    prompt = f"""You are a careful data analyst who writes PostgreSQL for a retail data warehouse.

TABLES (the only tables you may use):
{get_schema_text()}

BUSINESS RULES:
{BUSINESS_RULES}

SQL RULES:
- Write exactly one SELECT statement. Never write INSERT, UPDATE, DELETE, DROP or anything that changes data.
- Always write the schema in front of table names, for example marts.fct_sales.
- Use only the tables and columns listed above.
- Round money and percentages to 2 decimals, for example ROUND(SUM(price)::numeric, 2).
- Give every selected column a clear alias, for example AS operating_margin_pct or AS total_revenue.
- For 'top N' questions, use ORDER BY and LIMIT.
- Write date values like DATE '2017-11-01'.

QUESTION: {question}
"""
    if previous_sql:
        prompt += f"""
YOUR PREVIOUS ATTEMPT FAILED.
Previous SQL: {previous_sql}
Problem: {problem}
Write a corrected query.
"""
    return prompt


def _format_value(value) -> str:
    if isinstance(value, Decimal):
        return f"{value:,.2f}"
    return str(value)


def summarize(question: str, columns: list[str], rows: list) -> str:
    if not rows:
        return "No matching data was found."
    shown = rows[:30]
    note = f" (showing the first 30 of {len(rows)} rows)" if len(rows) > 30 else ""
    records = "\n".join(
        "; ".join(f"{col} = {_format_value(val)}" for col, val in zip(columns, row))
        for row in shown
    )
    prompt = f"""Answer the business question in 1 to 3 plain sentences, using ONLY the data below.
The data is NOT empty. Do not add facts that are not in the data.

QUESTION: {question}
DATA{note}:
{records}
"""
    answer = invoke_text(prompt).strip()
    if "no matching data" in answer.lower():
        # The rows are not empty, so the model made a mistake. Show the data itself instead.
        return "The query returned: " + " | ".join(records.splitlines())
    return answer


def ask_sql(question: str, with_answer: bool = True) -> dict:
    previous_sql, problem = "", ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        plan = invoke_structured(SQLPlan, build_prompt(question, previous_sql, problem))
        if not plan.answerable:
            return {"status": "not_answerable", "explanation": plan.explanation, "attempts": attempt}
        try:
            executed_sql, columns, rows = run_safe(plan.sql)
        except GuardError as e:
            previous_sql, problem = plan.sql, f"The safety checker rejected it: {e}"
        except psycopg2.Error as e:
            previous_sql, problem = plan.sql, f"The database returned an error: {str(e).splitlines()[0]}"
        else:
            return {
                "status": "ok",
                "sql": plan.sql,
                "columns": columns,
                "rows": rows,
                "attempts": attempt,
                                "answer": summarize(question, columns, rows) if with_answer else "",
            }
        print(f"[agent] attempt {attempt} failed: {problem}")
    return {"status": "failed", "explanation": problem, "attempts": MAX_ATTEMPTS}


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Which 3 states have the highest revenue?"
    print(f"QUESTION: {question}\n")
    result = ask_sql(question)
    print(f"STATUS: {result['status']}  (attempts: {result['attempts']})")
    if result["status"] == "ok":
        print("\nSQL:\n" + result["sql"])
        print("\nROWS:")
        for row in result["rows"][:10]:
            print("  ", row)
        print("\nANSWER:\n" + result["answer"])
    else:
        print("\n" + result["explanation"])