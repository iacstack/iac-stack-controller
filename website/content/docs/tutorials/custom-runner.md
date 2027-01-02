---
title: Build a custom runner image
description: Extend the reference runner or bring your own image with the execution CLI.
weight: 70
---

**Choose your runner.** Teams can use their own image with providers, plugins, Ansible collections and internal certificates. The controller coordinates attempts. The engine and runner execute them. The requirement is compatibility with the selected [profile contract]({{< relref "/docs/reference/execution-contract" >}}).

The reference images include Bash, Git, jq, CA certificates, the `iacstack` CLI and Terraform or OpenTofu. They run as UID/GID 10001 with `HOME=/tmp`. Only install kubectl or AWS CLI when the script needs them. See [Kind with Ansible]({{< relref "/docs/getting-started/ansible-kind" >}}) for another custom image.

## Option A — Extend the reference runner

Create a Dockerfile in a new build directory (outside the downloaded quickstart files). For example, add curl to the OpenTofu runner. To extend Terraform, use the corresponding Terraform image instead.

```dockerfile
FROM ghcr.io/iacstack/iacstack-runner-opentofu:v0.9.2
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*
USER 10001:10001
```

Install your additional tools, scripts and certificates at build time, pin dependencies where possible, then restore a non-root user. Do not bake credentials into the image.

## Option B — Start with your own base image

The Dockerfile below does not use any project image, even as a build stage. It compiles the CLI from tag `v0.9.2` and copies OpenTofu from its upstream distribution into a Debian base. Use a new build directory. If you already have a toolchain, keep it and add only the CLI.

```dockerfile
# syntax=docker/dockerfile:1
FROM --platform=$BUILDPLATFORM golang:1.26.12-bookworm AS cli-build
ARG TARGETOS
ARG TARGETARCH
WORKDIR /src
RUN git clone --depth 1 --branch v0.9.2 https://github.com/iacstack/iac-stack-controller.git .
RUN CGO_ENABLED=0 GOOS="$TARGETOS" GOARCH="$TARGETARCH" \
    go build -mod=readonly -trimpath -o /iacstack ./cmd/iacstack

FROM ghcr.io/opentofu/opentofu:1.13.11-minimal AS engine
FROM debian:trixie-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends bash ca-certificates git jq \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 iacstack \
    && useradd --uid 10001 --gid 10001 --home-dir /tmp --no-create-home --no-log-init iacstack
COPY --from=cli-build /iacstack /usr/local/bin/iacstack
COPY --from=cli-build /src/LICENSE /src/NOTICE /src/THIRD_PARTY_NOTICES.md /usr/share/licenses/iacstack/
COPY --from=engine /usr/local/bin/tofu /usr/local/bin/tofu
ENV HOME=/tmp TF_IN_AUTOMATION=true TF_INPUT=false
USER 10001:10001
ENTRYPOINT ["bash"]
```

The simplest way to connect a pipeline to the controller is the `iacstack` CLI. It reads intent and writes contract signals. Expose them as global parameters in Argo or task results in Tekton. For a quicker build, copy the prebuilt `/usr/local/bin/iacstack` from a reference runner at the same version in a separate Docker stage. The release does not publish a separate executable download on GitHub. Either way, provide a writable output directory (default `/tmp`) and the identity required for Kubernetes API calls if authorization is enabled. See [RBAC and identity]({{< relref "/docs/operations/rbac-identity" >}}) for Kubernetes and provider credentials.

## Build, verify and publish

For either option, authenticate to a registry you control and run:

```bash
IMAGE=ghcr.io/YOUR_ORG/my-iac-runner:v1.0.0
# Replace YOUR_ORG with a writable registry namespace and authenticate first.
docker buildx build --platform linux/amd64 --load -t "$IMAGE" .
docker run --rm --entrypoint /usr/local/bin/iacstack "$IMAGE" --help
docker run --rm --entrypoint bash "$IMAGE" -ec 'id; git --version; jq --version; tofu version'
docker push "$IMAGE"
```

Use immutable tags or digests for shared deployments. Scan your own image; the project's release security checks cover only the official artifacts. Ensure the Kubernetes nodes can pull the image, including imagePullSecrets on the WorkflowTemplate or its ServiceAccount where required.

## Use your image in a workflow

Copy the [workflow]({{< relref "/docs/tutorials/create-workflow" >}}) and change `image` on the steps that need your tools. Keep Git available during checkout. A custom OpenTofu runner needs scripts that invoke `tofu`. The Terraform example calls `terraform`. Verify tools and plugins before publishing.

On Argo, review containers and initContainers. On Tekton, update the Task steps and refresh the digest of the admitted Pipeline. Validate the copy before registering the profile. Preserve existing attempts and artifacts until migration finishes.
