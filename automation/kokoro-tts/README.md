# Kokoro TTS

[Kokoro-FastAPI](https://github.com/remsky/Kokoro-FastAPI) serves the Kokoro-82M text-to-speech model behind an OpenAI-compatible API (`/v1/audio/speech`). This stack runs the CPU image, so it uses no GPU memory, and gives Hermes Agent a local voice.

**Runs on:** the host that runs Hermes Agent (it listens on `127.0.0.1` only).

## Prerequisites

- Docker Engine with Compose.

## Setup

```bash
cp .env.example .env   # optional: the defaults work
docker compose up -d
```

Point Hermes at it in its config (`tts:` section), using the built-in `openai` provider:

```yaml
tts:
  provider: openai
  openai:
    base_url: http://127.0.0.1:8880/v1
    api_key: not-needed   # Hermes requires a value; Kokoro ignores it
    model: kokoro
    voice: af_heart
```

## Configuration

See [`.env.example`](./.env.example). Voices are listed at `http://127.0.0.1:8880/v1/audio/voices`.

## Routing & Ports

- `8880/tcp` (`PORT`) on `127.0.0.1` only. Hermes runs on the same host, so nothing else needs to reach it.

## Data & Backups

None: the model comes with the image or is fetched again at start, so nothing needs a backup.

## Troubleshooting

- Test it: `curl -s http://127.0.0.1:8880/v1/audio/speech -H 'Content-Type: application/json' -d '{"model":"kokoro","input":"Hello","voice":"af_heart","response_format":"mp3"}' -o hello.mp3`
