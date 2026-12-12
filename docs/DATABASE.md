# KORA Database Design

## Foundation database
SQLite is used for local development. SQLAlchemy models create the initial tables on API startup. This is a bootstrap only; introduce Alembic migrations before production or collaborative development.

### Entity relationship overview
```mermaid
erDiagram
  CONVERSATIONS ||--o{ MESSAGES : contains
  CONVERSATIONS { int id PK; string title; datetime created_at; datetime updated_at }
  MESSAGES { int id PK; int conversation_id FK; string role; text content; string provider; datetime created_at }
  MEMORY_ITEMS { int id PK; string title; text content; string category; datetime created_at }
  DEVICES { int id PK; string device_name; string platform; string status; datetime created_at }
  AUDIT_LOGS { int id PK; string action; string tool_name; string outcome; datetime created_at }
```

## Tables
| Table | Purpose | Important fields |
|---|---|---|
| conversations | Chat threads | id, title, created_at, updated_at |
| messages | User and assistant messages | id, conversation_id, role, content, provider, created_at |
| memory_items | Explicit user memory | id, title, content, category, created_at |
| devices | Paired-device registry (future pairing workflow) | id, device_name, platform, status, created_at |
| audit_logs | Tool/action audit trail | id, action, tool_name, outcome, created_at |

## Rules
- `messages.conversation_id` references `conversations.id`; deleting a conversation deletes its messages.
- `role` is `user`, `assistant` or `system`; do not accept arbitrary role values from public clients.
- Never store API keys, passwords, access tokens or raw authentication secrets in these tables.
- Add user/workspace foreign keys before multi-user release.
- Add indexes for timestamps and foreign keys as query volume grows.
- Future PostgreSQL + pgvector migration must preserve ownership boundaries and deletion semantics.

## Local database location
The current SQLite URL is `sqlite:///./kora.db`, relative to the backend process working directory. Back up the file before schema changes. Do not commit the live database file.
