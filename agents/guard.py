"""SQL guard: checks every AI-written query BEFORE it runs and rewrites it into a safe form.

Layer 1 (this file): parse the SQL, allow only one plain SELECT on approved marts tables.
Layer 2 (agents/db.py): a database account that can only read marts, read-only, 10 s limit.
"""
import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

MAX_ROWS = 1000


class GuardError(ValueError):
    """The query was rejected. The message says why."""


def _types(*names):
    """Collect sqlglot node classes by name (skips any name this sqlglot version lacks)."""
    return tuple(getattr(exp, n) for n in names if hasattr(exp, n))


ROOT_TYPES = _types("Select", "Union", "Intersect", "Except")

FORBIDDEN_NODES = _types(
    "Insert", "Update", "Delete", "Drop", "Create", "Alter", "AlterTable", "Merge",
    "Command", "Copy", "TruncateTable", "Set", "Grant", "Transaction", "Commit",
    "Rollback", "Use", "Pragma", "Analyze",
)

# Besides everything starting with pg_ (pg_sleep, pg_read_file, ...)
BLOCKED_FUNCTIONS = {
    "lo_import", "lo_export", "dblink", "dblink_exec", "set_config", "current_setting",
    "query_to_xml", "query_to_xml_and_xmlschema", "query_to_xmlschema",
    "table_to_xml", "schema_to_xml", "database_to_xml",
}


def validate_sql(sql: str, allowed: set[str] | None = None, max_rows: int = MAX_ROWS) -> str:
    """Return a safe version of the query, or raise GuardError saying why it was rejected."""
    if not sql or not sql.strip():
        raise GuardError("Empty query.")

    # 1) parse it, and insist on exactly one statement
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except SqlglotError as e:
        raise GuardError("Could not parse the query.") from e
    if not statements:
        raise GuardError("Empty query.")
    if len(statements) > 1:
        raise GuardError("Only one statement is allowed.")
    tree = statements[0]

    # 2) it must be a SELECT (a WITH ... SELECT counts)
    if not isinstance(tree, ROOT_TYPES):
        raise GuardError("Only SELECT queries are allowed.")

    # 3) no write or admin operation hidden anywhere inside it
    bad = tree.find(*FORBIDDEN_NODES)
    if bad is not None:
        raise GuardError(f"Forbidden operation: {type(bad).__name__}.")
    if tree.find(exp.Into) is not None:
        raise GuardError("SELECT INTO is not allowed (it creates a table).")
    lock_type = getattr(exp, "Lock", None)
    if lock_type is not None and tree.find(lock_type) is not None:
        raise GuardError("Row locking (FOR UPDATE) is not allowed.")

    # 4) no dangerous functions
    for func in tree.find_all(exp.Func):
        name = (func.name if isinstance(func, exp.Anonymous) else func.sql_name()).lower()
        if name.startswith("pg_") or name in BLOCKED_FUNCTIONS:
            raise GuardError(f"Function not allowed: {name}.")

    # 5) every table must be an approved marts table (names defined by WITH are fine)
    if allowed is None:
        from agents.db import allowed_tables
        allowed = allowed_tables()
    allowed = {a.lower() for a in allowed}
    cte_names = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        name, schema = table.name.lower(), table.db.lower()
        if not schema:
            if name in cte_names:
                continue
            raise GuardError(
                f"Tables must be schema-qualified, like marts.{name or 'table_name'}."
            )
        if f"{schema}.{name}" not in allowed:
            raise GuardError(
                f"Table not allowed: {schema}.{name}. Allowed: {', '.join(sorted(allowed))}."
            )

    # 6) run what we CHECKED, not what we were given, and cap the number of rows
    checked_sql = tree.sql(dialect="postgres")
    return f"SELECT * FROM ({checked_sql}) AS guarded_result LIMIT {int(max_rows)}"


def run_safe(sql: str, max_rows: int = MAX_ROWS):
    """Validate, then run on the read-only account. Returns (executed_sql, columns, rows)."""
    from agents.db import allowed_tables, run_query

    safe_sql = validate_sql(sql, allowed=allowed_tables(), max_rows=max_rows)
    columns, rows = run_query(safe_sql, max_rows=max_rows)
    return safe_sql, columns, rows