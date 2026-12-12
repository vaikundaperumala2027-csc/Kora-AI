# Testing Strategy

## Backend
- Unit tests: schemas, provider routing, tool permissions.
- API tests: health, chat create/reuse, history, invalid IDs.
- Database tests: isolated temporary SQLite database per test.
- Security tests: oversized input, invalid roles, unapproved tool calls.

## Frontend
- Component tests for chat states and error messages.
- Integration test for sending a message and displaying returned conversation ID.
- E2E smoke test: launch API + web, send message, reload and verify history.

## Release gate
Run lint, typecheck, unit, integration and build checks. Record known failures and do not mark a phase complete while critical tests fail.
