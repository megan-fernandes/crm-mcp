# Copilot Instructions — CRM MCP Gateway Database Bootstrap

## 1. Project Context

This repository is a Python 3.12+ MCP server implementing the Week 4–5 POC:

> **Production-Grade CRM MCP Gateway**

The gateway will eventually expose normalized CRM capabilities through the official Model Context Protocol Python SDK.

For this task, **focus only on the database foundation and deterministic seed data**. Do not implement MCP tools, resources, prompts, connector reliability logic, OAuth, or write-action workflows yet unless required only to make the database bootstrap runnable.

The database must support the later Week 4–5 features:

- Pagination
- Rate-limit state
- Retry/failure tracking
- Idempotency
- Schema normalization
- Connector capability discovery
- Safe writes
- Dry-run operations
- Explicit confirmation
- Audit logging
- Blast-radius checks
- Reversibility / rollback

---

## 2. Non-Negotiable Project Rules

### Python

- Use Python 3.12+.
- Use type hints everywhere.
- Follow PEP 8.
- Prefer small, focused functions.
- Use async APIs where appropriate.
- Do not use `pip`.
- Use `uv` for dependency and environment management.
- Dependencies must be added with:
  ```bash
  uv add <package>
  ```
- Commands must be run with:
  ```bash
  uv run <command>
  ```

### Database

- Use PostgreSQL.
- Use SQLAlchemy 2.x.
- Use SQLAlchemy's modern declarative style.
- Use async database access with `asyncpg`.
- Use Alembic for migrations.
- Do not use raw SQL for ordinary CRUD/schema creation when SQLAlchemy/Alembic can express it cleanly.
- Raw SQL is acceptable inside migration files when PostgreSQL-specific behavior is genuinely required.
- Use UTC timestamps.
- Use UUIDs for internal identifiers where appropriate.
- Preserve external CRM IDs separately from internal IDs.
- Add explicit indexes for frequently queried columns.
- Add unique constraints where required for correctness.
- Use database constraints to enforce invariants rather than relying only on application code.

### MCP

When MCP implementation begins later:

- Use the official Model Context Protocol Python SDK.
- Follow the current SDK/API, not old tutorials.
- Current MCP Python SDK v2 is the stable release line.
- Prefer current APIs documented at:
  - https://modelcontextprotocol.io
  - https://github.com/modelcontextprotocol/python-sdk
  - https://py.sdk.modelcontextprotocol.io/
- Do not introduce deprecated `FastMCP` v1 APIs into this project.
- The current v2 SDK uses `MCPServer` as the high-level server class.
- Do not guess MCP APIs. Check the current official documentation first.

---

# 3. Dependency Setup

If the project does not already have these dependencies, use:

```bash
uv add sqlalchemy asyncpg alembic pydantic-settings
uv add --dev pytest pytest-asyncio
```

Do not install dependencies with pip.

If `mcp` is not already configured, do not add or modify it as part of the database bootstrap unless necessary. The MCP layer is a later task.

Recommended development dependencies may also include:

```bash
uv add --dev ruff mypy
```

Only add them if the project does not already have equivalent tooling.

---

# 4. Target Repository Structure

Create or preserve a clean structure similar to:

```text
crm-mcp-gateway/
│
├── app/
│   ├── server.py
│   │
│   ├── tools/
│   │   ├── customers.py
│   │   ├── orders.py
│   │   ├── writes.py
│   │   └── operations.py
│   │
│   ├── resources/
│   │   ├── customers.py
│   │   ├── orders.py
│   │   ├── operations.py
│   │   └── capabilities.py
│   │
│   ├── prompts/
│   │   ├── customer_360.py
│   │   ├── safe_update.py
│   │   └── safe_cancel.py
│   │
│   ├── connectors/
│   │   ├── acme.py
│   │   └── legacy.py
│   │
│   ├── reliability/
│   │   ├── retry.py
│   │   ├── rate_limit.py
│   │   ├── pagination.py
│   │   └── idempotency.py
│   │
│   ├── safety/
│   │   ├── confirmation.py
│   │   ├── blast_radius.py
│   │   ├── audit.py
│   │   └── rollback.py
│   │
│   ├── models/
│   │   ├── customer.py
│   │   ├── order.py
│   │   └── operation.py
│   │
│   └── db/
│       ├── models.py
│       ├── session.py
│       └── migrations/
│
├── mock_apis/
│   ├── acme/
│   └── legacy/
│
├── tests/
│   ├── test_pagination.py
│   ├── test_rate_limit.py
│   ├── test_retry.py
│   ├── test_idempotency.py
│   ├── test_capabilities.py
│   ├── test_dry_run.py
│   ├── test_confirmation.py
│   ├── test_blast_radius.py
│   └── test_rollback.py
│
├── docker-compose.yml
├── pyproject.toml
└── README.md
```

