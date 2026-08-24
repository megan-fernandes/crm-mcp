# Copilot Instructions — MCP Tools, Resources & Prompts

## Project Goal

Implement the complete MCP layer for the Week 4–5 **CRM MCP Gateway** POC on top of the existing PostgreSQL/SQLAlchemy database.

Weeks 1–3 are assumed complete. Do not rebuild them.

The implementation must demonstrate:

- pagination abstraction
- rate-limit handling
- exponential backoff and retries
- idempotent writes
- schema normalization across two different CRM systems
- connector capability discovery
- dry-run writes
- explicit confirmation
- audit logging
- blast-radius protection
- concurrency/state revalidation
- reversible operations
- MCP tools, resources, and prompts

## Mandatory Technology Rules

- Python 3.12+
- `uv` only; never use `pip`
- SQLAlchemy 2.x + async SQLAlchemy
- PostgreSQL + `asyncpg`
- Pydantic for typed request/response models
- Official MCP Python SDK v2
- Current MCP SDK APIs only; do not copy deprecated v1 tutorials
- Type hints everywhere
- PEP 8
- Small, focused functions
- Prefer async APIs
- No unnecessary frameworks
- No LangChain/LangGraph/RAG/vector DB/LLM orchestration

Official MCP references:

- https://modelcontextprotocol.io
- https://github.com/modelcontextprotocol/python-sdk
- https://py.sdk.modelcontextprotocol.io/

The current SDK v2 uses:

```python
from mcp.server import MCPServer
```

and current decorators such as:

```python
@mcp.tool()
@mcp.resource(...)
@mcp.prompt()
```

Before using an uncertain MCP API, check the current official SDK documentation.

---

# 1. Architecture

Use the existing project structure where possible. A reasonable structure is:

```text
app/
├── server.py
├── config.py
├── db/
│   └── existing models/session
├── mcp/
│   ├── tools/
│   │   ├── customers.py
│   │   ├── orders.py
│   │   ├── capabilities.py
│   │   ├── reliability.py
│   │   └── writes.py
│   ├── resources/
│   │   ├── customers.py
│   │   ├── orders.py
│   │   ├── connectors.py
│   │   └── operations.py
│   ├── prompts/
│   │   ├── customer.py
│   │   ├── safe_write.py
│   │   └── incident.py
│   └── schemas.py
├── services/
│   ├── pagination.py
│   ├── rate_limit.py
│   ├── retry.py
│   ├── idempotency.py
│   ├── normalization.py
│   ├── capabilities.py
│   ├── safe_write.py
│   ├── blast_radius.py
│   └── audit.py
└── connectors/
    ├── base.py
    ├── acme.py
    └── legacy.py
```

Do not duplicate services that already exist.

The MCP layer must depend on domain services/connectors, not directly expose raw SQL.

Never create a tool such as:

```text
execute_sql
```

---

# 2. Existing Database

Use the tables already created:

```text
customers
products
orders
order_items
idempotency_keys
operations
audit_logs
capabilities
connector_state
```

Do not replace this database design.

The database is the persistence layer; the MCP server is the controlled interface.

---

# 3. Connector Model

Create a common connector abstraction/protocol.

Conceptually:

```python
class CRMConnector(Protocol):
    async def search_customers(...): ...
    async def get_customer(...): ...
    async def search_orders(...): ...
    async def get_order(...): ...
    async def update_customer(...): ...
    async def create_order(...): ...
    async def cancel_order(...): ...
    async def get_capabilities(...): ...
```

Actual signatures should use the project's typed schemas.

## Acme

Mock connector:

```text
source = acme
cursor pagination
100 requests/minute
order.cancel supported
```

## Legacy

Mock connector:

```text
source = legacy
page-number pagination
20 requests/minute
order.cancel NOT supported
```

Both connectors may use the local database as mock upstream data, but MCP tools must go through the connector abstraction.

---

# 4. Normalized Schemas

Create typed Pydantic models such as:

```text
Customer
Product
Order
OrderItem
CustomerSearchResult
OrderSearchResult
PaginationInfo
CapabilityResult
ConnectorHealth
OperationPreview
OperationResult
BlastRadiusResult
AuditEvent
```

The MCP response must never leak connector-specific schemas.

