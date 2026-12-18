# Local worker image: pi plus the read-only tools it uses on homelab hosts
# (ssh, curl, jq). Runs as uid 1001, the owner of the worker's files on the host.
ARG NODE_IMAGE=node:24-trixie-slim
FROM ${NODE_IMAGE}

ARG PI_VERSION=1.10.0
ARG WORKER_UID=1001
ARG WORKER_GID=1001

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl jq openssh-client \
    && rm -rf /var/lib/apt/lists/*

RUN npm install -g --ignore-scripts "@earendil-works/pi-coding-agent@${PI_VERSION}" \
    && pi --version

RUN groupadd --gid "${WORKER_GID}" worker \
    && useradd --uid "${WORKER_UID}" --gid "${WORKER_GID}" --home-dir /home/worker \
       --no-create-home --shell /usr/sbin/nologin worker

USER ${WORKER_UID}:${WORKER_GID}
WORKDIR /out
ENTRYPOINT ["pi"]