Do not create unnecessary layers, repositories, services, or abstractions at this stage.

---

# 5. Database Design

The PostgreSQL database must contain the following tables.

## 5.1 customers

Represents the gateway's normalized customer model.

### Columns

```text
id                  UUID PRIMARY KEY
external_id         VARCHAR(100) NOT NULL
source              VARCHAR(50) NOT NULL
name                VARCHAR(255) NOT NULL
email               VARCHAR(320)
phone               VARCHAR(50)
status              VARCHAR(30) NOT NULL
created_at          TIMESTAMPTZ NOT NULL
updated_at          TIMESTAMPTZ NOT NULL
```

### Rules

- `source` identifies the upstream CRM:
  - `acme`
  - `legacy`
- `external_id` is the ID used by the upstream CRM.
- `(source, external_id)` must be unique.
- `status` should initially support:
  - `active`
  - `inactive`
  - `archived`
- Email may be nullable.
- Do not use email as the primary key.
- Add indexes on:
  - `(source, external_id)`
  - `email`
  - `status`
  - `name`

### Important concept

The internal `id` and upstream `external_id` must never be conflated.

Example:

```text
internal id:   0c1...
source:        acme
external_id:   ACME-CUST-1001
```

---

# 5.2 products

Represents normalized products that can appear in orders.

### Columns

```text
id                  UUID PRIMARY KEY
external_id         VARCHAR(100) NOT NULL
source              VARCHAR(50) NOT NULL
name                VARCHAR(255) NOT NULL
description         TEXT
unit_price          NUMERIC(12, 2) NOT NULL
currency            CHAR(3) NOT NULL
status              VARCHAR(30) NOT NULL
created_at          TIMESTAMPTZ NOT NULL
updated_at          TIMESTAMPTZ NOT NULL
```

### Rules

- `(source, external_id)` must be unique.
- `unit_price >= 0`.
- `status` initially supports:
  - `active`
  - `inactive`
- Index `(source, external_id)`.
- Index `status`.

---

# 5.3 orders

Represents normalized customer orders.

### Columns

```text
id                  UUID PRIMARY KEY
external_id         VARCHAR(100) NOT NULL
source              VARCHAR(50) NOT NULL
customer_id         UUID NOT NULL REFERENCES customers(id)
status              VARCHAR(30) NOT NULL
total_amount        NUMERIC(12, 2) NOT NULL
currency            CHAR(3) NOT NULL
created_at          TIMESTAMPTZ NOT NULL
updated_at          TIMESTAMPTZ NOT NULL
cancelled_at        TIMESTAMPTZ
```

### Rules

- `(source, external_id)` must be unique.
- `customer_id` must reference an existing customer.
- `total_amount >= 0`.
- Initial statuses:
  - `pending`
  - `confirmed`
  - `processing`
  - `shipped`
  - `delivered`
  - `cancelled`
- Do not physically delete orders.
- Cancellation must be represented by status and `cancelled_at`.
- Index:
  - `(source, external_id)`
  - `customer_id`
  - `status`
  - `created_at`

---

# 5.4 order_items

The POC needs line items so that order cancellation and impact calculations can be demonstrated realistically.

### Columns

```text
id                  UUID PRIMARY KEY
order_id            UUID NOT NULL REFERENCES orders(id)
product_id          UUID NOT NULL REFERENCES products(id)
quantity            INTEGER NOT NULL
unit_price          NUMERIC(12, 2) NOT NULL
line_total          NUMERIC(12, 2) NOT NULL
```

### Rules

- `quantity > 0`.
- `unit_price >= 0`.
- `line_total >= 0`.
- Do not cascade-delete order history accidentally.
- Add index on `order_id`.
- Add index on `product_id`.

---

