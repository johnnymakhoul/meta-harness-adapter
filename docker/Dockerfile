# Task image from SmolDataEnvs + Node and the pi coding agent, so pi runs inside the sandbox.
ARG BASE=docker.io/savatar101/env-data-agent-train@sha256:7b3f7e22780b431ce0d43717dcef6875cde84baeee824cc87e968374d62d3470
FROM ${BASE}
ARG PI_VERSION=1.5.2
RUN curl -fsSL https://nodejs.org/dist/v22.20.0/node-v22.20.0-linux-x64.tar.gz | tar -xz -C /usr/local --strip-components=1 \
 && npm install -g --ignore-scripts @earendil-works/pi-coding-agent@${PI_VERSION} \
 && pi --version
WORKDIR /workdir