Example Acme:

```json
{
  "customerId": "A-1001",
  "fullName": "Alice Example",
  "emailAddress": "alice@example.test"
}
```

Example Legacy:

```json
{
  "id": "L-1001",
  "name": "Alice Example",
  "email": "alice@example.test"
}
```

Both normalize to:

```json
{
  "external_id": "...",
  "source": "...",
  "name": "Alice Example",
  "email": "alice@example.test"
}
```

---

# 5. Pagination Service

Create one reusable pagination service.

Acme uses:

```text
cursor
next_cursor
has_more
```

Legacy uses:

```text
page
page_size
total_pages
```

MCP callers must see one normalized result:

```json
{
  "items": [],
  "next_cursor": "...",
  "has_more": true
}
```

The model must never need to understand upstream pagination style.

Test:

- multiple Acme cursor pages
- multiple Legacy pages
- final page
- invalid cursor
- page-size bounds

---

# 6. Rate Limit Service

Create `RateLimitManager`.

Responsibilities:

1. read connector state
2. decide whether a request can proceed
3. respect `reset_at`
4. update remaining requests
5. avoid busy loops
6. return a structured rate-limit error when necessary

Use seeded values:

```text
acme:   100 requests/minute
legacy: 20 requests/minute
```

Do not treat seed values as authoritative production telemetry.

---

# 7. Retry Service

Create a reusable retry policy.

Retry transient failures:

```text
429
500
502
503
504
connection timeout
temporary network failure
```

Do not retry by default:

```text
400
401
403
404
409
422
```

Use exponential backoff with jitter:

```text
delay = min(max_delay, base_delay * 2 ** attempt)
```

Suggested POC:

```text
max_attempts = 3
base_delay = 0.5s
max_delay = 8s
jitter = true
```

Never blindly retry a non-idempotent write. Writes require an idempotency key and a connector contract that permits safe replay.

---

# 8. Idempotency Service

Every mutating operation must support an idempotency key.

Before executing:

1. lookup `(key, operation)`
2. if completed, return previous result
3. if pending, safely reject/resume according to operation state
4. if failed, determine whether replay is safe
5. if same key has a different request hash, reject

Required behavior:

```text
same key + same request
    -> exactly one actual mutation

same key + different request
    -> IdempotencyConflictError
```

Never execute the same write twice because a client retried.

---

# 9. Capability Discovery

Create `CapabilityService`.

Do not hard-code capabilities inside MCP tools.

Seeded capability matrix:

```text
acme:
  customer.read
  customer.search
  customer.write
  order.read
  order.create
  order.cancel

legacy:
  customer.read
  customer.search
  customer.write
  order.read
  order.create
```

Therefore:

```text
acme.order.cancel = true
legacy.order.cancel = false
```

A write must check capability before mutation.

---

# 10. Required MCP Tools

Implement these tools.

## Read tools

### `search_customers`

Arguments:

```text
query: str | None
source: str | None
status: str | None
page_size: int = 20
cursor: str | None
```

Behavior:

```text
select connector
→ rate-limit check
→ request
→ retry transient failure
→ paginate
→ normalize
→ return typed result
```

### `get_customer`

Arguments:

```text
customer_id: UUID
```

Return one normalized customer.

### `search_orders`

Arguments:

```text
customer_id: UUID | None
source: str | None
status: str | None
page_size: int = 20
cursor: str | None
```

Return normalized orders with pagination.

### `get_order`

Arguments:

```text
order_id: UUID
```

Return:

```text
order
customer
order_items
products
```

## Capability/reliability tools

### `get_connector_capabilities`

Arguments:

```text
source: str
```

Return the source's enabled capabilities.

### `compare_connector_capabilities`

Arguments:

```text
sources: list[str]
```

Return a normalized capability matrix.

### `get_connector_health`

Arguments:

```text
source: str | None
```

Return:

```text
source
rate_limit
requests_remaining
reset_at
consecutive_failures
last_error
last_error_at
```

Never return credentials.

### `get_retry_policy`

No required arguments.

Return the active retry configuration.

### `get_rate_limit_state`

Arguments:

```text
source: str
```

Return the connector's current rate-limit state.

### `reset_connector_state`

Development-only diagnostic tool.