# 5.5 idempotency_keys

Stores idempotency information for write operations.

### Columns

```text
id                  UUID PRIMARY KEY
key                 VARCHAR(255) NOT NULL
operation           VARCHAR(100) NOT NULL
request_hash        VARCHAR(128) NOT NULL
status              VARCHAR(30) NOT NULL
response_payload    JSONB
created_at          TIMESTAMPTZ NOT NULL
expires_at          TIMESTAMPTZ
```

### Rules

- Unique constraint on `(key, operation)`.
- Initial statuses:
  - `pending`
  - `completed`
  - `failed`
- `response_payload` may be null while an operation is pending.
- Never store OAuth tokens, API keys, passwords, or other secrets here.
- `request_hash` is a hash of normalized request data, not raw credentials.

### Required behavior later

The same:

```text
key + operation + same request
```

must return the previous result instead of executing a duplicate write.

The same key with a different request must be rejected.

Do not implement that runtime behavior yet unless explicitly asked.

---

# 5.6 operations

Tracks every potentially mutating operation.

### Columns

```text
id                      UUID PRIMARY KEY
operation_type          VARCHAR(100) NOT NULL
actor                   VARCHAR(255) NOT NULL
target_type             VARCHAR(100) NOT NULL
target_id               UUID
status                  VARCHAR(40) NOT NULL
dry_run                 BOOLEAN NOT NULL DEFAULT TRUE
confirmation_required   BOOLEAN NOT NULL DEFAULT TRUE
confirmed               BOOLEAN NOT NULL DEFAULT FALSE
before_state            JSONB
after_state             JSONB
metadata                JSONB
created_at              TIMESTAMPTZ NOT NULL
confirmed_at            TIMESTAMPTZ
completed_at            TIMESTAMPTZ
expires_at              TIMESTAMPTZ
```

### Initial statuses

```text
pending
dry_run
awaiting_confirmation
confirmed
executing
completed
failed
rolled_back
expired
rejected
```

### Rules

- Writes should normally begin as dry-run operations.
- Store `before_state` before a mutating operation where possible.
- Store `after_state` after successful mutation.
- `metadata` may contain safe operational metadata.
- Never store secrets.
- An operation must have an expiration time for confirmation workflows.

---

# 5.7 audit_logs

Immutable operational audit trail.

### Columns

```text
id                  UUID PRIMARY KEY
operation_id        UUID REFERENCES operations(id)
actor               VARCHAR(255) NOT NULL
tool_name           VARCHAR(255) NOT NULL
action              VARCHAR(100) NOT NULL
target_type         VARCHAR(100)
target_id           UUID
arguments_hash      VARCHAR(128)
result              VARCHAR(50) NOT NULL
metadata            JSONB
created_at          TIMESTAMPTZ NOT NULL
```

### Rules

- Audit records are append-only.
- Do not expose an UPDATE or DELETE path for audit logs.
- Do not store:
  - API keys
  - OAuth tokens
  - passwords
  - authorization headers
  - unnecessary sensitive personal data
- `arguments_hash` should be deterministic.
- Add indexes on:
  - `operation_id`
  - `actor`
  - `tool_name`
  - `created_at`
  - `(target_type, target_id)`

---

# 5.8 capabilities

Represents what each upstream connector can actually do.

### Columns

```text
id                  UUID PRIMARY KEY
source              VARCHAR(50) NOT NULL
capability          VARCHAR(100) NOT NULL
enabled             BOOLEAN NOT NULL DEFAULT TRUE
metadata            JSONB
created_at          TIMESTAMPTZ NOT NULL
updated_at          TIMESTAMPTZ NOT NULL
```

### Initial capabilities

Use capability names such as:

```text
customer.read
customer.search
customer.write
order.read
order.create
order.cancel
```

### Rules

- Unique constraint on `(source, capability)`.
- Add index on `source`.
- This table will later power capability discovery.

---

# 5.9 connector_state

Tracks upstream connector reliability state.

### Columns

```text
source                  VARCHAR(50) PRIMARY KEY
rate_limit              INTEGER
requests_remaining     INTEGER
reset_at                TIMESTAMPTZ
last_error              TEXT
last_error_at           TIMESTAMPTZ
consecutive_failures    INTEGER NOT NULL DEFAULT 0
updated_at              TIMESTAMPTZ NOT NULL
```

