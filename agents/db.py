"""Database access for the AI agents. Always uses the read-only account."""
import os
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

MAX_ROWS = 1000


def _ro_connection():
    return psycopg2.connect(
        host=os.environ["POSTGRES_HOST"],
        port=os.environ["POSTGRES_PORT"],
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_RO_USER"],
        password=os.environ["POSTGRES_RO_PASSWORD"],
        # extra locks on top of the role settings: read-only transaction, 10-second limit
        options="-c default_transaction_read_only=on -c statement_timeout=10000",
    )


def run_query(sql: str, max_rows: int = MAX_ROWS):
    """Run one query as the read-only account. Returns (column_names, rows)."""
    conn = _ro_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            columns = [d.name for d in cur.description]
            rows = cur.fetchmany(max_rows)
        return columns, rows
    finally:
        conn.close()


def allowed_tables() -> set[str]:
    """Tables the read-only account can see, as 'schema.table'."""
    _, rows = run_query(
        "select table_schema || '.' || table_name "
        "from information_schema.tables where table_schema = 'marts' order by 1"
    )
    return {r[0] for r in rows}