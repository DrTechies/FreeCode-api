# FreeCode API

A small, unauthenticated gateway between FreeCode clients and **Ollama running on your PC**. It exposes an Ollama-compatible `/api/chat` route and an OpenAI-compatible `/v1/chat/completions` route.

## Requirements

- Python 3.9+
- Ollama installed and running
- At least one model installed in Ollama
- cloudflared

## Run locally

```bash
cp .env.example .env
set -a; source .env; set +a
ollama serve
```

In another terminal, start the API:

```bash
python3 server.py
```

The API listens on `127.0.0.1:8080` and forwards requests to Ollama at `127.0.0.1:11434`. Keep Ollama and the API running.

## Connect remotely

In another terminal, start a Cloudflare Quick Tunnel that forwards to the API's local port:

```bash
cloudflared tunnel --url http://127.0.0.1:8080
```

Copy the HTTPS address printed by cloudflared into the SERVER URL field in FreeCode Android, or set `FREECODE_OLLAMA_URL` for the desktop client. The address is temporary and can change after restarting the tunnel.

## No credentials

There are no FreeCode API keys, bearer tokens, provider keys, or account setup. Clients send requests directly to this API through the tunnel. The API does not send an Authorization header to Ollama.

**Security note:** this API has no authentication or per-user quotas. Anyone with the public tunnel address can submit prompts and consume your PC's CPU/GPU resources. Keep the address private, stop the tunnel when not using it, and do not expose Ollama's port 11434 directly. The API binds to localhost by default.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `FREECODE_OLLAMA_BASE_URL` | `http://127.0.0.1:11434/v1` | Local Ollama OpenAI-compatible endpoint |
| `FREECODE_MODEL_MAP` | Local aliases | Maps FreeCode model names to installed Ollama models |
| `FREECODE_API_HOST` | `127.0.0.1` | API bind address; keep loopback when using cloudflared |
| `FREECODE_API_PORT` | `8080` | API port |
| `FREECODE_PROVIDER_TIMEOUT` | `120` | Upstream request timeout in seconds |

## Endpoints

- `GET /` — landing page
- `GET /health` — service health
- `GET /v1/models` — available model aliases
- `POST /api/chat` — Ollama-compatible chat
- `POST /v1/chat/completions` — OpenAI-compatible chat

Neither chat endpoint requires an Authorization header.