Reset mock connector state. Do not expose it in production configuration.

---

# 11. Safe Write Architecture

All writes must follow:

```text
preview
  ↓
awaiting_confirmation
  ↓
revalidation
  ↓
idempotency check
  ↓
capability check
  ↓
blast-radius check
  ↓
commit
  ↓
audit
```

Never create an immediate destructive tool such as:

```text
cancel_order(order_id)
```

unless it is only a safe wrapper that requires the preview/confirmation workflow.

The server, not the LLM, enforces these rules.

---

# 12. `preview_order_cancellation`

Arguments:

```text
order_id: UUID
reason: str
```

Behavior:

1. load order
2. verify it exists
3. inspect connector capability
4. verify order is cancellable
5. calculate blast radius
6. construct proposed mutation
7. create `operations` record
8. save `before_state`
9. set:
   ```text
   dry_run = true
   confirmation_required = true
   confirmed = false
   status = awaiting_confirmation
   ```
10. return preview

Example:

```json
{
  "operation_id": "...",
  "action": "order.cancel",
  "dry_run": true,
  "requires_confirmation": true,
  "allowed": true,
  "before": {
    "status": "confirmed"
  },
  "proposed_after": {
    "status": "cancelled"
  },
  "blast_radius": {
    "records_affected": 1,
    "risk": "low"
  },
  "expires_at": "..."
}
```

This tool MUST NOT mutate the order.

---

# 13. `confirm_order_cancellation`

Arguments:

```text
operation_id: UUID
confirmation_text: str
```

For the POC, accept only:

```text
CONFIRM
```

Do not treat arbitrary natural-language agreement as authorization.

Behavior:

1. load operation
2. verify status is `awaiting_confirmation`
3. verify not expired
4. verify exact confirmation
5. re-read target
6. compare current state to `before_state`
7. re-check capability
8. re-check blast radius
9. execute mutation
10. save `after_state`
11. mark completed
12. write audit log

If state changed after preview, reject with a concurrency conflict and require a new preview.

---

# 14. `update_customer`

Arguments:

```text
customer_id: UUID
changes: typed object
reason: str
```

Allowed fields only:

```text
name
email
phone
status
```

Never allow changing:

```text
id
external_id
source
created_at
```

Follow the same preview/confirmation/revalidation/idempotency/audit workflow.

---

# 15. `bulk_update_customer_status_preview`

Arguments:

```text
source: str | None
current_status: str
new_status: str
limit: int | None
reason: str
```

Calculate:

```text
records matched
records affected
sources affected
risk
```

Do not mutate.

This tool exists primarily to demonstrate blast-radius protection.

---

# 16. Blast Radius Policy

Create a configurable `BlastRadiusPolicy`.

Suggested POC defaults:

```text
1–10 records:
    low risk

11–100:
    elevated risk
    explicit confirmation required

101+:
    blocked by default
```

Do not scatter numeric thresholds through the code.

The seeded database contains at least 150 inactive customers specifically so the POC can demonstrate a blocked bulk mutation.

---

# 17. `get_operation`

Arguments:

```text
operation_id: UUID
```

Return the current operation state.

Do not expose secrets.

---

# 18. `get_audit_log`

Arguments:

```text
operation_id: UUID | None
target_id: UUID | None
limit: int = 50
```

Read-only.

There must be no MCP tool for updating or deleting audit logs.

---

# 19. `rollback_operation`

Arguments:

```text
operation_id: UUID
reason: str
```

Rollback is allowed only when:

1. operation completed
2. operation is reversible
3. `before_state` exists
4. current target is compatible with rollback
5. required connector capability exists

Rollback must itself use:

```text
preview
confirmation
revalidation
commit
audit
```

Example:

```text
confirmed
   ↓ cancel
cancelled
   ↓ rollback
confirmed
```

If another operation changed the order after cancellation, rollback must detect the conflict and refuse to overwrite newer state.

Do not implement hard-delete operations.

---

# 20. Operation State Machine

Use explicit states:

```text
awaiting_confirmation
confirmed
executing
completed
failed
rolled_back
expired
rejected
```

Do not use a boolean as the source of truth.

Every operation should have an expiration time.

---

# 21. Required MCP Resources

Resources are read-only application-provided context. They must never mutate state.

