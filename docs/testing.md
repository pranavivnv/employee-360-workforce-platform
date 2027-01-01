# Backend testing

Run backend test commands from the `backend` directory.

## Ordinary SQLite/unit suite

```powershell
uv run pytest
```

The PostgreSQL integration module is explicitly gated and is skipped unless
`EMPLOYEE360_RUN_POSTGRES_INTEGRATION` is set to `1`. Ordinary test runs do not
need PostgreSQL credentials and do not connect to a database.

## PostgreSQL integration tests

The Leave Management integration tests exercise real PostgreSQL row locks and
transaction rollback behavior. They require the separately provisioned
`employee360_test` database at `localhost:5432`, the `employee360` schema, and
an authentication method available to psycopg. On Windows, use a protected
PostgreSQL password file or another approved local credential mechanism. Do not
put a password in a command, shell history, source file, or this document.

Set `POSTGRES_TEST_DATABASE_URL` for the current PowerShell process to a URL
without embedded credentials, for example:

```powershell
$env:POSTGRES_TEST_DATABASE_URL = "postgresql+psycopg://postgres@localhost:5432/employee360_test"
$env:EMPLOYEE360_RUN_POSTGRES_INTEGRATION = "1"
try {
    uv run pytest -m postgres_integration -v
} finally {
    Remove-Item Env:POSTGRES_TEST_DATABASE_URL
    Remove-Item Env:EMPLOYEE360_RUN_POSTGRES_INTEGRATION
}
```

The URL is read directly from `POSTGRES_TEST_DATABASE_URL`; the integration
fixture never falls back to `DATABASE_URL`, application settings, or the
application engine/session factory. Before fixture records or test SQL are
used, the test code validates the URL database name, host, port, and user; it
then connects and independently checks `current_database()` and the existence
of the `employee360` schema. The URL and credentials are not printed.

The tests reject any URL whose database name is not exactly
`employee360_test`. They do not create or drop databases or schemas, run
migrations, use `create_all()` or `drop_all()`, or truncate data. Each test
uses uniquely identified records and deletes only records whose IDs it
captured, in foreign-key-safe order.

Concurrency tests use distinct PostgreSQL backend connections and transactions,
bounded PostgreSQL connection/statement/lock timeouts, bounded synchronization,
and `pg_blocking_pids()` to confirm a real blocked lock waiter. They assume
`READ COMMITTED` isolation, which the test engine configures explicitly.

## Test split

- `uv run pytest`: all ordinary tests; PostgreSQL integration tests skip unless
  explicitly enabled.
- `uv run pytest -m postgres_integration -v` with both integration environment
  variables configured: PostgreSQL integration tests only.

The integration suite reports only PostgreSQL verification when it connects
successfully and executes the marked tests. Skipped tests are not evidence of
PostgreSQL locking or rollback verification.
