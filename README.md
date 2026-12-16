# KORA AI — Hybrid Personal AI Platform

**Think. Create. Connect.**

KORA is a personal-first AI workspace planned for Windows, Android and Web. It provides its own orchestration, provider adapters, agent/tool registry, permission layer, memory and user experience. It can use cloud and local models through replaceable adapters. It is not a claim that a frontier model is trained from scratch.

> Current release: **Foundation 0.6**. Includes Gemini chat, Cloudflare Workers AI image generation, editable flowcharts, and a Render/Postgres remote relay for explicitly paired phones and allowlisted Windows desktop actions. Remote access is opt-in and requires a private API token.

## 1. Repository map
```text
KORA_VSCode_Starter/
├── apps/
│   ├── web/                 # React + TypeScript + Vite dashboard
│   ├── backend/             # FastAPI + SQLAlchemy + SQLite
│   ├── mobile/              # Expo React Native starter
│   └── desktop/             # Tauri 2 desktop shell starter
├── packages/                # Shared package placeholders
├── docs/                    # Requirements, architecture, database, API, security
├── storage/                 # Runtime uploads/generated files (not committed)
├── .env.example
├── CLAUDE.md
└── README.md
```

## 2. Prerequisites (Windows 11)
- Git
- Node.js LTS and npm
- pnpm: `npm install -g pnpm`
- Python 3.11+
- uv: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
- Optional desktop: Rust toolchain + Microsoft C++ Build Tools
- Optional Android: Android Studio + Android SDK

Check versions: `node --version`, `pnpm --version`, `python --version`, `uv --version`. Restart VS Code after installing tools if commands are not found.

## 3. Setup
Open this folder in VS Code. In PowerShell at the repository root:
```powershell
pnpm install
cd apps/backend
uv sync
cd ../..
```

