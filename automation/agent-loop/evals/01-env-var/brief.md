Goal: add a time zone setting to the agent-loop stack.

Files to edit (and only these):
- automation/agent-loop/.env.example
- automation/agent-loop/compose.yaml

Do this:
1. In automation/agent-loop/.env.example, add a variable `TZ=Etc/UTC` at the end of the file, with a one-line comment above it in the same style as the other comments: what it sets.
2. In automation/agent-loop/compose.yaml, add `- TZ=${TZ:-Etc/UTC}` to the `environment` list of the `supervisor` service.

Do not change anything else. Done means both files contain the new lines and the compose file is still valid YAML.
