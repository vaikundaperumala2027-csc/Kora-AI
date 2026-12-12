# KORA Architecture

```text
Windows (Tauri) ─┐
Web (Vite) ──────┼── HTTPS / WebSocket ── KORA FastAPI
Android (Expo) ──┘                         │
                                          ├── KORA Brain / orchestration
                                          ├── Agent registry
                                          ├── Provider registry
                                          │    ├── Cloud model adapters
                                          │    └── Local Ollama adapter
                                          ├── Tool registry + permission gate
                                          ├── Memory / database
                                          └── Research, documents, analytics,
                                               creative, voice and device modules
```

The model never directly controls the operating system. It proposes a tool call; the backend validates its schema and permission policy before any execution. Sensitive actions require explicit user confirmation.

The web and Windows desktop UI share a React codebase. Android has its own React Native UI and consumes the same backend API.
