-- A database account for the AI: it can read marts tables and nothing else.
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'copilot_ro') THEN
    CREATE ROLE copilot_ro LOGIN PASSWORD 'copilot_ro_pw';
  END IF;
END
$$;

GRANT CONNECT ON DATABASE warehouse TO copilot_ro;

-- Read access to the marts schema only (raw, staging, rag and audit are never granted)
GRANT USAGE ON SCHEMA marts TO copilot_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA marts TO copilot_ro;

-- Tables that dbt creates in marts in the future are readable too
ALTER DEFAULT PRIVILEGES FOR ROLE copilot IN SCHEMA marts GRANT SELECT ON TABLES TO copilot_ro;

-- Safety nets: no writes, and no query may run longer than 10 seconds
ALTER ROLE copilot_ro SET default_transaction_read_only = on;
ALTER ROLE copilot_ro SET statement_timeout = '10s';