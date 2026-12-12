# KORA API Contract — Foundation 0.3

Base URL: `http://127.0.0.1:8000`  | OpenAPI: `/docs`

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/health` | API and database health |
| GET | `/api/v1/providers` | Available provider metadata |
| GET | `/api/v1/agents` | Registered agents (currently empty) |
| GET | `/api/v1/conversations` | List local conversations |
| GET | `/api/v1/conversations/{id}/messages` | Read conversation messages |
| POST | `/api/v1/chat` | Send a message to the configured AI provider and save the exchange |

## POST /api/v1/chat
Request: `{ "message": "Hello KORA", "conversation_id": null }`

- `message`: required, 1–12000 characters.
- `conversation_id`: optional integer; if supplied it must exist.
- Response: `{ "response": "...", "provider": "ollama:llama3.2", "conversation_id": 1 }`
- Errors: `422` invalid input, `404` unknown conversation, `502` provider error, `503` provider unavailable.

Chat uses a local Ollama model by default. Configure `KORA_OLLAMA_BASE_URL` and
`KORA_OLLAMA_MODEL` in the backend environment. Provider failures are returned
explicitly and are not saved as assistant messages. Conversation history is sent
to the model, limited to the latest 20 messages per request.

API authentication and rate limiting are not yet implemented; do not expose it
to the public internet.