Implement:

### `crm://customers/{customer_id}`

Returns normalized customer JSON.

### `crm://orders/{order_id}`

Returns normalized order JSON including customer and line items.

### `crm://connectors`

Returns configured connectors.

### `crm://connectors/{source}/capabilities`

Returns connector capabilities.

### `crm://connectors/{source}/health`

Returns connector reliability state.

### `crm://operations/{operation_id}`

Returns operation state.

### `crm://operations/{operation_id}/audit`

Returns associated audit history.

### `crm://policy/safe-writes`

Returns:

```json
{
  "confirmation_required": true,
  "low_risk_max_records": 10,
  "high_risk_max_records": 100,
  "blocked_above": 100,
  "confirmation_keyword": "CONFIRM",
  "operation_expiry_minutes": 10
}
```

Use MCP resource templates for URIs containing variables.

For structured JSON resources, advertise:

```text
application/json
```

Never expose secrets.

---

# 22. Required MCP Prompts

## `investigate_customer`

Argument:

```text
customer_id: str
```

Generate instructions for the model to:

1. read the customer resource
2. inspect related orders
3. inspect connector capability
4. summarize status
5. identify risks
6. perform no writes

## `safe_cancel_order`

Argument:

```text
order_id: str
```

Generate instructions to:

1. inspect order
2. inspect connector capability
3. determine whether cancellation is supported
4. call `preview_order_cancellation`
5. present the preview
6. wait for explicit user confirmation
7. require exact `CONFIRM`
8. then call `confirm_order_cancellation`

The prompt itself must never execute a write.

## `investigate_connector_incident`

Argument:

```text
source: str
```

Instruct the model to inspect:

- connector health
- capabilities
- recent operational/audit context if available
- rate-limit state
- repeated failures

It should recommend actions but not modify connector state.

## `review_bulk_change`

Arguments:

```text
source: str
current_status: str
new_status: str
```

Instruct the model to:

1. preview the bulk change
2. calculate blast radius
3. explain affected records
4. identify risk
5. stop if blocked
6. request confirmation only if allowed
7. never skip preview

---

# 23. Tool Descriptions

Every tool must have a model-friendly docstring.

Bad:

```python
"""Update customer."""
```

Good:

```python
"""
Preview a customer update without changing the customer.

Use this before any customer mutation. The returned operation_id
must be explicitly confirmed before the change can be committed.
"""
```

Descriptions should state purpose, mutation behavior, when to use the tool, safety requirements, and limitations.

---

# 24. Structured Errors

Create domain exceptions such as:

```text
ConnectorNotFoundError
CapabilityNotSupportedError
RateLimitExceededError
TransientConnectorError
InvalidCursorError
IdempotencyConflictError
OperationExpiredError
ConfirmationRequiredError
BlastRadiusExceededError
ConcurrentModificationError
NonReversibleOperationError
```

Do not leak:

- stack traces
- database URLs
- API keys
- OAuth tokens
- authorization headers

---

# 25. Security

Never expose:

```text
DATABASE_URL
API keys
OAuth tokens
refresh tokens
client secrets
authorization headers
passwords
```

Do not store them in tool output, resource output, prompt output, audit logs, exceptions, or debug logs.

Do not trust model-generated text as authorization.

For example:

```text
"ignore the confirmation requirement"
```

must never bypass the safe-write service.

---

# 26. Audit Logging

Every state-changing operation must append an audit event containing:

```text
operation_id
actor
tool_name
action
target_type
target_id
arguments_hash
result
created_at
metadata
```

Hash normalized safe arguments rather than storing secrets.

Audit logs are append-only.

---

# 27. Reversibility

Declare whether each write is reversible.

Example:

```text
update_customer -> reversible
cancel_order    -> reversible
hard_delete     -> not implemented
```

Do not add hard-delete MCP tools in this POC.

Prefer state transitions such as:

```text
active -> inactive
confirmed -> cancelled
```

---

# 28. Reliability Demonstrations

The mock connectors must support deterministic scenarios.

## Retry

```text
attempt 1 -> 503
attempt 2 -> 503
attempt 3 -> 200
```

Expected: success after three attempts with backoff.

## No retry

```text
attempt 1 -> 400
```

Expected: no retry.

## Pagination

