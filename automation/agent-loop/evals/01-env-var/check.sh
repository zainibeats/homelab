#!/usr/bin/env bash
# Pass when TZ is in .env.example (with a comment above it) and in the supervisor's environment.
set -euo pipefail
IFS=$'\n\t'

# CONFIG
STACK_DIR="${STACK_DIR:-automation/agent-loop}"

grep -B1 -E '^TZ=' "$STACK_DIR/.env.example" | head -1 | grep -q '^#'
grep -qE '^\s+- TZ=\$\{TZ:-Etc/UTC\}\s*$' "$STACK_DIR/compose.yaml"
if command -v docker >/dev/null 2>&1; then
  (cd "$STACK_DIR" && CONTAGENT_IMAGE=x REPO_DIR=/tmp VAULT_DIR=/tmp docker compose -f compose.yaml --env-file /dev/null config -q)
fi
