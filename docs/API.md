# KORA API Contract — Foundation 0.4

Base URL: `http://127.0.0.1:8000`  | OpenAPI: `/docs`

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/health` | API and database health |
| GET | `/api/v1/providers` | Available provider metadata |
| GET | `/api/v1/agents` | Registered agents (currently empty) |
| GET | `/api/v1/conversations` | List local conversations |
| GET | `/api/v1/conversations/{id}/messages` | Read conversation messages |
| POST | `/api/v1/chat` | Send a message to the configured AI provider and save the exchange |
| POST | `/api/v1/chat/stream` | Stream a reply as server-sent events and save the exchange |

## POST /api/v1/chat
Request: `{ "message": "Hello KORA", "conversation_id": null }`

- `message`: required, 1–12000 characters.
- `conversation_id`: optional integer; if supplied it must exist.
- Response: `{ "response": "...", "provider": "ollama:llama3.2", "conversation_id": 1 }`
- Errors: `422` invalid input, `404` unknown conversation, `502` provider error, `503` provider unavailable.

Chat uses a local Ollama model by default. To use OpenAI instead, set
`KORA_PROVIDER=openai` and `KORA_OPENAI_API_KEY` in `apps/backend/.env`. Configure
the selected provider's model and timeout with the `KORA_OLLAMA_*` or
`KORA_OPENAI_*` settings. Never put the key in frontend variables.
The selected provider is used exclusively; KORA does not silently send local
conversation data to a cloud provider as a fallback.

The streaming endpoint emits `delta`, then a `done` event containing the
conversation ID and provider; provider failures are sent as an `error` event.
Provider failures are not saved as assistant messages. Conversation history is
limited to the latest `KORA_CHAT_HISTORY_LIMIT` messages per request (default 20).

API authentication and rate limiting are not yet implemented; do not expose it
to the public internet.
