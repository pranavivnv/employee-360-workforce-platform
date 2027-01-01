# Employee 360°

Employee 360° is a Workforce Intelligence and Operations Platform for company management. The project is beginning with requirements, architecture, database, and security documentation; application implementation will proceed in small, reviewed phases.

## Technology stack
- Frontend: React, TypeScript, Vite
- Backend: Python, FastAPI
- Database: PostgreSQL
- ORM and migrations: SQLAlchemy 2.x, Alembic
- AI integration: LLM API
- Tool interface: FastMCP
- Testing: pytest

## Project layout

```text
employee_360/
|-- AGENTS.md
|-- README.md
|-- docs/
|   |-- requirements.md
|   |-- architecture.md
|   |-- database_design.md
|   `-- security.md
|-- database/
|-- backend/
|-- frontend/
`-- employee_mcp/
```

## Documentation
- [Requirements](docs/requirements.md): product goals, functional scope, and constraints.
- [Architecture](docs/architecture.md): component boundaries and request flow.
- [Database design](docs/database_design.md): approved PostgreSQL schema and business relationships.
- [Security](docs/security.md): credential, RBAC, input-validation, audit, and AI safeguards.
- [Testing](docs/testing.md): SQLite unit tests and opt-in PostgreSQL integration tests.
- [Project instructions](AGENTS.md): development workflow and project rules.

## Database
The PostgreSQL schema is `employee360`. Its approved design has eleven tables: `departments`, `designations`, `employees`, `users`, `roles`, `user_roles`, `attendance`, `leave_types`, `leave_balances`, `leave_requests`, and `audit_logs`. See the database design document for classifications and constraints.

## Development status
Automated backend test coverage is in place. PostgreSQL integration tests have been added for Leave Management concurrency and transaction rollback verification, but they have not yet been executed. See [Testing](docs/testing.md) for the test commands and setup.
