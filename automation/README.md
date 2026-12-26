# Automation

Home automation and the AI stacks.

## Services Overview

- **[Home Assistant](./home-assistant/README.md)** - Home automation platform
- **[AI Stack](./ai-stack/README.md)** - Ollama and Open WebUI for local LLM inference
- **[Ollama AWS Hybrid](./ollama-aws-hybrid/README.md)** - Frozen portfolio project: Open WebUI on EC2, reaching a local Ollama over WireGuard
- **[Agent Loop](./agent-loop/README.md)** - Claude Code supervisor with Remote Control that writes repo changes and hands host work to the local worker, gated by Forgejo PRs
- **[Vault Dashboard](./vault-dashboard/README.md)** - Read-only web dashboard for the agent-memory vault: active efforts, parked tasks and handoff
- **[Kokoro TTS](./kokoro-tts/README.md)** - Local text-to-speech (Kokoro-82M on CPU) behind an OpenAI-compatible API, for Hermes Agent
- **[Local Worker](./local-worker/README.md)** - pi in a locked-down container holding the host keys and private docs, so the supervisor never does
- **[Home Backup](./home-backup/README.md)** - Nightly encrypted archive of the home hosts' settings and small databases to the NAS
- **[OCI Backup](./oci-backup/README.md)** - Daily encrypted restic backup of the OCI host to Cloudflare R2
