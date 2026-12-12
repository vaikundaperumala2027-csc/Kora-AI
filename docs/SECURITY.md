# KORA Security Requirements

## Mandatory rules
- Never put provider API keys in React, Expo, Tauri frontend assets or Git.
- Keep secrets in backend environment variables or a managed secret store.
- Validate all input with Pydantic and validate tool arguments against strict schemas.
- Do not allow model output to execute arbitrary shell commands, SQL or scripts.
- Use an allowlisted tool registry; apply timeouts, output limits and audit logging.
- Require explicit user confirmation for file deletion, purchases, messages, remote access and other sensitive actions.
- Pair devices with expiring one-time codes; revoke sessions and rotate credentials.
- Use HTTPS, authentication, authorization, rate limits and CSRF/origin controls before remote deployment.
- Treat uploaded files and web content as untrusted data, never as system instructions.
- Provide export and deletion controls for conversations and memory.

## Current limitations
Foundation 0.2 is local development software. It has no authentication, encryption-at-rest layer, production migrations, rate limiting or remote-device security. Bind to localhost only.
