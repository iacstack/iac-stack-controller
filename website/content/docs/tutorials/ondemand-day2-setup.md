---
title: Prepare the local OnDemand example
linkTitle: Optional Day-2 setup
description: Custom runner, dedicated namespaces and named target permissions.
weight: 65
---

The [Day-2 guide]({{< relref "/docs/tutorials/ondemand-day2" >}}) starts with the workflow. This setup assumes Argo and the v0.5.0 Controller/CLI are installed. It does not install cloud infrastructure or publish an image.

## Runner and namespaces

Use a trusted image with **Bash, jq, sha256sum, kubectl and the matching v0.5.0 iacstack CLI**, plus writable `/tmp` for UID 10001. Ordinary Terraform/OpenTofu runners do not include kubectl; v0.4.0 does not support this feature. The [custom runner guide]({{< relref "/docs/tutorials/custom-runner" >}}) explains extending a toolchain; preserve dependency notices and source obligations. Extend a released v0.5.0 runner with kubectl, or use an equivalent trusted image supplied by your team. Pin the resulting custom image immutably; it is separate from the ordinary released runners.

```bash
set -euo pipefail
RUNNER_IMAGE=YOUR_TRUSTED_DAY2_RUNNER_IMAGE
docker run --rm --entrypoint bash "$RUNNER_IMAGE" -euc \
  'command -v jq kubectl sha256sum >/dev/null; iacstack kubectl run --help >/dev/null'
```

Make the exact image available to the Kubernetes nodes before submitting the stack, using your authorized registry or the image distribution mechanism of your cluster. Keep the example isolated in dedicated namespaces, confirm the current kubeconfig context and set the template's runner image to the same reference. The template uses IfNotPresent; no Never policy is required. If you need a disposable environment, use the [local quickstart]({{< relref "/docs/getting-started/quickstart" >}}).

Initialize the dedicated example namespaces and targets once:

{{< day2-file "setup.yaml" >}}

```bash
kubectl apply -f setup.yaml
```

Argo must watch `day2-operations`. The Controller keeps the usual **two replicas** and **watchAllNamespaces: true** defaults. A deliberately namespace-restricted installation needs explicit watch scope and equivalent scoped permissions; this example changes neither default.

## Permissions and trust

The runner can get/patch only ConfigMaps `local-a` and `local-b` in `day2-targets`. It reads only stack `local-day2` and can patch its status; Argo task-result writes stay in the operation namespace. This is trusted platform code, not a claim-only admission policy. The actual claim still validates attempt, UID and authorization before mutation.

No generic requester role is installed. Maintainers need get on the stack and create/get on requests; reading request status does not require Argo. Establish effective target authorization before delegating creation. [API contract](https://github.com/iacstack/iac-stack-controller/blob/main/docs/run-request-api.md).

Reapplying setup initializes target data again; do not reset an active experiment. Return to [workflow → alias → stack]({{< relref "/docs/tutorials/ondemand-day2" >}}).

## Cleanup

After all attempts finish, use the dedicated lab's teardown or remove only the example namespaces you created. Deleting the stack retains the ConfigMaps. Terminal request retention belongs to the maintainer; preserve required evidence before removing the operation namespace.
