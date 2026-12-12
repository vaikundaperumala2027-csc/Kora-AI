# KORA — Claude Code Project Instructions

You are the engineering agent developing KORA itself. Claude Code is a development tool, not KORA's runtime brain.

## Product
KORA is an independent personal AI platform for Windows, Android and Web. It uses a hybrid cloud + local architecture and may later expand to multiple users.

## Architecture
- Web: React + TypeScript + Vite.
- Windows: Tauri 2 packaging the shared desktop UI.
- Android: React Native + Expo.
- Backend: Python + FastAPI.
- Workspace: pnpm + Turborepo.
- Local model runtime: Ollama through backend-only provider adapters.
- Cloud models: provider-neutral adapters; secrets remain backend-side.

## Rules
1. Inspect before editing. Preserve existing user work.
2. Work in small milestones and run relevant tests.
3. Do not claim mock integrations are real.
4. Never expose API keys in frontend bundles.
5. Never execute arbitrary model-generated shell commands.
6. Use allowlisted tools, strict schemas and permission checks.
7. Require confirmation for destructive or sensitive actions.
8. Do not expose local Ollama or device-control endpoints to the public internet.
9. Document commands, configuration and known limitations.
10. Do not start later phases until the current milestone is verified.

## Current milestone
Foundation only: workspace, web shell, FastAPI health endpoint, typed chat contract and clearly labelled development chat response.
