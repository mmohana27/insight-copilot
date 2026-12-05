"""Describe the warehouse to the LLM: live column lists from the database plus business rules."""
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agents.db import run_query  # noqa: E402

TABLE_NOTES = {
    "marts.fct_sales": "One row per item sold (an order can have several items). Use for revenue, orders, delivery and reviews.",
    "marts.dim_customers": "One row per customer_id (one per order). customer_unique_id identifies the real person. Has city and state.",
    "marts.dim_products": "One row per product, with the English category name in 'category'.",
    "marts.dim_sellers": "One row per seller, with city and state.",
    "marts.dim_campaigns": "Marketing campaigns: channel, start and end date, target_state, spend (synthetic).",
    "marts.fct_budget_vs_actual": "Per month and category: actual_revenue, budget_revenue, variance (actual - budget), variance_pct (synthetic budget).",
    "marts.fct_monthly_pnl": "One row per month: orders, revenue, freight, operating_costs, operating_profit, operating_margin_pct (synthetic costs).",
}

BUSINESS_RULES = """
- Revenue means SUM(price) from marts.fct_sales. It excludes freight_value. 'Total item value' is price + freight_value.
- 'Delivered', 'completed' or 'realised' revenue means order_status = 'delivered'. With no qualifier, use all rows.
- Number of orders is COUNT(DISTINCT order_id). Never use COUNT(*) for orders, because an order can have several items.
- Unique customers is COUNT(DISTINCT customer_unique_id) using marts.dim_customers (customer_id is created per order).
- Average order value = SUM(price) / COUNT(DISTINCT order_id).
- delivery_days and is_late exist only for delivered orders (NULL otherwise). Late rate = share of delivered items where is_late is true.
- Data is reliable from 2017-01 to 2018-08. If the question gives no period, use all data.
- State columns hold two-letter codes such as 'SP', 'RJ', 'MG'. Category names are English with underscores, such as health_beauty.
- Monthly profit and loss: use marts.fct_monthly_pnl (year_month looks like '2017-11').
- Campaign channels are: email, social, search, influencer, tv. target_state is a state code or 'ALL'.
""".strip()


@lru_cache(maxsize=1)
def get_schema_text() -> str:
    """Read the real column names and types from the database, so the text can never go stale."""
    _, rows = run_query(
        "select table_schema || '.' || table_name, column_name, data_type "
        "from information_schema.columns where table_schema = 'marts' "
        "order by table_name, ordinal_position"
    )
    tables: dict[str, list[str]] = {}
    for table, column, dtype in rows:
        tables.setdefault(table, []).append(f"{column} ({dtype})")
    lines = []
    for table in sorted(tables):
        lines.append(f"TABLE {table}: {TABLE_NOTES.get(table, '')}")
        lines.append("  columns: " + ", ".join(tables[table]))
    return "\n".join(lines)