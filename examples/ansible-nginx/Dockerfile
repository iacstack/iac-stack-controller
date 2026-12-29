# SPDX-License-Identifier: Apache-2.0
# Match the reference Runner environment, keeping the lab on the v0.8.5 execution CLI.
FROM ghcr.io/iacstack/iacstack-runner-terraform:v0.8.5 AS contract
FROM python:3.12.16-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
ADD --checksum=sha256:2c29b2e6b2701bc1bfd843cc67e9c9d4637c933cd48058391a2b77a82f364254 https://raw.githubusercontent.com/iacstack/iac-stack-controller/e458ac07a136b4e1b9da9a6b3f597e9683edd2a0/licensing/native/ansible.lock /tmp/ansible.lock
RUN apt-get update \
    && apt-get install -y --no-install-recommends bash ca-certificates git jq \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --no-cache-dir --require-hashes --only-binary=:all: -r /tmp/ansible.lock \
    && python -m pip check \
    && groupadd --gid 10001 runner \
    && useradd --uid 10001 --gid 10001 --home-dir /tmp --no-create-home runner
COPY --from=contract /usr/local/bin/iacstack /usr/local/bin/iacstack
COPY --from=contract /usr/share/licenses/iacstack/ /usr/share/licenses/iacstack/
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ANSIBLE_NOCOLOR=1
USER 10001:10001
ENTRYPOINT ["bash"]
