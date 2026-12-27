---
title: Install on Kubernetes
description: Let stacks name trusted templates in a fixed execution namespace. Keep existing workflow aliases.
weight: 20
---

**v0.8.5.** Upgrading an installation? Follow the [migration guide]({{< relref "/docs/operations/helm-lifecycle" >}}).

For a first manual approval, follow one complete guide. This page explains its Helm settings.

[Existing Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) · [Kind from scratch]({{< relref "/docs/getting-started/quickstart" >}}) · [EKS · S3]({{< relref "/docs/eks-labs/s3" >}})

## 1. Check the execution namespace

For the commands below, use the same terminal after step 1 and the Argo installation in step 2 of the [Kubernetes quickstart]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}). Require the original isolated cluster, healthy Argo Pods and a default StorageClass.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl get crd workflows.argoproj.io workflowtemplates.argoproj.io
kubectl get pods -n argo-workflows
kubectl get storageclass
```

## 2. Set one profile for the stack namespace

These [Kubernetes and Kind values](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/kind-lab/quickstart-values.yaml) allow stacks in `platform-system` to name a trusted WorkflowTemplate in `argo-workflows`. The profile fixes the runner identity. No alias or extra CRD is needed.

```yaml
controller:
  stackNamespace: platform-system
  watchAllNamespaces: false
workflows: []
nativeWorkflows:
  - stackNamespace: platform-system
    namespace: argo-workflows
    serviceAccountName: iacstack-quickstart
```

The [stack](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/kind-lab/quickstart-stack.yaml) sets `spec.workflowRef.name` to `iacstack-kind-review`. The [EKS profile](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/eks-lab/quickstart-native.yaml) uses a different runner for `iacstack-manual-aws-sg`. Keep each example in its own lab.

## 3. Install once

Skip this block if you already installed the controller in the quickstart. On a fresh cluster the chart installs the controller, its RBAC and seven CRDs. Wait for `deployed`.

```bash
VERSION=v0.8.5
REF=v0.8.5
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

Continue at step 3 of the [Kubernetes guide]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}). It installs the template, runner permissions and storage, submits the stack and guides you through reviewing and approving the plan.

## RBAC and namespaces {#rbac-and-namespaces}

Reserve writes in the execution namespace for trusted maintainers. A profile fixes the namespace and ServiceAccount. Restrict names, images, sources and inputs through external admission policies. RBAC on stacks alone cannot enforce those restrictions. [Runner identity and permissions]({{< relref "/docs/operations/rbac-identity" >}}).

Argo is the default. A profile with `engine: tekton` selects a namespaced Pipeline instead. Tekton requires explicit configuration. Install the chosen engine separately. Use one profile per stack namespace. The controller watches the native objects. Adding a compatible template there needs no change to Helm values. Changing the profile does.

## Keep existing aliases

Native lookup is opt-in. The chart still defaults to a static `iacstack` alias, `namespaceMode: stack` and `controller.watchAllNamespaces: true`. A static alias in `workflows` wins on a name collision. An omitted `workflowRef` uses the static default. With only native profiles, supply an explicit name. Use the full values file on upgrade. Helm replaces lists, including when using `--reuse-values`.

An unavailable static alias blocks the attempt. There is no same-name fallback to another profile or engine. Check collisions before removing aliases. Publish only in protected namespaces and review [Tekton roles]({{< relref "/docs/reference/tekton-roles" >}}) before permitting helpers or external references.
