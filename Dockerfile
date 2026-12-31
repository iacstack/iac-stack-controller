# syntax=docker/dockerfile:1

FROM --platform=$BUILDPLATFORM golang:1.26.12-bookworm AS go-source
WORKDIR /src
COPY go.mod go.sum ./
# Optional local CA bundle. Never copy host trust material into an image.
RUN --mount=type=secret,id=build-ca \
    if [ -f /run/secrets/build-ca ]; then export SSL_CERT_FILE=/run/secrets/build-ca; fi && go mod download
# Copy only the selected inputs in one layer, also on rootless VFS builders.
RUN --mount=type=bind,target=/context \
    cp -R /context/api /context/cmd /context/internal /context/LICENSE /context/NOTICE /context/THIRD_PARTY_NOTICES.md /context/LICENSES . && \
    mkdir -p scripts && cp /context/scripts/collect-licenses.sh scripts/
RUN bash scripts/collect-licenses.sh /legal ./cmd ./cmd/iacstack

FROM go-source AS controller-build
ARG TARGETOS
ARG TARGETARCH
RUN --mount=type=cache,target=/root/.cache/go-build \
    CGO_ENABLED=0 GOOS="$TARGETOS" GOARCH="$TARGETARCH" \
    go build -mod=readonly -trimpath -ldflags="-s -w" -o /manager ./cmd

FROM go-source AS cli-build
ARG TARGETOS
ARG TARGETARCH
RUN --mount=type=cache,target=/root/.cache/go-build \
    CGO_ENABLED=0 GOOS="$TARGETOS" GOARCH="$TARGETARCH" \
    go build -mod=readonly -trimpath -ldflags="-s -w" -o /iacstack ./cmd/iacstack

FROM hashicorp/terraform:1.17.3@sha256:6d6999dfef9c3b8c2e2b34bd13cd8c5f856b17565933d505c62add4893891a0f AS terraform
FROM ghcr.io/opentofu/opentofu:1.13.13-minimal@sha256:2cacb6e552b6f985af5bd6f8b47f7ac23c4454c04c1d738f87f2477b7d9ee7dd AS opentofu
# The stock v1.36.8 binaries predate the Go, x/net and OTel fixes.
FROM go-source AS kubectl
ARG TARGETARCH
COPY scripts/build-kubectl.sh scripts/
RUN --mount=type=secret,id=build-ca \
    if [ -f /run/secrets/build-ca ]; then export CURL_CA_BUNDLE=/run/secrets/build-ca; fi && \
    curl -fsSL --retry 3 https://codeload.github.com/kubernetes/kubernetes/tar.gz/refs/tags/v1.36.8 -o /tmp/k8s.tar.gz
RUN --network=none --mount=type=cache,target=/root/.cache/go-build \
    GOPROXY=off GOTOOLCHAIN=local bash scripts/build-kubectl.sh "$TARGETARCH" /bin/kubectl /tmp/k8s.tar.gz

FROM docker.io/amazon/aws-cli:2.27.41 AS awscli

FROM debian:trixie-slim AS runner-base
# This annotation scopes only the project-authored payload; see packaged notices.
LABEL io.iacstack.project-license="Apache-2.0"
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends bash ca-certificates git jq \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 iacstack \
    && useradd --uid 10001 --gid 10001 --home-dir /tmp --no-create-home --no-log-init iacstack
COPY --from=cli-build /iacstack /usr/local/bin/iacstack
COPY --from=go-source /legal/ /usr/share/licenses/iacstack/

ENV TF_IN_AUTOMATION=true TF_INPUT=false HOME=/tmp
USER 10001:10001
ENTRYPOINT ["bash"]

FROM runner-base AS fixture-opentofu
COPY --from=opentofu /usr/local/bin/tofu /usr/local/bin/tofu
COPY LICENSES/opentofu-1.13.13.txt /usr/share/licenses/iacstack/LICENSES/opentofu-1.13.13.txt
COPY licensing/native/opentofu-NOTICES.txt /usr/share/licenses/iacstack/engines/opentofu-NOTICES.txt

FROM runner-base AS fixture-terraform
COPY --from=terraform /bin/terraform /usr/local/bin/terraform
COPY LICENSES/terraform-1.17.3.txt /usr/share/licenses/iacstack/LICENSES/terraform-1.17.3.txt
COPY licensing/native/terraform-NOTICES.txt /usr/share/licenses/iacstack/engines/terraform-NOTICES.txt

# Reference images install a verified toolchain into a fresh attempt volume.
# Preinstalled engine stages above are used only by the legacy test harness.
FROM runner-base AS runtime-base
USER root
# Create searchable notice directories before COPY --chmod=0644 writes files.
RUN install -d -m 0755 /usr/share/licenses/iacstack/engines /usr/share/licenses/iacstack/LICENSES
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
COPY --chmod=0644 scripts/reference/runtime.py scripts/reference/archives.json /usr/share/iacstack/
COPY --from=kubectl /bin/kubectl /usr/local/bin/kubectl
COPY licensing/native/kubectl-NOTICES.txt /usr/share/licenses/iacstack/kubectl-NOTICES.txt
ARG TARGETARCH
RUN chmod 0644 /usr/share/licenses/iacstack/kubectl-NOTICES.txt \
    && case "$TARGETARCH" in \
      amd64) expected=23f2a1f99d2dca163cf73a82ee4746b9c724a4f3f07277f54dc2f3982ff4aff3 ;; \
      arm64) expected=ecd67a14015e0b47a16716fed9cb5bac8f142b26ca5b7904c54a5d3e96c2355c ;; \
      *) exit 1 ;; \
    esac && echo "$expected  /usr/local/bin/kubectl" | sha256sum -c -