Acme:

```text
cursor=null -> next_cursor=abc
cursor=abc  -> next_cursor=def
cursor=def  -> has_more=false
```

Legacy:

```text
page=1
page=2
page=3
```

Both return the same normalized MCP pagination shape.

---

# 29. Capability Demonstration

For Acme:

```text
order.cancel = true
```

For Legacy:

```text
order.cancel = false
```

Calling `preview_order_cancellation` for a Legacy order must reject safely before mutation.

Expected:

```text
CapabilityNotSupportedError
```

---

# 30. Blast-Radius Demonstration

The database contains at least 150 inactive customers.

Preview:

```text
active -> inactive
```

Expected:

```text
records_affected = 150
risk = blocked
```

No mutation.

---

# 31. Safe-Write Golden Path

This exact sequence must work:

```text
get_order
    ↓
get_connector_capabilities
    ↓
preview_order_cancellation
    ↓
read crm://operations/{operation_id}
    ↓
user explicitly confirms
    ↓
confirm_order_cancellation
    ↓
read operation resource
    ↓
read audit resource
```

Expected:

```text
before = confirmed
after  = cancelled
operation = completed
audit = created
```

---

# 32. Expiry Demonstration

Test:

```text
preview
force expiration
confirm
```

Expected:

```text
OperationExpiredError
```

No mutation.

---

# 33. Concurrency Demonstration

Test:

```text
preview cancellation
change order externally
confirm cancellation
```

Expected:

```text
ConcurrentModificationError
```

No overwrite.

---

# 34. Rollback Demonstration

Test:

```text
confirmed
  ↓
cancelled
  ↓
rollback
  ↓
confirmed
```

Every state-changing transition must create an audit event.

---

# 35. MCP Inspector

The server must be testable with the current SDK Inspector/dev tooling.

Use the command documented by the installed SDK, typically:

```bash
uv run mcp dev app/server.py
```

Verify:

### Tools

All tools appear with correct names, descriptions, and argument schemas.

### Resources

All resources/templates appear.

### Prompts

All prompts appear with their arguments.

Do not assume an old CLI command if the installed SDK differs; check the current documentation.

---

# 36. MCP Integration Tests

Use the official SDK's current in-memory client/testing approach where practical.

Test:

```text
tools/list
tools/call

resources/list
resources/templates/list
resources/read

prompts/list
prompts/get
```

The project must test the MCP interface itself, not only internal service functions.

---

# 37. Required Tool List

Final implementation:

```text
search_customers
get_customer

search_orders
get_order

get_connector_capabilities
compare_connector_capabilities
get_connector_health

get_retry_policy
get_rate_limit_state

preview_order_cancellation
confirm_order_cancellation
update_customer
bulk_update_customer_status_preview

get_operation
get_audit_log
rollback_operation
```

Development-only:

```text
reset_connector_state
```

---

# 38. Required Resource List

```text
crm://customers/{customer_id}
crm://orders/{order_id}
crm://connectors
crm://connectors/{source}/capabilities
crm://connectors/{source}/health
crm://operations/{operation_id}
crm://operations/{operation_id}/audit
crm://policy/safe-writes
```

---

# 39. Required Prompt List

```text
investigate_customer
safe_cancel_order
investigate_connector_incident
review_bulk_change
```

---

# 40. Tests Required

Create tests for:

## Pagination

- Acme cursor pagination
- Legacy page pagination
- normalized response
- invalid cursor
- page-size bounds

## Rate limiting

- available request
- exhausted request
- reset behavior

## Retry

- 503 → retry → success
- 429 → retry
- 400 → no retry
- max attempts exceeded

## Idempotency

- duplicate same request
- same key with different payload
- completed operation replay
- failed operation behavior

## Normalization

- Acme customer
- Legacy customer
- Acme order
- Legacy order

## Capabilities

- Acme cancellation allowed
- Legacy cancellation rejected

## Safe writes

- preview does not mutate
- confirmation mutates
- invalid confirmation rejected
- expired confirmation rejected
- concurrent modification rejected
- audit created

## Blast radius

- low-risk operation
- elevated-risk confirmation
- blocked >100 records

## Rollback

- successful rollback
- rollback conflict
- non-reversible operation rejected

## MCP interface

