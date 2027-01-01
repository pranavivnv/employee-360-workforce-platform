# Database Design

## 1. Purpose and conventions
The database is PostgreSQL with the application schema named `employee360`. The approved design contains eleven tables, uses relational principles, and generally follows 3NF. This document records the approved scope and constraints without inventing unapproved columns or changing the table set.

All primary keys use BIGINT identity columns. All timestamps use TIMESTAMPTZ. Foreign keys and business constraints must be enforced. Detailed column-level definitions and migration DDL are to be specified during implementation without changing the approved design without prior explanation and approval.

## 2. Table inventory

| Table | Classification | Purpose and relationships |
|---|---|---|
| `departments` | Master | Department reference data for employees. |
| `designations` | Master | Designation reference data for employees. |
| `employees` | Master | Employee records; each employee has one department and designation and may report to another employee. |
| `users` | Master | User accounts; an employee may have one linked account. Passwords are stored only as secure hashes. |
| `roles` | Master | Available authorization roles. |
| `user_roles` | Relationship | Associates users and roles; a user may have multiple roles. |
| `attendance` | Transaction / operational | Daily attendance, at most one record per employee per day. |
| `leave_types` | Master | Reference data for leave categories. |
| `leave_balances` | Transaction / operational | Balance maintained by employee, leave type, and calendar year. |
| `leave_requests` | Transaction / operational | Employee leave requests and their review lifecycle. Only approved requests affect balances. |
| `audit_logs` | Transaction / operational | Records relevant operations for accountability; must not contain passwords or tokens. |

## 3. Relationship model
- Each employee references one department and one designation.
- An employee may optionally reference another employee as their manager/reporting employee. This is a self-referential relationship.
- An employee can have at most one user account; a user account may be unlinked if supported by implementation details.
- Users and roles have a many-to-many relationship through `user_roles`.
- Attendance records reference an employee and are unique by employee and attendance date.
- Leave balances reference an employee and leave type and are unique for the employee, leave type, and calendar year combination.
- Leave requests reference the employee requesting leave and the relevant leave type. Approval effects on balances are handled by the service workflow and must be transactional and auditable.
- Audit logs should reference the relevant actor and/or subject where available while preserving useful history when accounts or employees are deactivated.

## 4. Integrity and lifecycle rules
- Enforce all foreign keys and applicable non-null, uniqueness, and check constraints in PostgreSQL.
- Enforce one attendance record per employee per day.
- Enforce no more than one linked user account per employee.
- Enforce unique user-role assignments.
- Enforce one leave balance per employee, leave type, and calendar year.
- Represent manager relationships only to valid employee records; prevent self-reporting and consider cycle prevention in application logic.
- Only approved leave requests affect balances. Approval and corresponding balance effects must not be applied more than once.
- Deactivate employees instead of physically deleting records when historical records exist. Preserve historical attendance, leave, and audit references.
- Store password hashes only. Never put passwords, access tokens, refresh tokens, or equivalent secrets in audit logs.

## 5. Normalization and constraints
The design separates reference/master data from employee, identity, relationship, and operational records to reduce duplication. The user-role many-to-many association is represented explicitly. Leave balances are keyed by their business dimensions (employee, leave type, year), and attendance is keyed by the employee/day business rule in addition to its surrogate primary key. Constraints and indexes should support these relationships and lookup patterns without introducing unapproved tables.

## 6. Migration policy
Use Alembic for schema creation and evolution. Review each migration for consistency with this document and preserve the approved eleven-table design. If implementation uncovers a need to change a table, constraint, or relationship, explain the reason and obtain approval before changing the design.
