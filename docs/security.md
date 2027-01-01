# Security

## 1. Security objectives
Protect employee and company information, preserve trustworthy access decisions, prevent credential exposure, and maintain accountability for sensitive operations. Security controls belong in the backend and database workflow; the frontend and LLM are not trusted authorities.

## 2. Secrets and credentials
- Never expose database credentials or other server secrets to React or browser-delivered code.
- Supply secrets through environment variables or an approved secret manager; do not commit them to source control.
- Never store plaintext passwords. Store only secure password hashes using an appropriate password hashing method selected during implementation.
- Do not write passwords, access tokens, refresh tokens, API keys, or equivalent secrets to application or audit logs.

## 3. Authentication and authorization
- Authenticate requests on the backend and derive the caller identity from trusted authentication context.
- Enforce RBAC in backend routes/services for every protected operation and data access path.
- Resolve roles from trusted persisted assignments. Do not trust role names, employee IDs, or authorization claims supplied in request text or an LLM prompt.
- Apply authorization to MCP tool calls as well as HTTP requests. MCP tools must use the same service-level policies and business rules.
- Follow least privilege and return only information needed for the authorized operation.

## 4. Input and database safety
- Validate all API and MCP inputs using typed schemas and business validation.
- Use SQLAlchemy parameterized operations; do not execute unrestricted LLM-generated SQL.
- Enforce foreign keys, uniqueness, and business constraints in PostgreSQL in addition to application validation.
- Treat employee IDs and other identifiers supplied by clients as untrusted and verify access to the referenced records.

## 5. Employee data and lifecycle
- Protect employee information with role-appropriate access controls.
- Deactivate employees when historical records exist rather than physically deleting records and breaking historical relationships.
- Keep audit data useful for accountability while excluding credentials and minimizing unnecessary sensitive content.
- Log sensitive operations appropriately, including relevant actor, operation, and outcome context as defined during implementation.

## 6. AI and MCP safeguards
- Limit LLM access to explicitly designed application capabilities and the minimum context needed.
- Treat model output as untrusted input; validate tool arguments and re-check authorization server-side.
- Never infer authorization from a prompt, conversation, or model-generated SQL.
- Reuse backend services from FastMCP and avoid alternate paths that bypass validation or audit requirements.

## 7. Security implementation and verification
Authentication mechanism, password hashing parameters, session/token handling, retention periods, and detailed field-level access rules are implementation decisions to resolve before their corresponding modules are built. Document decisions and test authorization and validation behavior as modules are implemented. Apply the project’s small-phase workflow and do not silently weaken these requirements.

## 8. Phase 1 authentication foundation

- Passwords are stored as Argon2id hashes using `argon2-cffi`; plaintext passwords are never persisted or returned.
- `POST /api/v1/auth/login` accepts an employee email and password. The users table has no email column, so login resolves the account through `users.employee_id` and the linked employee's existing `email`. Unlinked users and inactive users/employees receive the same generic 401 response as other invalid credentials.
- Successful login returns a 30-minute HS256 JWT by default. Tokens contain the user ID in `sub`, plus issue and expiry times. The signing key is read from `AUTH_JWT_SECRET`; it must be at least 32 characters and must not be a placeholder. Missing or unsafe configuration disables token issuance and validation rather than falling back to a built-in key.
- `AUTH_ACCESS_TOKEN_EXPIRE_MINUTES` controls token lifetime (1–1440 minutes, default 30). Send the token with `Authorization: Bearer <access_token>`.
- `GET /api/v1/auth/me` requires a valid token and returns the database user's ID, linked employee email and ID (when available), `is_active` state, and role names loaded from persisted role assignments. It never returns the password hash.
- No public user-registration endpoint is provided. Provisioning the initial CEO requires an existing active employee with the supplied email and an existing `CEO` role. From PowerShell:

  ```powershell
  Set-Location 'C:\Users\Pranavi Vempalli\employee_360\backend'
  uv run python provision_ceo.py
  ```

  The command prompts for the email and uses a hidden password prompt twice. It links the user through `employee_id`, hashes the password, and assigns the existing role in one transaction. It does not create schema objects.
- Generate a signing key locally with `python -c "import secrets; print(secrets.token_urlsafe(48))"`, store it only in the backend `.env` or a secret manager, and set the expiry value there. `.env` is ignored by Git; `.env.example` contains placeholders only.
- **Authentication alone is not a complete production security posture:** there is no token revocation/refresh flow, login rate limiting, or password reset flow. Department, designation, Employee, Attendance, and Leave routes enforce RBAC as described in their phase sections below.

## 9. Phase 2A reusable authorization foundation

