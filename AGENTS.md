# Employee 360° Project Instructions

## Project scope
Employee 360° is a workforce intelligence and operations platform for company management. The approved stack is React with TypeScript and Vite, Python with FastAPI, PostgreSQL, SQLAlchemy 2.x, Alembic, an LLM API, FastMCP, and pytest.

## Development workflow
- Work in small, reviewable phases. Do not build the whole application at once.
- Before implementing a module, inspect the existing repository and follow its established conventions.
- Keep changes focused. Do not remove working files unnecessarily.
- Explain important implementation decisions and report files created or modified.
- Run the relevant tests after implementing each module and provide exact commands to run and test features.
- Do not install packages unless the task calls for it.

## Architecture
- Use modular architecture and separate API routes, schemas, models, repositories, and services.
- Keep business logic in service modules. Use Pydantic for request and response validation, SQLAlchemy 2.x for persistence, and Alembic for migrations.
- FastMCP tools must reuse backend services; never duplicate business logic in MCP tools.
- Do not allow unrestricted LLM-generated SQL.
- Protect employee information with backend-enforced role-based access control (RBAC).

## Database governance
- The PostgreSQL schema is `employee360`. The approved design has eleven tables: `departments`, `designations`, `employees`, `users`, `roles`, `user_roles`, `attendance`, `leave_types`, `leave_balances`, `leave_requests`, and `audit_logs`.
- Preserve the approved relational design and its 3NF intent. Do not modify the approved database design without explaining the reason and asking first.
- Enforce foreign keys and business constraints. Use BIGINT identity primary keys and TIMESTAMPTZ for timestamps.
- Attendance is daily, with at most one record per employee per day. Each employee has one department and one designation and may report to another employee. An employee may have one user account; users may have multiple roles.
- Leave balances are tracked by employee, leave type, and calendar year. Only approved leave requests affect balances.
- Deactivate employees rather than physically deleting them when historical records exist.

## Security and privacy
- Never expose database credentials to the React application. Keep secrets in environment variables or an approved secret manager.
- Never store plaintext passwords; store secure password hashes only.
- Validate API input and enforce authorization in the backend. Do not trust roles or employee IDs supplied by an LLM prompt.
- Handle employee information as sensitive data. Log sensitive operations appropriately, while ensuring audit logs never contain passwords, tokens, or other credentials.

## First-phase boundary
The initial project setup phase is documentation and project instructions only. Do not generate backend, frontend, or MCP application code or install packages until a later task authorizes implementation.
