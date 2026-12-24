# check=skip=InvalidDefaultArgInFrom
# Supervisor image: contagent (https://github.com/zainibeats/contagent; Claude Code, tmux, gh, git, jq, Node 24) plus
# inotify-tools. contagent's entrypoint starts as root and drops
# to the agent user, so the image must end as root.
ARG CONTAGENT_IMAGE
FROM ${CONTAGENT_IMAGE}

USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends inotify-tools \
    && rm -rf /var/lib/apt/lists/*