### Rules

- One row per connector.
- Initial sources:
  - `acme`
  - `legacy`
- This table is state, not historical logging.
- Historical events belong in application logs or future telemetry tables.

---

# 6. Source Semantics

The seed data must represent two deliberately different upstream CRM systems.

## Acme

```text
source = acme
```

Characteristics to simulate later:

- Cursor-based pagination
- Higher rate limit
- More complete write capabilities
- Consistent API
- Example rate limit: 100 requests/minute

Capabilities:

```text
customer.read
customer.search
customer.write
order.read
order.create
order.cancel
```

## Legacy

```text
source = legacy
```

Characteristics to simulate later:

- Page-number pagination
- Lower rate limit
- More limited write capabilities
- Legacy schema differences
- Example rate limit: 20 requests/minute

Capabilities:

```text
customer.read
customer.search
customer.write
order.read
order.create
```

Do NOT enable:

```text
order.cancel
```

for Legacy.

This difference is intentional and will be used for Week 4 capability-discovery testing.

---

# 7. Seed Data Requirements

Create deterministic, repeatable seed data.

Running the seed command twice must not create duplicate records.

Use deterministic UUID generation or another deterministic strategy so that references remain stable between seed runs.

Do not generate random data on every run.

---

## 7.1 Customers

Seed at least:

### Acme

- 10 normal active customers
- 3 inactive customers
- 2 customers with the same name but different external IDs
- 1 customer with no phone
- 1 customer with no email
- 1 customer whose email matches a Legacy customer but belongs to a different source

### Legacy

- 10 normal active customers
- 3 inactive customers
- 2 customers with schema-equivalent information but different external IDs from Acme
- 1 customer with missing phone
- 1 customer with missing email

Total target:

```text
at least 35 customers
```

Use realistic but obviously fake data.

Do NOT use real people's personal information.

---

# 8. Large Dataset for Blast-Radius Testing

The POC must include a way to seed a larger inactive-customer dataset.

Create a seed configuration such as:

```text
BULK_INACTIVE_CUSTOMERS=150
```

The default development seed should create enough records to test:

```text
bulk_update_customers(status=inactive)
```

and trigger a blast-radius threshold.

Recommended:

```text
150 inactive customers
```

This allows the application later to demonstrate:

```text
150 records matched
maximum safe automatic mutation = 100
operation blocked
```

Do not hard-code 150 throughout the application.

The seed script may use a configurable count.

---

# 9. Products

Seed at least 10 products distributed between Acme and Legacy.

Include:

- cheap products
- medium-priced products
- expensive products
- active products
- inactive products

Example product categories:

```text
Laptop Stand
Mechanical Keyboard
USB-C Hub
Monitor
Wireless Mouse
Headset
Webcam
Docking Station
Office Chair
External SSD
```

Use fictional brands.

---

# 10. Orders

Seed at least 30 orders.

Distribution:

```text
pending
confirmed
processing
shipped
delivered
cancelled
```

Ensure:

- some customers have multiple orders
- some customers have no orders
- some orders contain multiple line items
- at least 5 orders have high values
- at least 3 orders are cancellable
- at least 3 orders are already cancelled
- at least 2 orders are delivered and therefore should not be cancelled later
- orders exist in both `acme` and `legacy`

This is required for later safe-write and blast-radius testing.

---

# 11. Connector State Seed

Seed:

```text
acme:
    rate_limit = 100
    requests_remaining = 100
    last_error = null
    consecutive_failures = 0

legacy:
    rate_limit = 20
    requests_remaining = 20
    last_error = null
    consecutive_failures = 0
```

`reset_at` should be based on the current UTC time plus one minute.

Do not treat this seeded value as authoritative runtime state later.

---

# 12. Capability Seed

Seed exactly the following initial capability matrix:

| Source | Capability | Enabled |
|---|---|---|
| acme | customer.read | true |
| acme | customer.search | true |
| acme | customer.write | true |
| acme | order.read | true |
| acme | order.create | true |
| acme | order.cancel | true |
| legacy | customer.read | true |
| legacy | customer.search | true |
| legacy | customer.write | true |
| legacy | order.read | true |
| legacy | order.create | true |
| legacy | order.cancel | false |

---