RUN chmod 0755 /usr/share/iacstack
USER 10001:10001
RUN test -r /usr/share/licenses/iacstack/kubectl-NOTICES.txt && test -x /usr/local/bin/kubectl
RUN test -r /usr/share/iacstack/runtime.py && test -r /usr/share/iacstack/archives.json

FROM runtime-base AS runner-opentofu
COPY --chmod=0644 LICENSES/opentofu-1.13.13.txt /usr/share/licenses/iacstack/LICENSES/opentofu-1.13.13.txt
COPY --chmod=0644 licensing/native/opentofu-NOTICES.txt /usr/share/licenses/iacstack/engines/opentofu-NOTICES.txt
RUN test -r /usr/share/licenses/iacstack/engines/opentofu-NOTICES.txt
ENV IACSTACK_TOOL=tofu

FROM runtime-base AS runner-terraform
COPY --chmod=0644 LICENSES/terraform-1.17.3.txt /usr/share/licenses/iacstack/LICENSES/terraform-1.17.3.txt
COPY --chmod=0644 licensing/native/terraform-NOTICES.txt /usr/share/licenses/iacstack/engines/terraform-NOTICES.txt
RUN test -r /usr/share/licenses/iacstack/engines/terraform-NOTICES.txt
ENV IACSTACK_TOOL=terraform

# The project, inventory and transport dependencies belong to the caller.
FROM python:3.12.16-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS runner-ansible
LABEL io.iacstack.project-license="Apache-2.0"
COPY --chmod=0644 scripts/reference/runtime.py scripts/reference/ansible-alt.lock licensing/native/ansible.lock /usr/share/iacstack/
COPY --from=kubectl /bin/kubectl /usr/local/bin/kubectl
COPY licensing/native/kubectl-NOTICES.txt /usr/share/licenses/iacstack/kubectl-NOTICES.txt
ARG TARGETARCH
RUN chmod 0644 /usr/share/licenses/iacstack/kubectl-NOTICES.txt \
    && case "$TARGETARCH" in \
      amd64) expected=23f2a1f99d2dca163cf73a82ee4746b9c724a4f3f07277f54dc2f3982ff4aff3 ;; \
      arm64) expected=ecd67a14015e0b47a16716fed9cb5bac8f142b26ca5b7904c54a5d3e96c2355c ;; \
      *) exit 1 ;; \
    esac && echo "$expected  /usr/local/bin/kubectl" | sha256sum -c -
ENV IACSTACK_TOOL=ansible
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends bash ca-certificates git jq \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 iacstack \
    && useradd --uid 10001 --gid 10001 --home-dir /tmp --no-create-home --no-log-init iacstack
COPY --from=cli-build /iacstack /usr/local/bin/iacstack
COPY --from=go-source /legal/ /usr/share/licenses/iacstack/
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN chmod 0755 /usr/share/iacstack /usr/share/licenses/iacstack/LICENSES \
    && chmod 0644 /usr/share/licenses/iacstack/LICENSES/lockfile-0.12.2.txt
USER 10001:10001
RUN test -r /usr/share/licenses/iacstack/LICENSES/lockfile-0.12.2.txt
RUN test -r /usr/share/licenses/iacstack/kubectl-NOTICES.txt && test -x /usr/local/bin/kubectl
RUN test -r /usr/share/iacstack/runtime.py && test -r /usr/share/iacstack/ansible.lock && test -r /usr/share/iacstack/ansible-alt.lock
ENTRYPOINT ["bash"]

# The Kind harness uses extra tools for Kubernetes and S3 fixtures.
FROM runner-base AS e2e-tools
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-yaml \
    && rm -rf /var/lib/apt/lists/*
COPY --from=kubectl /bin/kubectl /usr/local/bin/kubectl
COPY --from=awscli /usr/local/aws-cli /usr/local/aws-cli
RUN ln -s /usr/local/aws-cli/v2/current/bin/aws /usr/local/bin/aws
ENV AWS_EC2_METADATA_DISABLED=true
USER 10001:10001

FROM e2e-tools AS e2e-runner-opentofu
COPY --from=fixture-opentofu /usr/local/bin/tofu /usr/local/bin/tofu
COPY --from=fixture-opentofu /usr/share/licenses/iacstack/engines/ /usr/share/licenses/iacstack/engines/

FROM e2e-tools AS e2e-runner-terraform
COPY --from=fixture-terraform /usr/local/bin/terraform /usr/local/bin/terraform
COPY --from=fixture-terraform /usr/share/licenses/iacstack/engines/ /usr/share/licenses/iacstack/engines/

FROM gcr.io/distroless/static-debian13:nonroot AS controller
LABEL io.iacstack.project-license="Apache-2.0"
COPY --from=controller-build /manager /manager
COPY --from=go-source /legal/ /usr/share/licenses/iacstack/
COPY LICENSES/robfig-cron-v3.0.1.txt /usr/share/licenses/iacstack/LICENSES/robfig-cron-v3.0.1.txt
USER 10001:10001
ENTRYPOINT ["/manager"]
