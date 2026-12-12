# Claude Code — KORA Foundation Build Prompt

You are building KORA itself, not a chatbot wrapper. Claude Code is only the coding tool.

Inspect this repository first. Preserve existing work. The current starter contains a React/Vite web interface, a FastAPI development backend, an Expo Android shell and a Tauri desktop scaffold.

## Confirmed product
- Platforms: Windows + Android + Web.
- AI: Hybrid Cloud + Local (Ollama).
- Audience: personal use first, expandable later.
- KORA owns its orchestration, agent registry, tool registry, permission layer and UI.

## Required next actions
1. Inspect all files and identify missing or inconsistent configuration.
2. Install/configure workspace dependencies without upgrading everything unnecessarily.
3. Verify the FastAPI health endpoint and web chat.
4. Verify Tauri desktop configuration and fix build issues.
5. Verify Expo app startup and document Android SDK requirements.
6. Add typed shared API contracts and a reusable API client.
7. Add backend tests for health, providers and chat.
8. Add clear provider interfaces for cloud and Ollama, but do not connect paid APIs or claim real AI is working yet.
9. Add a safe agent registry and tool registry interface. No arbitrary shell execution.
10. Update README and docs with exact tested commands.

## Security
- API secrets only on backend.
- No arbitrary model-generated command execution.
- Validate all tool inputs.
- Sensitive/destructive actions require user confirmation.
- Do not expose Ollama or local device bridges to the public internet.
- Do not claim mock responses are real AI.

Work in small steps. Run tests and type checks. Report exact results and blockers. Do not start advanced features until the foundation works.