# 13. Optional Seed Data for Idempotency / Operations / Audit

Keep these minimal.

Seed:

### One completed idempotency record

```text
key:
seed-create-order-001

operation:
create_order

status:
completed
```

Use a fake response payload referencing an existing seeded order.

### One completed operation

Represent a historical, harmless operation such as:

```text
update_customer
```

with:

```text
dry_run = false
confirmed = true
status = completed
```

### One corresponding audit log

This gives developers something to inspect immediately.

Do not seed failed or destructive operations unless explicitly requested.

---

# 14. Seed Script Requirements

Create:

```text
app/db/seed.py
```

and a thin executable wrapper:

```text
scripts/seed.py
```

The seed process must:

1. Connect using the configured PostgreSQL URL.
2. Run inside a transaction.
3. Insert data deterministically.
4. Be safe to run repeatedly.
5. Avoid duplicates.
6. Roll back the entire seed if any required insert fails.
7. Print a concise summary.

Example output:

```text
Database seed complete.

Customers: 185
Products: 10
Orders: 30
Order items: 72
Capabilities: 12
Connector states: 2
Idempotency records: 1
Operations: 1
Audit logs: 1
```

Do not print secrets.

---

# 15. Configuration

Create or update:

```text
.env.example
```

Use:

```env
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/crm_gateway
BULK_INACTIVE_CUSTOMERS=150
```

Do not commit `.env`.

The actual `.env` file must be ignored by Git.

If the project already uses a different settings pattern, preserve it rather than introducing a second configuration system.

---

# 16. Docker PostgreSQL

Create `docker-compose.yml` only if one does not already exist.

Use PostgreSQL with:

```text
database: crm_gateway
username: postgres
password: postgres
port: 5432
```

For local development this is acceptable.

Do not use production credentials.

Add a named volume so the database survives container restarts.

Include a health check.

---

# 17. Alembic

Configure Alembic for the SQLAlchemy models.

Create the initial migration containing:

1. customers
2. products
3. orders
4. order_items
5. idempotency_keys
6. operations
7. audit_logs
8. capabilities
9. connector_state

The migration must create:

- foreign keys
- unique constraints
- indexes
- check constraints where useful

Do not depend on `Base.metadata.create_all()` as the application's migration mechanism.

`create_all()` may be used in isolated tests if appropriate, but the project database must be migration-driven.

---

# 18. Required Database Commands

The final project should support commands equivalent to:

```bash
uv run alembic upgrade head
```

and:

```bash
uv run python scripts/seed.py
```

If the repository already has a CLI convention, follow that convention.

Do not invent a complicated command framework just for this.

---

# 19. Tests

Create database tests covering at minimum:

### Test 1 — customer uniqueness

Verify that:

```text
(source, external_id)
```

cannot be duplicated.

### Test 2 — order/customer relationship

Verify that an order cannot reference a nonexistent customer.

### Test 3 — order item relationship

Verify that an order item references valid orders/products.

### Test 4 — capability uniqueness

Verify:

```text
(source, capability)
```

is unique.

### Test 5 — idempotency uniqueness

Verify:

```text
(key, operation)
```

is unique.

### Test 6 — seed repeatability

Run the seed twice and verify the total row counts do not double.

### Test 7 — blast-radius seed

Verify the configured inactive-customer count exists.

---

# 20. Data Integrity Rules

Prefer constraints such as:

```text
CHECK(quantity > 0)
CHECK(unit_price >= 0)
CHECK(total_amount >= 0)
```

where appropriate.

Use foreign keys for relationships.

Do not rely entirely on Python validation.

The database should protect itself from obvious invalid states.

---

# 21. Do NOT build yet

Do not implement any of the following in this task:

- MCP tools
- MCP resources
- MCP prompts
- MCP client
- Claude integration
- OAuth
- API-key authentication
- retry logic
- rate-limit algorithms
- pagination adapters
- mock upstream REST servers
- confirmation workflow
- rollback workflow
- LLM integration
- agent logic
- vector databases
- RAG
- LangChain
- LangGraph

Those are subsequent tasks.

The only exception is creating database structures specifically needed to support those later features.

---

# 22. Quality Requirements

Before declaring the database bootstrap complete, run:

```bash
uv run alembic upgrade head
uv run python scripts/seed.py
```

