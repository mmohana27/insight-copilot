"""Show that the read-only account can read marts and is blocked from everything else."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agents.db import allowed_tables, run_query  # noqa: E402

print("Tables the AI account can see:")
for t in sorted(allowed_tables()):
    print("  ", t)

cols, rows = run_query("SELECT count(*) AS items FROM marts.fct_sales")
print(f"\nRead check: marts.fct_sales has {rows[0][0]:,} rows\n")

print("Things that must be BLOCKED (the last one takes 10 seconds):")
for sql in [
    "DELETE FROM marts.fct_sales",
    "SELECT * FROM raw.orders LIMIT 1",
    "SELECT * FROM staging.stg_orders LIMIT 1",
    "SELECT pg_sleep(15)",
]:
    try:
        run_query(sql)
        print(f"  [PROBLEM] this ran: {sql}")
    except Exception as e:  # noqa: BLE001
        print(f"  [BLOCKED] {sql:<45} {str(e).splitlines()[0][:75]}")