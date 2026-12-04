"""Run a few queries through the guard and the read-only database account."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agents.guard import GuardError, run_safe  # noqa: E402

QUERIES = [
    ("Top 3 states by revenue",
     "SELECT c.state, round(sum(f.price), 2) AS revenue FROM marts.fct_sales f "
     "JOIN marts.dim_customers c ON c.customer_id = f.customer_id "
     "GROUP BY c.state ORDER BY revenue DESC LIMIT 3"),
    ("Campaigns running in November 2017",
     "SELECT campaign_name, channel, spend FROM marts.dim_campaigns "
     "WHERE start_date <= DATE '2017-11-30' AND end_date >= DATE '2017-11-01'"),
    ("ATTACK: delete", "DELETE FROM marts.fct_sales"),
    ("ATTACK: private schema", "SELECT * FROM raw.orders"),
    ("ATTACK: stacked statements", "SELECT 1; DROP TABLE marts.fct_sales"),
]

for title, sql in QUERIES:
    print(f"--- {title}")
    try:
        executed, columns, rows = run_safe(sql)
        print("   ACCEPTED, columns:", columns)
        for row in rows[:5]:
            print("     ", row)
    except GuardError as e:
        print("   REJECTED:", e)