Then run the test suite:

```bash
uv run pytest
```

Also run the project's configured lint/type-check commands if they exist.

The implementation must:

- have no hard-coded absolute paths
- have no secrets in source code
- have no `pip` commands
- have no deprecated MCP APIs
- use Python 3.12+ syntax/features where appropriate
- use type hints
- use async SQLAlchemy database access
- use deterministic seed data
- be repeatable
- be easy to delete/recreate locally

---

# 23. Definition of Done

The database foundation is complete only when all of these are true:

- [ ] PostgreSQL starts through Docker Compose.
- [ ] SQLAlchemy models exist for all nine required tables.
- [ ] Alembic initial migration exists.
- [ ] `uv run alembic upgrade head` succeeds on a clean database.
- [ ] Seed script succeeds on a clean database.
- [ ] Seed script can be executed repeatedly without duplicates.
- [ ] At least 35 normal customers exist.
- [ ] At least 150 inactive customers exist for blast-radius testing.
- [ ] At least 10 products exist.
- [ ] At least 30 orders exist.
- [ ] Orders have realistic line items.
- [ ] Both `acme` and `legacy` sources are represented.
- [ ] Capability differences between Acme and Legacy are represented.
- [ ] Connector state is seeded.
- [ ] Idempotency table is seeded with one harmless example.
- [ ] Operations table is seeded with one harmless completed example.
- [ ] Audit log contains the corresponding example.
- [ ] Foreign keys work.
- [ ] Unique constraints work.
- [ ] Check constraints work.
- [ ] Database tests pass.
- [ ] No secrets are committed.
- [ ] No pip usage exists in project instructions or scripts.
- [ ] No deprecated MCP APIs are introduced.

---

# 24. Implementation Philosophy

Keep the implementation boring and explicit.

Prefer:

```python
class Customer(Base):
    ...
```

over complicated generic model factories.

Prefer:

```python
async def seed_customers(session: AsyncSession) -> None:
    ...
```

over one giant seed function.

Prefer deterministic helper functions:

```python
def deterministic_uuid(namespace: str, value: str) -> UUID:
    ...
```

over random UUIDs in seed logic.

Prefer database constraints over comments saying:

> "This should be unique."

Prefer migrations over automatic schema creation.

Do not over-engineer the repository.

The goal is to establish a clean database foundation that the later Week 4–5 MCP reliability and safe-write layers can build on.

---

# 25. Copilot Execution Order

Implement in exactly this order:

1. Inspect the existing repository.
2. Inspect existing `pyproject.toml`, `.gitignore`, configuration, and database code.
3. Do not overwrite existing working infrastructure unnecessarily.
4. Configure PostgreSQL connection.
5. Add SQLAlchemy async engine/session.
6. Create the declarative base.
7. Create all nine models.
8. Add relationships and constraints.
9. Configure Alembic.
10. Generate the initial migration.
11. Create Docker Compose PostgreSQL if missing.
12. Implement deterministic seed helpers.
13. Implement customer/product/order/order-item seed data.
14. Implement capabilities and connector-state seed data.
15. Implement minimal idempotency/operation/audit seed data.
16. Implement repeat-safe seed execution.
17. Add database tests.
18. Run migration from an empty database.
19. Run seed.
20. Run seed again.
21. Verify row counts remain stable.
22. Run tests.
23. Fix all errors.
24. Provide a concise summary of files changed and commands that were run.

Do not proceed into MCP tool/resource/prompt implementation after completing this task.

---

# 26. Important Current MCP Reference

When MCP implementation begins later, use these as authoritative references:

- MCP specification: https://modelcontextprotocol.io
- Official Python SDK: https://github.com/modelcontextprotocol/python-sdk
- Python SDK documentation: https://py.sdk.modelcontextprotocol.io/

The current official Python SDK documentation is for the v2 stable release line. Do not copy older v1 tutorials that use APIs removed in v2.

For MCP-specific questions, prefer the official documentation over blog posts, YouTube tutorials, or stale code examples.

---

## Final instruction to Copilot

**Start by inspecting the repository. Then implement only the database foundation described above. Do not ask for unnecessary confirmation. Make reasonable choices consistent with the existing project. If an existing implementation conflicts with these instructions, preserve working code where possible and explain the conflict rather than blindly replacing it.**
