# KORA API Contract — Current Foundation

Base URL: `http://127.0.0.1:8000`  | OpenAPI: `/docs`

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/health` | API and database health |
| GET | `/api/v1/providers` | Available provider metadata |
| GET | `/api/v1/capabilities` | Image, voice, and device capability status |
| POST | `/api/v1/diagrams/generate` | Generate a Mermaid flowchart |
| POST | `/api/v1/remote/desktops` | Register a Windows desktop bridge |
| POST | `/api/v1/remote/desktops/{desktop_id}/pairings` | Create an expiring pairing code |
| POST | `/api/v1/remote/pair` | Submit a pairing code from a phone |
| GET | `/api/v1/remote/pairings/{pairing_id}` | Check PC approval status |
| POST | `/api/v1/remote/actions` | Queue an allowlisted desktop action |
| GET | `/api/v1/remote/actions/{action_id}` | Check a remote action result |
| GET | `/api/v1/agents` | Registered agents (currently empty) |
| GET | `/api/v1/conversations` | List local conversations |
| GET | `/api/v1/conversations/{id}/messages` | Read conversation messages |
| POST | `/api/v1/chat` | Send a message to the configured AI provider and save the exchange |
| POST | `/api/v1/chat/stream` | Stream a reply as server-sent events and save the exchange |
| POST | `/api/v1/images/generate` | Generate an image with Cloudflare Workers AI, Gemini, or OpenAI |

## POST /api/v1/images/generate
Request: `{ "prompt": "A calm landscape at sunrise" }`

- `prompt`: required, 1–4000 non-whitespace characters.
- Response: `{ "image": "<base64 image>", "mime_type": "image/jpeg", "provider": "cloudflare:@cf/black-forest-labs/flux-1-schnell" }`
- Errors: `422` invalid input, `502` provider error, `503` provider unavailable or not configured.
- Image generation is configured independently with `KORA_IMAGE_PROVIDER`
  (`cloudflare`, `gemini`, or `openai`). Cloudflare Workers AI is the default;
  it requires `KORA_CLOUDFLARE_ACCOUNT_ID` and `KORA_CLOUDFLARE_API_TOKEN` with
  Workers AI Read/Edit permissions. The Workers Free plan includes 10,000
  Neurons per day; exceeding the daily free allocation stops requests until
  reset unless the account is upgraded. There is no automatic paid fallback.
- Gemini image models are not available on Google's Free tier. Select Gemini
  only if the Google project has paid-tier access and configure
  `KORA_GEMINI_API_KEY`. OpenAI is another explicit, paid option.

## POST /api/v1/diagrams/generate
Request: `{ "description": "A customer submits a request and the team approves or asks for changes" }`

- `description`: required, 5–4000 characters.
- Response: `{ "mermaid": "flowchart TD ...", "provider": "gemini:gemini-2.5-flash" }`
- The client renders the validated flowchart with Mermaid and can export it as SVG.

## Remote phone control
For a Render deployment set `KORA_ENV=production` and a private, high-entropy
`KORA_API_TOKEN`. All `/api/v1/*` routes except `/api/v1/health` require the
token in `X-Kora-Api-Key`. Never compile this token into source code.

The Windows app registers the desktop and requests a random five-minute pairing
code. The phone submits that code; the PC owner must approve the phone in the
Windows app. Each phone gets a separate token. Phone actions require an explicit
confirmation and are restricted to `show_desktop`, `open_desktop_folder`,
`open_gmail`, and `youtube_search`. The Windows app must stay running to receive
actions. Revoke a paired phone from the Windows app.

## POST /api/v1/chat
Request: `{ "message": "Hello KORA", "conversation_id": null }`

- `message`: required, 1–12000 characters.
- `conversation_id`: optional integer; if supplied it must exist.
- Response: `{ "response": "...", "provider": "ollama:llama3.2", "conversation_id": 1 }`
- Errors: `422` invalid input, `404` unknown conversation, `502` provider error, `503` provider unavailable.

Chat uses a local Ollama model by default. To use Gemini, set `KORA_PROVIDER=gemini`
and `KORA_GEMINI_API_KEY` in `apps/backend/.env`. OpenAI is also supported through
`KORA_PROVIDER=openai` and `KORA_OPENAI_API_KEY`. Configure the selected provider's
model and timeout with the matching `KORA_OLLAMA_*`, `KORA_GEMINI_*`, or
`KORA_OPENAI_*` settings. Never put a provider key in frontend variables.
The selected provider is used exclusively; KORA does not silently send local
conversation data to a cloud provider as a fallback.

The streaming endpoint emits `delta`, then a `done` event containing the
conversation ID and provider; provider failures are sent as an `error` event.
Provider failures are not saved as assistant messages. Conversation history is
limited to the latest `KORA_CHAT_HISTORY_LIMIT` messages per request (default 20).

`GET /api/v1/capabilities` reports image generation, browser voice, and device
pairing availability. Browser speech recognition support depends on the browser;
approved Windows voice actions require the installed Tauri app and user confirmation.
API access control is a shared single-owner token, not multi-user authentication.
Do not use this deployment for public multi-user access.
