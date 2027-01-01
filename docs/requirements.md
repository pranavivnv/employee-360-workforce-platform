# Requirements

## 1. Purpose
Employee 360° is a workforce intelligence and operations platform for company management. It will provide authorized users with reliable employee, organization, attendance, and leave operations, with an AI interface as a controlled access path to approved capabilities.

## 2. Goals
- Maintain a consistent employee and organizational record.
- Support daily attendance and leave request and balance workflows.
- Give management role-appropriate operational visibility.
- Record important changes and sensitive operations for accountability.
- Offer AI-assisted interaction through explicitly permitted tools while preserving existing authorization and business rules.

## 3. Scope
The approved initial data model covers departments, designations, employees, users, roles, user-role assignments, attendance, leave types, leave balances, leave requests, and audit logs. This document establishes requirements, not a commitment that every feature ships in the first implementation phase. Delivery is incremental; each module should be reviewed and tested before the next.

Out of scope unless separately approved: payroll, recruitment, benefits, performance reviews, time-clock hardware integrations, and unrestricted natural-language database querying.

## 4. Functional requirements

### Organization and employee records
- Maintain departments and designations as reference data.
- Maintain employee records associated with exactly one department and one designation.
- Support an optional employee-to-employee reporting relationship.
- Support at most one linked user account for an employee.
- Deactivate employees with historical records rather than deleting those records.

### Identity and access
- Maintain user accounts and roles, with many-to-many user-role assignments.
- Require backend authorization for protected operations and employee information.
- Ensure a caller can perform only actions allowed by their authenticated identity and assigned roles.

### Attendance
- Record attendance by employee and calendar day, with no more than one record per employee per day.
- Validate attendance input and enforce uniqueness and referential integrity in PostgreSQL.

### Leave
- Maintain leave types and leave balances by employee, leave type, and calendar year.
- Support leave requests and their review/approval lifecycle.
- Only approved leave requests may affect leave balances. Balance changes must follow a consistent, auditable service workflow.

### Audit
- Record relevant sensitive operations and state changes with enough context for accountability.
- Never place passwords, access tokens, refresh tokens, or equivalent credentials in audit records.

### AI and MCP
- Expose only explicitly designed operations through FastMCP tools.
- Reuse backend services for MCP operations; keep validation, authorization, and business rules in the shared backend layer.
- Do not execute unrestricted LLM-generated SQL. Treat all LLM-provided identifiers, roles, and employee references as untrusted input.

## 5. Non-functional requirements
- Use React, TypeScript, and Vite for the frontend; Python and FastAPI for the backend; PostgreSQL with SQLAlchemy 2.x and Alembic for persistence and migrations; Pydantic for validation; FastMCP for MCP tools; pytest for tests; and an LLM API for approved AI functionality.
- Use a modular architecture with routes, schemas, models, repositories, and services separated by responsibility.
- Enforce relational integrity and business constraints in the database as well as application validation where appropriate.
- Use BIGINT identity primary keys and TIMESTAMPTZ for timestamps.
- Protect sensitive employee data through authentication, backend RBAC, secure secret handling, and appropriate audit logging.
- Keep development changes small and reviewable, and test each implemented module.

## 6. Data model constraints
The PostgreSQL schema is `employee360`. The approved eleven-table design and its classifications are documented in [Database Design](database_design.md). The design follows relational principles and generally targets 3NF. Changes require explanation and approval before adoption.

## 7. Assumptions and open implementation decisions
Detailed role definitions, field-level visibility, authentication mechanism, leave accrual rules, attendance status vocabulary, retention periods, and AI provider/model are implementation decisions to be specified before the relevant modules are built. These decisions must not weaken the requirements above or silently alter the approved schema.
