# syntax=docker/dockerfile:1

FROM --platform=$BUILDPLATFORM golang:1.26.12-bookworm AS go-source
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY api ./api
COPY cmd ./cmd
COPY internal ./internal
COPY LICENSE NOTICE THIRD_PARTY_NOTICES.md ./
COPY LICENSES ./LICENSES
COPY scripts/collect-licenses.sh ./scripts/collect-licenses.sh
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

FROM hashicorp/terraform:1.17.2 AS terraform
FROM ghcr.io/opentofu/opentofu:1.13.11-minimal AS opentofu
FROM registry.k8s.io/kubectl:v1.35.0 AS kubectl
FROM docker.io/amazon/aws-cli:2.27.41 AS awscli

FROM debian:trixie-slim AS runner-base
# This annotation scopes only the project-authored payload; see packaged notices.
LABEL io.iacstack.project-license="AGPL-3.0-only"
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

FROM runner-base AS runner-opentofu
COPY --from=opentofu /usr/local/bin/tofu /usr/local/bin/tofu
COPY LICENSES/opentofu-1.13.11.txt /usr/share/licenses/iacstack/LICENSES/opentofu-1.13.11.txt

FROM runner-base AS runner-terraform
COPY --from=terraform /bin/terraform /usr/local/bin/terraform
COPY LICENSES/terraform-1.17.2.txt /usr/share/licenses/iacstack/LICENSES/terraform-1.17.2.txt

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
COPY --from=runner-opentofu /usr/local/bin/tofu /usr/local/bin/tofu

FROM e2e-tools AS e2e-runner-terraform
COPY --from=runner-terraform /usr/local/bin/terraform /usr/local/bin/terraform

FROM gcr.io/distroless/static-debian13:nonroot AS controller
LABEL io.iacstack.project-license="AGPL-3.0-only"
COPY --from=controller-build /manager /manager
COPY --from=go-source /legal/ /usr/share/licenses/iacstack/
COPY LICENSES/robfig-cron-v3.0.1.txt /usr/share/licenses/iacstack/LICENSES/robfig-cron-v3.0.1.txt
USER 10001:10001
ENTRYPOINT ["/manager"]
