# check=skip=InvalidDefaultArgInFrom
# Supervisor image: contagent (https://github.com/zainibeats/contagent; Claude Code, tmux, gh, git, jq, Node 24) plus a
# pinned pi and inotify-tools. contagent's entrypoint starts as root and drops
# to the agent user, so the image must end as root.
ARG CONTAGENT_IMAGE
FROM ${CONTAGENT_IMAGE}

ARG PI_VERSION=1.10.0

USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends inotify-tools \
    && rm -rf /var/lib/apt/lists/*

# Install as agent so the global npm prefix (/opt/npm-global) stays agent-owned
# and Claude Code can still update itself.
USER agent
RUN npm install -g --ignore-scripts "@earendil-works/pi-coding-agent@${PI_VERSION}" \
    && pi --version

USER root
