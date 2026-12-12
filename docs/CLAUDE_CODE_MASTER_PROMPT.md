# Claude Code Master Implementation Prompt

You are the senior engineer implementing KORA, a personal-first hybrid AI platform for Windows, Android and Web. Read `README.md`, `CLAUDE.md` and every document in `docs/` before changing code.

## Non-negotiable architecture
- KORA owns orchestration, provider adapters, agent registry, tool registry, permissions, memory and UX. External LLMs are replaceable providers, not the product itself.
- Stack: React + TypeScript + Vite web; Tauri 2 + Rust desktop; Expo React Native mobile; Python + FastAPI backend; SQLAlchemy; SQLite initially, PostgreSQL later.
- Keep cloud secrets server-side. Local models connect through an adapter such as Ollama.
- Never generate arbitrary shell execution from model text. All tools must be allowlisted, schema-validated, permission-gated, timed and audited.

## Your workflow
1. Inspect the repository and report actual state; do not assume folders/features exist.
2. Run the documented setup, lint, tests and builds. Fix broken configuration before adding features.
3. Implement one vertical slice at a time. For each feature update code, tests, docs and API contracts.
4. For database changes, add Alembic migrations; do not rely on `create_all` in production.
5. Keep mock mode explicitly labelled. Never claim real AI, voice, device control or image generation until integrated and tested.
6. Ask before adding paid services, uploading private data or enabling remote device actions.
7. At the end, provide changed files, commands run, test results, limitations and exact next step.

## Immediate task
Audit Foundation 0.2. Verify pnpm workspace and Python setup; verify SQLite persistence and API behavior; add automated backend tests; fix all startup/runtime issues. Do not begin voice or remote device control until foundation tests pass.
