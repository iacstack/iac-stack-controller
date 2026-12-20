# syntax=docker/dockerfile:1
ARG TERRAFORM_RUNNER=ghcr.io/iacstack/iacstack-runner-terraform@sha256:eb9ddaeb41a3d9fd4e8a06cd5242c1ecbca821121063dbc9339065d57a87bade
FROM ${TERRAFORM_RUNNER} AS verify-session-manager
USER root
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ARG TARGETARCH
COPY aws-session-manager-signer.asc /tmp/aws-session-manager-signer.asc
RUN set -eux; \
    case "$TARGETARCH" in \
      amd64) deb_arch=ubuntu_64bit ;; \
      arm64) deb_arch=ubuntu_arm64 ;; \
      *) echo "Unsupported Session Manager package architecture: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    apt-get update; \
    apt-get install -y --no-install-recommends curl gnupg; \
    url="https://s3.amazonaws.com/session-manager-downloads/plugin/1.2.896.0/$deb_arch/session-manager-plugin.deb"; \
    curl --fail --silent --show-error --retry 3 --proto '=https' --proto-redir '=https' --location "$url" --output /tmp/session-manager-plugin.deb; \
    curl --fail --silent --show-error --retry 3 --proto '=https' --proto-redir '=https' --location "$url.sig" --output /tmp/session-manager-plugin.deb.sig; \
    export GNUPGHOME="$(mktemp -d)"; \
    gpg --batch --import /tmp/aws-session-manager-signer.asc; \
    gpg --batch --status-fd 1 --verify /tmp/session-manager-plugin.deb.sig /tmp/session-manager-plugin.deb \
      | grep -E '^\[GNUPG:\] VALIDSIG 7959637124CE093AD501D47A2C4D4AFF6F6757EE '; \
    test "$(dpkg-deb --field /tmp/session-manager-plugin.deb Version)" = "1.2.896.0-1"

FROM ${TERRAFORM_RUNNER}
USER root
COPY requirements.txt /tmp/iacstack-ansible-requirements.txt
ENV PATH="/opt/iacstack-ansible/bin:${PATH}" \
    ANSIBLE_COLLECTIONS_PATH=/opt/iacstack-ansible/collections \
    PYTHONDONTWRITEBYTECODE=1 \
    AWS_EC2_METADATA_DISABLED=true
RUN --mount=from=verify-session-manager,source=/tmp/session-manager-plugin.deb,target=/tmp/session-manager-plugin.deb,ro \
    set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends python3-venv; \
    dpkg -i /tmp/session-manager-plugin.deb; \
    python3 -m venv /opt/iacstack-ansible; \
    pip install --no-cache-dir --only-binary=:all: --no-compile -r /tmp/iacstack-ansible-requirements.txt; \
    pip check; \
    ansible-galaxy collection install --no-deps 'amazon.aws:==12.1.0' --collections-path "$ANSIBLE_COLLECTIONS_PATH"; \
    rm -rf /var/lib/apt/lists/* /tmp/iacstack-ansible-requirements.txt /tmp/.ansible /root/.ansible
USER 10001:10001
