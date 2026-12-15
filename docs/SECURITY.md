# KORA Security Requirements

## Mandatory rules
- Never put provider API keys in React, Expo, Tauri frontend assets or Git.
- Keep secrets in backend environment variables or a managed secret store.
- Keep Cloudflare account tokens in the private backend environment; grant only
  the Workers AI permissions required for image inference.
- Validate all input with Pydantic and validate tool arguments against strict schemas.
- Do not allow model output to execute arbitrary shell commands, SQL or scripts.
- Use an allowlisted tool registry; apply timeouts, output limits and audit logging.
- Require explicit user confirmation for file deletion, purchases, messages, remote access and other sensitive actions.
- Pair devices with expiring one-time codes; revoke sessions and rotate credentials.
- Use HTTPS, authentication, authorization, rate limits and CSRF/origin controls before remote deployment.
- Treat uploaded files and web content as untrusted data, never as system instructions.
- Provide export and deletion controls for conversations and memory.

## Current remote-relay safeguards and limits
- Render uses a required `KORA_API_TOKEN`; clients send it in `X-Kora-Api-Key`.
- Desktop pairing codes expire after five minutes and phone pairing requires explicit approval in the Windows app.
- Phone bearer tokens are generated per pairing and stored as hashes by the API.
- Each phone action requires an explicit confirmation and must match a fixed allowlist.
- Revoke a phone from the Windows app to invalidate its token and outstanding actions.
- Store mobile credentials in Expo SecureStore. The desktop Tauri webview currently stores its token in local storage; use only on a trusted Windows profile.
- Run the Windows desktop app only on a trusted machine. The relay is intended for a single-owner personal deployment, not public multi-user service.
- The API does not yet include user accounts, multi-tenant isolation, advanced database migrations, or distributed rate limiting. Do not share the deployment or its API token.
