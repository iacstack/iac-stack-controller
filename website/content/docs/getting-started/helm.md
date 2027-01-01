---
title: Install on Kubernetes with Helm
linkTitle: Install with Helm
description: Let stacks name trusted templates in a fixed execution namespace. Keep existing workflow aliases.
weight: 20
---

## New v0.9.1 installation

**Trying Composition?** Follow the [Kind Quickstart]({{< relref "/docs/getting-started/composition-kind" >}}) instead of running the block below. It installs the optional CRD and sets up a catalog. If the Controller is already installed, see [how to upgrade]({{< relref "/docs/operations/helm-lifecycle#upgrade-091" >}}).

For a Controller-only install with default settings, use a test cluster with **Argo Workflows already installed in the `argo` namespace**. The chart creates seven core CRDs and RBAC, including permissions in the Argo namespace. Check the context and engine pods before continuing.

```bash
kubectl config current-context
kubectl get pods -n argo
```

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.9.1 -n iacstack-system --create-namespace --wait
kubectl get pods -n iacstack-system
```

Check that the Controller pods are `Running` and their containers are ready. The chart does not install your workflow or create a Stack. Do not repeat the install with an older version.

## Previous versions

[v0.9.0 · Choose which extensions to install]({{< relref "/docs/platform-090/installation" >}})

Upgrading an installation? Follow the [migration guide]({{< relref "/docs/operations/helm-lifecycle" >}}).

## Default installation

Helm installs the controller, its RBAC and seven CRDs. Install your chosen engine separately. If you followed a Quickstart, inspect the existing release instead of installing it again.

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.9.1 -n iacstack-system --create-namespace --wait
```

```bash
helm get values iacstack-controller -n iacstack-system --all
kubectl get pods -n iacstack-system
```

### Why do the Quickstarts use `-f`?

The [published values](https://github.com/iacstack/iac-stack-controller/blob/v0.9.1/charts/iacstack-controller/values.yaml) assume the Argo alias `iacstack`, a template of the same name and the `iacstack-executor` ServiceAccount in the stack namespace. The chart does not install the example automation.

| Setting | Behavior in 0.9.1 |
| --- | --- |
| `-n iacstack-system` | Release namespace. An empty `controller.stackNamespace` falls back to this namespace and anchors leader election. |
| `controller.watchAllNamespaces: true` | Observes stacks across namespaces. The runner still needs its own permissions. |
| `replicaCount: 2`, `controller.workers: 4`, `controller.leaderElection: true` | Two replicas with leader election and four configured workers. |
| `workflows` | List of aliases. A single entry is the implicit default. With several aliases, set `defaultWorkflow`. |
| `nativeWorkflows: []` | Native lookup is off. Each native profile requires an exact `stackNamespace`. |

The Quickstarts use `-f` to register `terraform-manual` or `ansible-manual` with managed approval, review digest and `ControllerClaimV1`. Argo uses `templateRef` in `argo`. Tekton uses `pipelineRef` with the admitted spec digest in `tekton`. Install `workflow.yaml` separately. Use `-n` on stack commands to choose their namespace.

[Kind]({{< relref "/docs/getting-started/quickstart" >}}) · [EKS]({{< relref "/docs/eks-labs/s3" >}}) · [Kind + Ansible]({{< relref "/docs/getting-started/ansible-kind" >}})

## Optional native profile with OpenTofu {#hello-stack}

This independent lab supports the `hello-stack` tutorials. Start with **a separate empty cluster**. The profile limits observation to `platform-system` and execution to `argo-workflows`. Complete all three steps before creating the stack.

### 1. Check the execution namespace

This profile is for the OpenTofu labs with Argo. Use an isolated test cluster with a default StorageClass. Check the context before installing Argo in `argo-workflows`.

```bash
kubectl config current-context
```

```bash
helm install argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm -n argo-workflows --create-namespace --wait
kubectl get crd workflows.argoproj.io workflowtemplates.argoproj.io
kubectl get pods -n argo-workflows
kubectl get storageclass
```

### 2. Set one profile for the stack namespace

These [Kubernetes values](https://github.com/iacstack/iac-stack-controller/blob/a72facdeab71adc8aebec89c1448101f6efdea6c/website/static/examples/kind-lab/quickstart-values.yaml) allow stacks in `platform-system` to name a trusted WorkflowTemplate in `argo-workflows`. The profile fixes the runner identity. No alias or extra CRD is needed.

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

The [stack](https://github.com/iacstack/iac-stack-controller/blob/a72facdeab71adc8aebec89c1448101f6efdea6c/website/static/examples/v0.9.1/kind-lab/quickstart-stack.yaml) sets `spec.workflowRef.name` to `iacstack-kind-review`. The [EKS profile](https://github.com/iacstack/iac-stack-controller/blob/a72facdeab71adc8aebec89c1448101f6efdea6c/website/static/examples/eks-lab/quickstart-native.yaml) uses a different runner for `iacstack-manual-aws-sg`. Keep each example in its own lab.

### 3. Install once

Use a fresh cluster. The chart installs the controller, RBAC and seven CRDs. Wait for `deployed`.

```bash
VERSION=v0.9.1
REF=a72facdeab71adc8aebec89c1448101f6efdea6c
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```


Only for tutorials that use `hello-stack`, register the template and create the stack.

```bash
kubectl create -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/v0.9.1/kind-lab/quickstart-manual.yaml
kubectl create -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/v0.9.1/kind-lab/quickstart-stack.yaml
```

Follow the [manual review]({{< relref "/docs/getting-started/manual-quickstart" >}}) for `hello-stack` in `platform-system`. Verify creation of the `hello-stack` ServiceAccount in `iacstack-quickstart` and wait for `Verified` and `Confirmed`.

## RBAC and namespaces {#rbac-and-namespaces}

Reserve writes in the execution namespace for trusted maintainers. A profile fixes the namespace and ServiceAccount. Restrict names, images, sources and inputs through external admission policies. RBAC on stacks alone cannot enforce those restrictions. [Runner identity and permissions]({{< relref "/docs/operations/rbac-identity" >}}).

Argo is the default. A profile with `engine: tekton` selects a namespaced Pipeline instead. Tekton requires explicit configuration. Install the chosen engine separately. Use one profile per stack namespace. The controller watches the native objects. Adding a compatible template there needs no change to Helm values. Changing the profile does.

## Keep existing aliases

Native lookup is opt-in. The chart still defaults to a static `iacstack` alias, `namespaceMode: stack` and `controller.watchAllNamespaces: true`. A static alias in `workflows` wins on a name collision. An omitted `workflowRef` uses the static default. With only native profiles, supply an explicit name. Use the full values file on upgrade. Helm replaces lists, including when using `--reuse-values`.

An unavailable static alias blocks the attempt. There is no same-name fallback to another profile or engine. Check collisions before removing aliases. Publish only in protected namespaces and review [Tekton roles]({{< relref "/docs/reference/tekton-roles" >}}) before permitting helpers or external references.
