# Coding Standards

## General
- Prefer small modules with one responsibility.
- Add types to public functions and API contracts.
- Handle errors explicitly; do not swallow exceptions silently.
- Keep configuration in environment variables and document every variable.
- Never commit secrets, database files, uploads or generated private data.

## Python backend
- Python 3.11+, FastAPI, Pydantic, SQLAlchemy 2.
- Format/lint with Ruff; test with pytest and HTTPX.
- Use dependency injection for DB sessions and providers.
- Use Alembic migrations before production.

## Frontend
- TypeScript strict mode; reusable components; API calls in service modules.
- Show loading, empty, success and error states.
- Do not hardcode provider secrets or trust client-side permissions.

## Definition of done
A feature is done only when code, API contract, database changes/migration if needed, tests, docs, error states and security implications are reviewed.
