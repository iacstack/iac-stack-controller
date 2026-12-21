---
title: Helm upgrades and uninstall
description: Upgrade the controller, roll back its configuration, and preserve IaCStacks and state.
weight: 17
---

Use the [installation guide]({{< relref "/docs/getting-started/helm" >}}) to install the controller. Keep the values for your release in version control. The chart creates an immutable ConfigMap from those values and rolls the controller Pods when the configuration changes.

## Upgrade the controller and CRDs

The [contract compatibility policy](https://github.com/iacstack/iac-stack-controller/blob/main/RELEASE_PROCESS.md#contract-compatibility-policy) explains which upgrade path is tested for every release and how breaking changes are announced.

The CRD schemas are unchanged from v0.3.0 to v0.4.0. On an intact v0.3.0 installation, preserve the CRDs, Helm values, namespaces and state; run `helm upgrade` with chart `0.4.0` and verify an existing stack. If you override the controller image, update that pin separately. Do not expand watch scope as a side effect of updating.

For the alpha.2 to v0.1.0 transition, use the [version-specific CRD migration in Troubleshooting]({{< relref "/docs/operations/troubleshooting#upgrade-alpha2-alpha3" >}}).

For an upgrade from v0.1.0 to v0.1.1, the bundled CRDs are unchanged; skip the manual CRD update and go straight to `helm upgrade` with your saved values. [Kind upgrade tests](https://github.com/iacstack/iac-stack-controller/actions/runs/49851679971) passed with Terraform and OpenTofu and verified preservation of existing stacks and backend state.

1. Inspect the stacks and active workflows. Let active attempts finish before changing an alias, WorkflowTemplate, ServiceAccount, or contract. Keep the current chart version, values, and CRD revision available for recovery.
2. Read the target release notes and save the existing stack definitions and infrastructure state. If the CRD schema changes, review the compatibility requirements and apply the target manifest explicitly. In a GitOps setup, let the application that owns the CRD apply it first.
3. Upgrade the chart with the intended version and your values. Verify the rollout and inspect the conditions on an existing stack.

For v0.3.0, install or update all three CRDs (`IaCStack`, `IaCStackApproval`, and `IaCStackReconcileRequest`) from the selected chart before changing the controller. Apply existing CRDs in place; never delete or recreate them. Keep the existing stack namespace and backend state. If GitOps already owns the CRDs, update them there and wait for establishment rather than applying them from a second manager.

With v0.4.0 available and your saved `values.yaml` in hand, a manual upgrade in `platform-system` looks like this:

```bash
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.4.0
```

Run this block before `helm upgrade` only if an older installation needs the CRD update. If an existing manager owns the CRDs, have it apply the same manifests instead. Do not force ownership conflicts.

```bash
helm show crds "$CHART" --version "$CHART_VERSION" > iacstack-crd.yaml
kubectl apply --server-side -f iacstack-crd.yaml
kubectl wait --for=condition=Established --timeout=60s \
  crd/iacstacks.iacstack.io crd/iacstackapprovals.iacstack.io \
  crd/iacstackreconcilerequests.iacstack.io
```

```bash
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --values values.yaml --wait --timeout 4m
kubectl -n platform-system get iacstack
```

Helm installs the selected chart’s bundled CRDs on a fresh install and leaves existing CRDs in place. If another application manages them, let it apply the selected version of all bundled CRDs first and then pass `--skip-crds` to Helm on installation. [Helm CRD lifecycle](https://helm.sh/docs/topics/charts/#limitations-on-crds)

For v0.2.0 to v0.3.0 upgrades, set `controller.watchAllNamespaces: false` explicitly if you want to keep the previous watch scope. Preserve `controller.stackNamespace`, aliases with a fixed `namespace`, templates, ServiceAccounts and backend state. Do not let two controllers watch the same stack. To adopt per-domain execution later, install the prerequisites from the [installation guide]({{< relref "/docs/getting-started/helm" >}}) in each namespace and verify with a test stack before moving aliases. Enabling cluster scope does not require moving CRs or changing their backends.

## Roll back the release

Use `helm history iacstack-controller -n platform-system` to identify the previous compatible revision. For example, restore revision 1 with:

```bash
helm rollback iacstack-controller 1 --namespace platform-system --wait --timeout 4m
kubectl -n platform-system get iacstack
```

A Helm rollback restores the controller and its configuration. It leaves the CRD schema and Terraform/OpenTofu state at their current revisions. Check schema compatibility before rolling back the controller. If the controller was installed with Kustomize, plan the handoff of the existing workload and RBAC to Helm. Keep a single active controller for the watched namespace and preserve the CRD, stacks, and backend state.

## Uninstall the controller

Finish active workflows and settle the lifecycle of stacks before uninstalling. If a stack uses `Destroy`, complete and verify its teardown while a compatible controller and workflow still run. The uninstall command removes only the Helm release's components.

```bash
helm uninstall iacstack-controller --namespace platform-system --wait
kubectl get crd iacstacks.iacstack.io
kubectl -n platform-system get iacstack
```

The CRD, surviving stacks, state, and resources managed by their workflows are preserved. Leave the CRD and the stack namespace in place if those stacks need to be resumed or inspected.
