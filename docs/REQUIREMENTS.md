# KORA Product Requirements Document (PRD)

**Product:** KORA AI Platform  | **Release:** Foundation 0.2  | **Status:** Living specification

## 1. Vision
KORA is a personal-first, expandable AI workspace across Windows, Android and Web. It owns the orchestration layer, user experience, tool permissions, memory model and provider routing. It may connect to external cloud/local models; it does not claim to train a frontier model from scratch.

## 2. Target users and platforms
- Initial user: one personal account on Windows, with Web access.
- Later: Android companion and multi-user/workspace support.
- Connectivity: local-first operation where possible; cloud features require network access.

## 3. Product principles
1. Provider-neutral: model vendors are adapters, not the product identity.
2. User control: explicit permissions for device actions and destructive operations.
3. Honest capability states: show unavailable, mock, local and cloud distinctly.
4. Privacy by default: secrets remain server-side; memory can be inspected and deleted.
5. Modular delivery: each module has API contracts, tests and documented limitations.

## 4. Functional requirements
### P0 Foundation
- P0.1 Web dashboard must show backend connectivity.
- P0.2 Chat API must validate message length and return a provider label.
- P0.3 Conversations and messages must persist in a local SQLite database.
- P0.4 API must expose health, provider, agent, conversation and message endpoints.
- P0.5 Errors must return meaningful HTTP status codes.

### P1 Brain and providers
- P1.1 Provider interface supports cloud and local adapters.
- P1.2 Model router selects provider using user preference, capability and availability.
- P1.3 Streaming responses over WebSocket or Server-Sent Events.
- P1.4 Conversation context has configurable token and history limits.
- P1.5 Provider keys are stored only in backend environment/secrets.

### P2 Agents and tools
- Research agent: search, fetch, summarize and cite sources.
- Analytics agent: parse supported files, calculate metrics and explain results.
- Document agent: create/read supported PDF, DOCX, XLSX and PPTX files.
- Creative agent: connect approved image/design providers.
- Tool registry: typed schemas, allowlist, timeout, audit log and permission policy.

### P3 Voice and devices
- Speech-to-text and text-to-speech adapters; Tamil, English and Tanglish roadmap.
- Wake word is optional and opt-in.
- Pair Windows/Android devices using short-lived pairing codes and authenticated sessions.
- Device actions must be allowlisted and confirmed where sensitive.

### P4 Memory and sync
- User-visible memory records with source, created time and delete action.
- Local-first storage; encrypted sync is a later milestone.
- Do not store passwords, API keys or sensitive personal data in semantic memory.

## 5. Non-functional requirements
- Security: least privilege, input validation, secret isolation, audit logging.
- Reliability: health checks, bounded retries, timeouts and graceful provider failure.
- Performance: UI should remain responsive; long tasks run asynchronously.
- Accessibility: keyboard navigation, readable contrast and responsive layout.
- Maintainability: typed contracts, linting, tests, migrations and architecture docs.
- Portability: Windows development first; Web and Android builds documented separately.

## 6. Out of scope for Foundation 0.2
Real AI inference, authentication, remote device control, voice, image generation, production-grade memory search, multi-user tenancy, billing and public deployment. These must not be represented as implemented.

## 7. Acceptance criteria
- A fresh developer can follow README and start API + web UI.
- Health endpoint reports API and database state.
- Sending chat creates a conversation and two persisted messages.
- Conversation history can be retrieved after backend restart.
- Automated tests cover health, chat persistence and invalid conversation IDs.
- `.env.example` contains placeholders only; no secrets are committed.
