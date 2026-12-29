# SPDX-License-Identifier: Apache-2.0
# The lab uses only the contract client from the release. Substitute your own toolchain.
FROM ghcr.io/iacstack/iacstack-runner-terraform:v0.8.5 AS contract
FROM debian:trixie-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends ansible-core bash ca-certificates git jq \
    && rm -rf /var/lib/apt/lists/*
COPY --from=contract /usr/local/bin/iacstack /usr/local/bin/iacstack
COPY --from=contract /usr/share/licenses/iacstack/ /usr/share/licenses/iacstack/
RUN groupadd --gid 10001 runner && useradd --uid 10001 --gid 10001 --home-dir /tmp --no-create-home runner
ENV HOME=/tmp ANSIBLE_NOCOLOR=1 ANSIBLE_LOCAL_TEMP=/tmp/ansible-local
USER 10001:10001
