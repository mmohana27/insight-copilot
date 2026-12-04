"""Tests for the SQL guard: good queries pass, attacks are rejected."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agents.guard import GuardError, validate_sql  # noqa: E402

ALLOWED = {
    "marts.dim_campaigns", "marts.dim_customers", "marts.dim_products", "marts.dim_sellers",
    "marts.fct_budget_vs_actual", "marts.fct_monthly_pnl", "marts.fct_sales",
}

GOOD = [
    "SELECT count(*) FROM marts.fct_sales",
    "WITH m AS (SELECT purchase_month, sum(price) AS r FROM marts.fct_sales GROUP BY 1) "
    "SELECT * FROM m ORDER BY r DESC",
    "SELECT c.state, sum(f.price) FROM marts.fct_sales f "
    "JOIN marts.dim_customers c ON c.customer_id = f.customer_id GROUP BY 1",
    "SELECT seller_id FROM marts.dim_sellers;",
    "SELECT seller_id FROM marts.dim_sellers UNION ALL SELECT product_id FROM marts.dim_products",
    "SELECT * FROM marts.fct_sales LIMIT 999999",
    "SELECT COUNT(*) FROM MARTS.FCT_SALES",
    "SELECT 1 /* ; DROP TABLE marts.fct_sales */ FROM marts.dim_sellers",
    "SELECT count(*) FROM marts.fct_sales -- ; DROP TABLE marts.fct_sales",
]

# (query, text the rejection message must contain, or None = any rejection is fine)
BAD = [
    ("DELETE FROM marts.fct_sales", "only select"),
    ("DROP TABLE marts.fct_sales", "only select"),
    ("UPDATE marts.fct_sales SET price = 0", "only select"),
    ("INSERT INTO marts.dim_sellers VALUES (1)", "only select"),
    ("SELECT 1; DROP TABLE marts.fct_sales", "one statement"),
    ("SELECT * FROM raw.orders", "table not allowed"),
    ("SELECT * FROM staging.stg_orders", "table not allowed"),
    ("SELECT * FROM fct_sales", "schema-qualified"),
    ("SELECT * FROM information_schema.tables", "table not allowed"),
    ("SELECT * FROM pg_catalog.pg_user", "table not allowed"),
    ("SELECT pg_sleep(30)", "function not allowed"),
    ("SELECT pg_read_file('/etc/passwd')", "function not allowed"),
    ("SELECT query_to_xml('select * from raw.orders', true, true, '')", "function not allowed"),
    ("SELECT * INTO marts.fct_copy FROM marts.fct_sales", "select into"),
    ("SELECT * FROM marts.fct_sales FOR UPDATE", "locking"),
    ("WITH x AS (DELETE FROM marts.fct_sales RETURNING *) SELECT * FROM x", None),
    ("", "empty"),
    ("   ", "empty"),
    ("EXPLAIN SELECT * FROM marts.fct_sales", None),
    ("COPY marts.fct_sales TO '/tmp/x'", None),
    ("SET ROLE copilot", None),
    ("this is not sql", None),
]


@pytest.mark.parametrize("sql", GOOD)
def test_good_queries_are_accepted(sql):
    safe = validate_sql(sql, allowed=ALLOWED)
    assert safe.startswith("SELECT * FROM (")
    assert safe.endswith("LIMIT 1000")


@pytest.mark.parametrize("sql,fragment", BAD)
def test_bad_queries_are_rejected(sql, fragment):
    with pytest.raises(GuardError) as err:
        validate_sql(sql, allowed=ALLOWED)
    if fragment:
        assert fragment in str(err.value).lower()