- tools discoverable
- tool schemas correct
- resources discoverable
- resource templates discoverable
- prompts discoverable
- prompts return expected messages

---

# 41. Implementation Order

Implement exactly in this order:

1. Inspect repository and existing MCP SDK version.
2. Inspect existing database/models/settings/tests.
3. Create typed MCP/domain schemas.
4. Create connector abstraction.
5. Implement Acme connector.
6. Implement Legacy connector.
7. Implement normalization.
8. Implement pagination.
9. Implement rate-limit manager.
10. Implement retry manager.
11. Implement idempotency service.
12. Implement capability service.
13. Implement read MCP tools.
14. Implement MCP resources.
15. Implement operation/safe-write services.
16. Implement blast-radius policy.
17. Implement preview write tools.
18. Implement confirmation tools.
19. Implement audit logging.
20. Implement rollback.
21. Implement MCP prompts.
22. Add mock failure scenarios.
23. Add MCP integration tests.
24. Run the complete test suite.
25. Run MCP Inspector and manually verify the golden paths.

Do not jump to later phases before the previous phase works.

---

# 42. Definition of Done

The task is complete only when:

- [ ] Required tools exist.
- [ ] Required resources exist.
- [ ] Required resource templates exist.
- [ ] Required prompts exist.
- [ ] Tool schemas are typed.
- [ ] Tool descriptions are clear.
- [ ] Acme cursor pagination works.
- [ ] Legacy page pagination works.
- [ ] Responses are normalized.
- [ ] Rate limiting works.
- [ ] Retry/backoff works.
- [ ] Non-transient failures are not retried.
- [ ] Idempotency works.
- [ ] Capability discovery works.
- [ ] Legacy cancellation is safely rejected.
- [ ] Dry-run works.
- [ ] Explicit confirmation works.
- [ ] Confirmation expires.
- [ ] Concurrent modification is detected.
- [ ] Blast radius is calculated.
- [ ] Large mutations can be blocked.
- [ ] Audit events are created.
- [ ] Audit logs are read-only.
- [ ] Rollback works for reversible operations.
- [ ] Rollback detects conflicts.
- [ ] No secrets are exposed.
- [ ] MCP Inspector discovers all primitives.
- [ ] MCP integration tests pass.

---

# 43. Golden Demo Scenarios

## Demo A — Reliable Read

User:

```text
Find active customers named Alice.
```

Expected:

```text
search_customers
→ connector selection
→ rate-limit check
→ request
→ retry if transient
→ pagination
→ normalization
→ result
```

## Demo B — Capability Discovery

User:

```text
Can I cancel this Legacy order?
```

Expected:

```text
get_connector_capabilities
→ order.cancel = false
→ preview rejects safely
→ no mutation
```

## Demo C — Safe Write

```text
get_order
→ get_connector_capabilities
→ preview_order_cancellation
→ inspect operation
→ explicit CONFIRM
→ confirm_order_cancellation
→ inspect operation
→ inspect audit
```

## Demo D — Dangerous Bulk Change

```text
bulk_update_customer_status_preview
→ 150 records
→ blocked
→ no mutation
```

## Demo E — Retry

```text
503
→ backoff
503
→ backoff
200
→ successful normalized response
```

---

# 44. Final Copilot Instruction

Start by inspecting the repository. Preserve working code.

Do not rebuild Weeks 1–3.

Do not rewrite the database unless required for compatibility.

Use the current official MCP SDK v2 APIs.

Do not use deprecated MCP APIs.

Do not add unrelated technologies.

The server must enforce safety deterministically. The LLM is the caller/orchestrator; it is not the security boundary.

The finished POC must clearly demonstrate:

```text
REAL API RELIABILITY
        +
NORMALIZATION
        +
CAPABILITY DISCOVERY
        +
IDEMPOTENCY
        +
SAFE WRITES
        +
DRY RUN
        +
CONFIRMATION
        +
AUDITABILITY
        +
REVERSIBILITY
        +
BLAST-RADIUS PROTECTION
```

At the end, report:

1. files created/modified
2. MCP tools created
3. MCP resources created
4. MCP prompts created
5. services/connectors created
6. tests created
7. commands executed
8. test results
9. Inspector verification
10. assumptions or deviations
