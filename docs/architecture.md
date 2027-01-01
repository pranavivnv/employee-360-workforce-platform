# Architecture

## 1. Overview
Employee 360° uses a modular client/API/service/data architecture. The React client communicates with a FastAPI backend. The backend owns authentication, authorization, validation, business workflows, and persistence. PostgreSQL is the system of record. Alembic manages schema evolution. FastMCP provides a controlled tool interface that calls the same backend services. An LLM API may support approved natural-language experiences, but it does not replace authorization or business logic.

```text
React + TypeScript + Vite
            |
       HTTPS / JSON
            |
 FastAPI route modules ---- Pydantic schemas
            |
        Services <---------- FastMCP tools
            |                       |
     Repositories                  LLM API
            |
 SQLAlchemy 2.x models
            |
 PostgreSQL: employee360
            ^
       Alembic migrations
```

The diagram shows responsibility boundaries, not a requirement for separate deployment processes. Deployment topology is a later decision.

## 2. Components and responsibilities
- **Frontend:** Presents authorized workflows and sends validated requests to the API. It contains no database credentials and is not an authority for identity, role, or access decisions.
- **API routes:** Define HTTP endpoints, apply authentication and authorization dependencies, parse requests, and delegate to services. Routes should not contain core business workflows.
- **Schemas:** Pydantic request and response models validate and shape API data.
- **Services:** Implement business rules and transactions, including attendance uniqueness behavior, leave approval and balance effects, employee deactivation, and audit events.
- **Repositories:** Encapsulate database reads and writes for service use.
- **Models:** SQLAlchemy 2.x mappings for the approved PostgreSQL schema.
- **Database:** PostgreSQL schema `employee360`, with relational constraints and approved tables.
- **Migrations:** Alembic revisions provide reviewed, repeatable schema changes. Changes to the approved design require explanation and approval first.
- **MCP tools:** Expose a narrow set of authorized operations by reusing backend services. They do not contain alternate business logic or accept prompt-supplied roles as authority.
- **LLM integration:** Sends only necessary context to an approved LLM API and maps requests to constrained application capabilities. No unrestricted SQL generation or execution is permitted.
- **Tests:** pytest covers backend behavior and constraints at the relevant unit and integration boundaries.

## 3. Backend module boundaries
Organize the backend by responsibility, with distinct route, schema, model, repository, and service modules. Shared dependencies should provide database sessions and authenticated principals. Services should receive verified identity/context and operate through repositories or SQLAlchemy sessions. Keep transaction boundaries explicit, especially when a workflow updates a leave request, leave balance, and audit event together.

## 4. Request flow
1. The client submits a request to a FastAPI route.
2. The backend authenticates the caller and validates the payload.
3. Authorization checks use trusted server-side identity and role assignments.
4. The route calls a service, which applies business rules and coordinates persistence.
5. Repositories and SQLAlchemy interact with PostgreSQL; the database enforces keys, relationships, uniqueness, and other approved constraints.
6. The service returns a result that the route serializes through a response schema.

MCP requests follow the same service and authorization path. An LLM may propose a tool call, but the tool validates inputs and derives authority from authenticated context, never from text supplied in a prompt.

## 5. Data and schema governance
The canonical schema and constraints are in [Database Design](database_design.md). All timestamps use TIMESTAMPTZ. Primary keys use BIGINT identity columns. Alembic is the migration authority; migrations should be reviewed and tested against the approved schema.

## 6. Technology choices
- Frontend: React, TypeScript, Vite.
- API: Python, FastAPI, Pydantic.
- Persistence: PostgreSQL, SQLAlchemy 2.x, Alembic.
- Tool interface: FastMCP.
- AI: LLM API behind controlled application capabilities.
- Testing: pytest.

## 7. Delivery approach
Implement in small modules and phases. For each module, document relevant decisions, implement only its scoped behavior, and run its tests before moving on. The initial setup phase creates documentation only; application code and dependency installation await explicit implementation work.