## 4. Run locally
Install [Ollama](https://ollama.com/download), then download a local model:
```powershell
ollama pull llama3.2
```

Keep Ollama running. The backend defaults to `llama3.2`; to select another model,
copy `.env.example` to `apps/backend/.env` and update `KORA_OLLAMA_MODEL`.
For cloud chat, set `KORA_PROVIDER=openai` and add your key to
`KORA_OPENAI_API_KEY` in that backend-only `.env` file. Never use a `VITE_` key.
To use Gemini chat, set `KORA_PROVIDER=gemini`; add your Google Gemini key as
`KORA_GEMINI_API_KEY` in `apps/backend/.env` and set `KORA_GEMINI_MODEL` if
needed. Get a key from Google AI Studio. Never paste it into chat, source code,
or frontend settings.

Image generation uses Cloudflare Workers AI by default, independently of the
chat provider. The Workers Free plan includes 10,000 Neurons per day. Create a
Cloudflare account, get its account ID, then create an API token with **Workers
AI Read** and **Workers AI Edit** permissions. Set these values in
`apps/backend/.env`:
```env
KORA_IMAGE_PROVIDER=cloudflare
KORA_CLOUDFLARE_ACCOUNT_ID=your-cloudflare-account-id
KORA_CLOUDFLARE_API_TOKEN=your-cloudflare-api-token
```
The configured FLUX.1 Schnell model uses Cloudflare's free daily allocation;
on the Workers Free plan requests stop after the quota is reached until its
daily reset. No paid fallback is used. Gemini image generation is available
only on a Google paid tier; set `KORA_IMAGE_PROVIDER=gemini` to opt into it.
Never put provider credentials in chat, source code, or frontend settings.
Terminal 1, backend:
```powershell
cd apps/backend
uv run fastapi dev app/main.py
```
Terminal 2, web dashboard:
```powershell
pnpm dev:web
```
Open `http://localhost:5173`. API docs: `http://127.0.0.1:8000/docs`. Health: `http://127.0.0.1:8000/api/v1/health`. Restart the backend after changing provider settings. Web voice can recognize speech where the browser supports it; approved desktop actions require the Tauri Windows app.

## Remote phone control and Render deployment
1. Push the repository to GitHub and create a Render Blueprint from `render.yaml`.
   It provisions a Python API and PostgreSQL database; the service generates a
   private `KORA_API_TOKEN`. Add the Cloudflare account ID and API token as
   `KORA_CLOUDFLARE_ACCOUNT_ID` and `KORA_CLOUDFLARE_API_TOKEN` in the Render
   service environment. Add `KORA_GEMINI_API_KEY` only if you want Gemini chat,
   then deploy.
2. In the KORA Windows Tauri app, open **Settings** and save the Render HTTPS URL
   and `KORA_API_TOKEN`. Open **Connected Devices** → **Connect this PC** to
   create a one-time pairing code.
3. Start the KORA Expo app on the phone, enter the same Render URL/API token and
   the one-time pairing code. Approve the phone in **Connected Devices** on the
   PC. Confirm each requested desktop action on the phone.
4. Keep the Windows KORA app running. Remote commands are limited to showing the
   desktop, opening its folder, opening Gmail, and YouTube search. YouTube opens
   results for you to select; it does not force autoplay.

The mobile app stores API/pairing credentials using Expo SecureStore. The desktop
webview stores its relay credentials in local browser storage; only use it on a
trusted Windows user profile. The free Render service may sleep, and its free
database has provider-specific limits. Do not expose the API without its token.

## 5. Database
- Engine: SQLite for local development.
- File: `apps/backend/kora.db` when started from the backend folder.
- Tables: `conversations`, `messages`, `memory_items`, `devices`, `audit_logs`.
- Chat endpoint stores user and assistant messages.
- To inspect: use DB Browser for SQLite or VS Code SQLite extension.
- Do not commit `kora.db`. Back it up before manual schema changes.
- Before production, replace startup `create_all` with Alembic migrations and move to PostgreSQL if multi-device/cloud sync is required.

## 6. API endpoints
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/health` | API + DB status |
| GET | `/api/v1/providers` | Provider metadata |
| GET | `/api/v1/agents` | Agent registry status |
| GET | `/api/v1/conversations` | List conversations |
| GET | `/api/v1/conversations/{id}/messages` | Read messages |
| POST | `/api/v1/chat` | Generate a response from the configured provider and persist the exchange |
| POST | `/api/v1/chat/stream` | Stream provider response tokens to the web app |

Example request: `{"message":"Hello KORA","conversation_id":null}`. Local chat requires the Ollama server and configured model; cloud chat requires a valid backend API key.

## 7. Workspace scripts
- `pnpm dev:web` — web dashboard
- `pnpm dev:backend` — backend helper script (or use the explicit uv command above)
- `pnpm dev:mobile` — Expo app
- `pnpm dev:desktop` — Tauri desktop shell (requires native prerequisites)
- `pnpm typecheck` — TypeScript checks for the web and mobile apps
- `pnpm build` — configured workspace builds

## 8. Environment variables
Copy `.env.example` to `.env` when required. Never commit `.env`. Provider keys belong only in backend environment/secrets, never frontend `VITE_` variables.

## 9. Product requirements and engineering docs
- `docs/REQUIREMENTS.md` — product scope and acceptance criteria
- `docs/ARCHITECTURE.md` — system architecture
- `docs/DATABASE.md` — ERD and data rules
- `docs/API.md` — API contract
- `docs/SECURITY.md` — security requirements and current limitations
- `docs/ROADMAP.md` — phased delivery plan
- `docs/CODING_STANDARDS.md` — coding conventions and definition of done
- `docs/TESTING.md` — quality strategy
- `docs/CLAUDE_CODE_MASTER_PROMPT.md` — implementation instructions

## 10. Development principles
1. Build working vertical slices, not empty folders.
2. Every feature needs tests, docs, error states and security review.
3. No arbitrary command execution from AI output.
4. Confirm sensitive or destructive actions with the user.
5. Do not expose the local API to the internet before authentication, authorization, HTTPS and rate limiting are implemented.

## 11. Current status
| Module | Status |
|---|---|
| Web dashboard | Workspace tools and streamed chat |
| FastAPI backend | Chat, provider status, capabilities, image generation |
| SQLite conversation persistence | Implemented in foundation |
| Cloud/local AI inference | Ollama, OpenAI, and Gemini providers |
| Agents and tool execution | Not implemented |
| Browser voice recognition | Available where supported by the browser |
| Windows voice actions | Allowlisted actions in the Tauri app; confirmation required |
| Wake word | Not implemented |
| Document tools | Markdown/text drafting and export |
| Image generation | Cloudflare Workers AI free allocation by default; Gemini/OpenAI are optional |
| Flowcharts | Generated Mermaid source, live preview, SVG export |
| Phone-to-PC relay | Expiring manual pair code, explicit PC pairing approval, revocation |
| Authentication and cloud sync | Not implemented |

See `docs/ROADMAP.md` for exit criteria.
