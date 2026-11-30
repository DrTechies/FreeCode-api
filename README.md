# FreeCode API

A small-model API service and light landing page for FreeCode. It provides an OpenAI-compatible \`/v1/chat/completions\` endpoint and an Ollama-compatible \`/api/chat\` endpoint for FreeCode desktop and Android clients.

## Run locally

Python 3.9+ is enough; the server uses only the standard library.

\`\`\`bash
cp .env.example .env
set -a; source .env; set +a
# ALL_TOKEN must be set in the server process environment (not in .env).
export ALL_TOKEN="your-provider-secret"
python3 server.py
\`\`\`

Open \`http://127.0.0.1:8080\` to create a FreeCode API key. The API server reads the private provider credential from the process environment variable ALL_TOKEN. A GitHub Actions secret is only available inside GitHub Actions jobs; it is not automatically copied to a server running on your PC. For a local server, set ALL_TOKEN in the server process environment without saving it in .env. Never put it in HTML, browser code, Android, client tokens, or Git.

## Second Cloudflare tunnel

Start the server first. In a second terminal run:

\`\`\`bash
cloudflared tunnel --url http://127.0.0.1:8080
\`\`\`

Use the resulting HTTPS URL as the API base URL. Keep both processes running. A Quick Tunnel URL changes when restarted.

## Configure FreeCode clients

Desktop FreeCode (Linux/macOS):

\`\`\`bash
export FREECODE_OLLAMA_URL="https://spoke-quarterly-random-cet.trycloudflare.com"
export FREECODE_API_TOKEN="fc_your_generated_key"
freecode
\`\`\`

PowerShell:

\`\`\`powershell
$env:FREECODE_OLLAMA_URL = "https://YOUR-TUNNEL.trycloudflare.com"
$env:FREECODE_API_TOKEN = "fc_your_generated_key"
freecode
\`\`\`

Android: open \`CFG\`, set \`SERVER URL\` to the tunnel URL, set \`ACCESS TOKEN\` to the generated FreeCode API key, then tap \`TEST\` and \`SAVE\`.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| \`FREECODE_PROVIDER_API_KEY\` | empty | Private provider key; required for inference |
| \`FREECODE_PROVIDER_BASE_URL\` | \`https://api.openai.com/v1\` | OpenAI-compatible provider base URL |
| \`FREECODE_MODEL_MAP\` | aliases mapped to \`gpt-4o-mini\` | JSON object mapping FreeCode aliases to provider model IDs |
| \`FREECODE_API_HOST\` | \`127.0.0.1\` | Local bind address; keep loopback when using a same-machine tunnel |
| \`FREECODE_API_PORT\` | \`8080\` | API server port |
| \`FREECODE_API_DB\` | \`data/keys.sqlite3\` | SQLite key database path |

The default aliases (\`llama3.2:3b\`, \`qwen3:4b-q8_0\`, \`qwen3:8b\`) map to \`gpt-4o-mini\` for testing. Override \`FREECODE_MODEL_MAP\` to match your provider. Only aliases in this map are exposed by \`/v1/models\` and accepted by chat routes.

## API keys and testing mode

\`POST /v1/keys\` creates a key without an account. The plaintext key is returned once; SQLite stores only its SHA-256 hash. The browser stores created keys locally so that same browser can revoke them. \`DELETE /v1/keys/{id}\` requires the matching key and can revoke only itself.

**Testing mode:** key creation is open and no usage quota is enforced. Anyone who can reach the site can create keys and use the provider quota. Keep the tunnel private while testing. Add access controls and usage limits before making the endpoint public.

## Endpoints

- \`GET /health\` — service status, without secrets
- \`GET /v1/models\` — configured model aliases
- \`POST /v1/keys\` — create an API key
- \`DELETE /v1/keys/{id}\` — revoke the matching key
- \`POST /v1/chat/completions\` — OpenAI-compatible chat completions
- \`POST /api/chat\` — Ollama-compatible chat for FreeCode clients

The provider credential is read from `ALL_TOKEN` in the server process environment only. GitHub Actions secrets are not automatically available to a locally running API process. The service binds to localhost by default so Cloudflare Tunnel can reach it without exposing a raw listening port. Do not commit \`.env\`, provider credentials, database files, or generated API keys.
