---
title: Prepare the Policy Gate example environment
linkTitle: Optional Gate setup
description: Runner, Kind, namespaces and permissions separate from learning the workflow.
weight: 37
---

The [integration guide]({{< relref "/docs/tutorials/policy-gate" >}}) starts with the workflow. This page prepares optional infrastructure to run it without using an existing cluster.

## Example runner

The runner includes Terraform or OpenTofu, IaC Stack CLI v0.4.0, Gate v1.1.0, kubectl and the package's small scripts. It derives from pinned public runners; the builder verifies the Gate binary and does not publish images.

{{< policy-gate-file "Dockerfile" >}}

For your own runtime, preserve the output contract and adapt `runner-image`, source, backend and permissions. The bundled module is pinned to a Git revision; the image/example revision is recorded separately.

## Disposable Kind

Prerequisites: Bash, Linux/WSL amd64, Docker, Kind, kubectl, Helm, curl and Git in PATH. [Download the package]({{< site-asset "examples/policy-gate/source.zip" >}}), extract it and run in that directory:

```bash
set -euo pipefail
ENGINE=terraform # or opentofu
EXAMPLE_REVISION={{< policy-gate-revision >}}
IMAGE=iacstack-policy-example-${ENGINE}:example
RUN=policy-gate-$(date -u +%Y%m%d%H%M%S)
bash build-runner.sh "$ENGINE" "$IMAGE" "$EXAMPLE_REVISION"
bash kind-example.sh up "$RUN" "$ENGINE" "$IMAGE" "$EXAMPLE_REVISION"
source "${TMPDIR:-/tmp}/iacstack-policy-examples-$(id -u)/$RUN/use.sh"
```

Setup selects the engine's static manifest and substitutes only the configurable image. It installs verified Argo/Controller versions, creates an exclusive kubeconfig and waits for readiness. It uses no AWS, previous cluster or renderer. Keep run files outside the site and Git.

This general lab uses the published defaults: `replicaCount: 2` and `controller.watchAllNamespaces: true`. Leader election coordinates the replicas. Namespace-restricted or single-replica experiments require an intentional override; retain suitable RBAC for the namespaces you use.

{{< policy-gate-file "controller-values.yaml" >}}

The environment supplies `policy-runner` and scoped transport, target and state permissions. The runner is trusted platform code; status patch access is not claim-only admission. [Complete RBAC]({{< site-asset "examples/policy-gate/rbac.yaml" >}}).

Return to [step 1 of the guide]({{< relref "/docs/tutorials/policy-gate" >}}) to read/install the objects and exercise the three paths. Install a compatible Argo CLI if choosing the CLI approval route.

## Cleanup

```bash
bash kind-example.sh down "$RUN"
```

This removes only the run's owned Kind cluster. Verified images/downloads remain as local cache. In your real environment, use your team's teardown procedure; do not replace another installation's values, credentials or permissions with these examples.
