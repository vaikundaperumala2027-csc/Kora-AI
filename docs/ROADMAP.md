# KORA Delivery Roadmap

| Phase | Deliverable | Exit criteria | Status |
|---|---|---|---|
| 0 Foundation | Monorepo, web UI, FastAPI, SQLite persistence, docs | Fresh setup works; chat persists; tests pass | Complete |
| 1 KORA Brain | Provider interface, Ollama adapter, OpenAI adapter, streaming | Real model response, provider labels, bounded context, timeout and routing tests | Complete |
| 2 Agents | Research, analytics, document agents; tool registry | Typed tools, citations, permission gate and audit trail | Pending |
| 3 Documents & Creative | Read/write office formats, image/design provider adapters | File validation, generated artifact tests, user approval | Pending |
| 4 Voice | STT/TTS, push-to-talk, Tamil/English/Tanglish | End-to-end voice session and privacy controls | Pending |
| 5 Devices | Windows and Android pairing, notifications, approved actions | Authenticated pairing, revocation and action confirmation | Pending |
| 6 Memory & Sync | User-managed memory, PostgreSQL, optional vector search | Ownership, export/delete, backup/restore tests | Pending |
| 7 Release | Installer, CI, monitoring, security review | Reproducible builds, documented recovery and release checklist | Pending |

Do not skip exit criteria. Each phase should be a working vertical slice, not a collection of empty folders.