- Authentication verifies the Bearer token, reloads the user from the database, and returns HTTP 401 when credentials are missing, invalid, expired, or the account is inactive. Authorization checks run after authentication; an authenticated user without a required role receives HTTP 403.
- `get_current_principal` exposes the authenticated `user_id`, optional linked `employee_id`, and normalized assigned role names. Role names come from the database-backed `User.roles` relationship through `user_roles`; a missing employee link remains `None` and is not an employee identity.
- Use `Depends(require_roles("CEO", "HR"))` on a route to allow either persisted role. Supported role names are `CEO`, `HR`, `MANAGER`, and `EMPLOYEE`. Missing roles and unsupported role assignments or requirements do not grant access.
- Role names from request bodies, query parameters, arbitrary headers, or JWT claims are never authorization sources. The validated token subject identifies the user; the current database role assignments determine permissions.
- Phase 2A provides reusable authorization dependencies. Department and designation routes were subsequently protected in Phase 2B; Employee routes and data scopes were subsequently protected in Phase 2C. Attendance authorization is defined below; Leave authorization is defined in Section 11.

## 10. Phase 2C Employee Management authorization

- CEO and HR have organization-wide Employee Management access, including creation, list/search, profile access, full updates supported by `EmployeeUpdate`, activation, and deactivation. Existing employee business validations still apply.
- Managers can list, search, and view only direct and indirect reports in their reporting hierarchy. Their list filters, result counts, and pagination are intersected with that hierarchy in SQL. Managers may update only a report's phone number and cannot create, activate, or deactivate employees. Their own employee record is not included unless it is independently in another Manager's report scope.
- Employees can list only their own employee record, view that profile, and update only their own first name, last name, email, and phone. They cannot create, activate, or deactivate employee records. A missing employee link does not establish an employee identity and is denied.
- When a user has multiple roles, CEO/HR access takes precedence. Otherwise the narrower Employee self-scope takes precedence over Manager team scope.
- Employee update fields are allowlisted from explicitly supplied Pydantic fields; undeclared fields are rejected. Client-supplied IDs and role values do not establish caller identity or scope.
- Missing, invalid, expired, or inactive authentication returns HTTP 401. An authenticated caller without a permitted operation or linked employee scope receives HTTP 403. Requests for an out-of-scope employee ID return HTTP 404 to avoid revealing whether the record exists.
- Manager descendant scope uses a recursive SQL query anchored on direct reports and recurses through reporting relationships with deduplicating `UNION`. The separate existing upward recursive CTE continues to validate manager assignments against reporting cycles.
- Attendance authorization: CEO and HR can access organization-wide attendance and create/update records. Managers can read direct and indirect report attendance; Employees can read only their own. CEO/HR precedence is followed by Employee self-scope, then Manager report-scope. Missing employee links for Manager/Employee users are denied. Queries apply scope in SQL, including list counts, date results, and summary aggregates. Out-of-scope record IDs return 404; unauthenticated requests return 401 and users without an allowed role return 403. Attendance has no deletion endpoint.
- Attendance creation and updates write an `audit_logs` record in the same database transaction, using the authenticated persisted user ID. Audit details contain attendance fields only; credentials and tokens are excluded. If audit insertion fails, the attendance mutation rolls back. Leave authorization and audit behavior are implemented as described in Section 11.

## 11. Phase 2E Leave Management authorization

- CEO and HR have organization-wide Leave access. They may read and manage leave types and balances, create leave requests on behalf of employees, read all requests, review any pending request except their own, and cancel where existing business rules permit.
- Managers may read active leave types and leave requests/balances for direct and indirect reports. They may create their own leave requests and review report requests, but cannot modify leave types/balances, cancel requests, access unrelated employee records, or review their own request.
- Employees may read active leave types and only their own balances/requests. They may create and cancel their own eligible requests; they cannot modify leave types/balances or approve/reject requests. Caller-supplied employee IDs must match their linked identity.
- Leave authorization follows CEO/HR organization scope, then Employee self-scope, then Manager report scope. Missing employee links for Manager/Employee are denied. Out-of-scope request and balance IDs return 404; missing/invalid authentication returns 401 and disallowed roles return 403.
- Leave request/balance list scopes and counts, detail, and employee history are constrained in SQL. Manager scope reuses the Employee descendant-report CTE. Active leave types are visible to all supported roles; inactive types are visible only to CEO/HR.
- Leave request creation and leave-type updates/deactivation serialize on the same leave-type row using SQLAlchemy `SELECT ... FOR UPDATE` within the existing transaction. SQLite tests do not verify PostgreSQL row-lock behavior; request-creation races with deactivation and paid-classification changes still require verification against PostgreSQL using separate connections.
- Approval and rejection remain internal service operations. They receive the authenticated principal, derive `reviewed_by` from its persisted user ID, enforce Manager report scope, and prohibit self-review for all roles. No public review route is defined in this phase.
- Leave type, balance, and request mutations write their audit rows in the same transaction. Approval/cancellation audits include the associated numeric usage/availability transition where applicable. Free-text request reasons are excluded. An audit failure rolls back both request/balance state and the audit event.
