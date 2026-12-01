---
title: Build a custom runner image
description: Extend the official runner or bring your own image with the execution CLI.
weight: 70
---

The controller image is not the runner. Argo starts a Pod for each execution step using the image declared in the template. The runner implements your IaC automation and uses the versioned `iacstack` CLI to communicate through the execution contract. The two official runners contain Bash, Git, jq, CA certificates, the CLI and their respective IaC engine. They run as UID/GID 10001 and use `/tmp` as HOME. They do not include AWS CLI or kubectl.

## Option A — Extend the official runner

Create a Dockerfile in a new build directory (outside the downloaded quickstart files). For example, add curl to the OpenTofu runner. To extend Terraform, use the corresponding Terraform image instead.

```dockerfile
FROM ghcr.io/iacstack/iacstack-runner-opentofu:v0.1.0-alpha.2
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*
USER 10001:10001
```

Install your additional tools, scripts and certificates at build time, pin dependencies where possible, then restore a non-root user. Do not bake credentials into the image.

## Option B — Start with your own base image

Copy the versioned CLI from an official runner with a multi-stage build. This example also copies Terraform; replace it with your existing toolchain if you already provide one.

```dockerfile
FROM ghcr.io/iacstack/iacstack-runner-terraform:v0.1.0-alpha.2 AS contract-cli
FROM debian:trixie-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends bash ca-certificates git jq \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 iacstack \
    && useradd --uid 10001 --gid 10001 --home-dir /tmp --no-create-home iacstack
COPY --from=contract-cli /usr/local/bin/iacstack /usr/local/bin/iacstack
COPY --from=contract-cli /usr/local/bin/terraform /usr/local/bin/terraform
ENV HOME=/tmp TF_IN_AUTOMATION=true TF_INPUT=false
USER 10001:10001
ENTRYPOINT ["bash"]
```

The CLI is at `/usr/local/bin/iacstack` in both release runners. Use a compatible platform and provide a writable output directory (default `/tmp`), the environment/identity needed for Kubernetes API calls when authorization is enabled, and your pipeline's required tools. The controller does not inspect your image or require the official base image. The current release images target Linux/amd64.

## Build, verify and publish

For Option A, authenticate to a registry you control and run:

```bash
IMAGE=ghcr.io/YOUR_ORG/my-iac-runner:v1.0.0
# Replace YOUR_ORG with a writable registry namespace and authenticate first.
docker buildx build --platform linux/amd64 --load -t "$IMAGE" .
docker run --rm --entrypoint /usr/local/bin/iacstack "$IMAGE" --help
docker run --rm "$IMAGE" -ec 'id; git --version; jq --version; tofu version'
docker push "$IMAGE"
```

For Option B, replace `tofu version` with `terraform version`. Use immutable tags or digests for shared deployments. Scan your own image; the project's release security checks cover only the official artifacts. Ensure the Kubernetes nodes can pull the image, including imagePullSecrets on the WorkflowTemplate or its ServiceAccount where required.

## Use the image in a workflow

Complete [Create your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}) first. With the OpenTofu custom image, return to the quickstart directory and keep `IMAGE` and `APP_VERSION` set. Drain active attempts on the alias before updating its template.

```bash
sed "s|ghcr.io/iacstack/iacstack-runner-opentofu:$APP_VERSION|$IMAGE|" \
  my-workflow.yaml > my-workflow-custom-image.yaml
kubectl apply -f my-workflow-custom-image.yaml
kubectl -n platform-system patch iacstack custom-stack --type merge \
  -p '{"spec":{"inputs":{"message":"Hello from my runner"}}}'
```

Check the new Workflow and Pod image and verify the ConfigMap message. For a Terraform custom runner, set both `script.image` and the `IAC_ENGINE` environment value accordingly. A multi-step pipeline may use different images for policy, plan and apply; only steps publishing protocol signals or reading intent need the CLI.

Read [the CLI reference]({{< relref "/docs/reference/execution-cli" >}}) for the contract and [Bring your own workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) for migrating an existing pipeline.
