---
title: Helm upgrades and uninstall
description: Upgrade the controller, roll back its configuration, and preserve IaCStacks and state.
weight: 17
---

Use the [installation guide]({{< relref "/docs/getting-started/helm" >}}) to install the controller. Keep the values for your release in version control. The chart creates an immutable ConfigMap from those values and rolls the controller Pods when the configuration changes.

## Register or change a workflow alias

The `workflows` values list is the catalog in the current release. Applying a WorkflowTemplate does not register an alias. Add a reviewed entry to the full version-controlled values file, preserve all other entries and the default, and follow the upgrade procedure for the installed version. Do not rely on `--reuse-values` to merge a list. Configuration changes roll the controller; drain active attempts first. Limit registry changes to trusted platform maintainers. A separate opt-in dynamic registry is a proposed evolution, not a released CRD or a hot-reload facility.

## Upgrade from v0.5.0 to v0.6.0

Use an isolated environment. Start with the verified local chart archive, controller image digest, matching plugin and runner, and reviewed values. Set `CHART_PACKAGE` to the archive path and `REVIEWED_VALUES` to the complete values file. Set `NAMESPACE` and `RELEASE_NAME` to your existing release. Check the context, release history and CRD field managers. On a fresh cluster, install the matching engine first. Helm can install all seven CRDs on first install. The controller chart does not install the external engine.

For an upgrade, quiesce writers, finish active attempts, save values and state, and record stack UIDs, bindings and state lineage. Keep the four existing CRDs and add Claim, RetryRequest and CheckRequest. Inspect the exact package before changing the cluster.

Helm 3.19 can concatenate definitions without document separators in `helm show crds`. Preserve the individual files from the verified archive.

```bash
: "${CHART_PACKAGE:?}" "${REVIEWED_VALUES:?}" "${RELEASE_NAME:?}" "${NAMESPACE:?}"
helm show chart "$CHART_PACKAGE"
STAGE="$(mktemp -d)"
tar -xzf "$CHART_PACKAGE" -C "$STAGE" iacstack-controller/crds
CRD_DIR="$STAGE/iacstack-controller/crds"
kubectl diff --server-side -f "$CRD_DIR"
```

A diff exit code of 1 indicates differences. Investigate errors or ownership conflicts before continuing. Have the existing CRD manager apply the seven files in `$CRD_DIR` **in place**. Never force a field ownership transfer. Helm upgrades do not update CRDs automatically. Verify all seven before upgrading the controller.

```bash
kubectl wait --for=condition=Established --timeout=120s \
  crd/iacstacks.iacstack.io crd/iacstackapprovals.iacstack.io \
  crd/iacstackreconcilerequests.iacstack.io crd/iacstackrunrequests.iacstack.io \
  crd/iacstackclaims.iacstack.io crd/iacstackretryrequests.iacstack.io \
  crd/iacstackcheckrequests.iacstack.io
helm upgrade "$RELEASE_NAME" "$CHART_PACKAGE" --namespace "$NAMESPACE" \
  --values "$REVIEWED_VALUES" --wait --timeout 5m
```

Compare the original stack UID, state key, lineage, resource identity and observed results before admitting new work. Only consider rollback after draining requests and verifying compatibility with the old binary and aliases. Keep all seven CRDs. Helm rollback cannot reverse provider changes or enforce v0.6.0 controls with v0.5.0. If a new claim, pending decision, calendar, check or Tekton integration is required, stop and plan a forward recovery. [Migration limits]({{< relref "/docs/reference/qualification-v060" >}}).

## Historical upgrade from v0.4.0 to v0.5.0

Read the [v0.5.0 release notes](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.5.0) and the [contract compatibility policy](https://github.com/iacstack/iac-stack-controller/blob/main/RELEASE_PROCESS.md#contract-compatibility-policy). Helm does not upgrade CRDs already installed in the cluster. This release uses **four CRDs**: IaCStack, IaCStackApproval, IaCStackReconcileRequest and IaCStackRunRequest.

1. Finish active attempts before changing the controller, aliases, templates or runner versions. Save the current chart revision and values, stack definitions and the backend's state backup. Record an existing stack UID and preserve its namespace, backend identity and state key.
2. Apply all four CRDs from the **v0.5.0 tag in place**, then wait for all four to be Established. Never delete/recreate a CRD or stack to upgrade it. If GitOps or another manager owns the CRDs, have that owner apply these exact tag manifests first; do not force ownership conflicts.
3. Upgrade the chart with reused values. Preserve workflow aliases, templates, ServiceAccounts and watch scope. The defaults remain **two replicas** and **controller.watchAllNamespaces: true**; an intentionally restricted installation keeps its explicit override.

The example below upgrades the existing release in `platform-system`. Replace `hello-stack` with a stack you already own. Keep the values backup private and review it before use.

```bash
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.5.0
STACK=hello-stack
STACK_UID=$(kubectl -n platform-system get iacstack "$STACK" -o jsonpath='{.metadata.uid}')
helm get values iacstack-controller -n platform-system -o yaml > values.yaml
```

This Helm-owned CRD example also needs `jq`. Confirm that `helm` owns `spec.versions` on every existing CRD; the fourth may be absent on v0.4.0. If GitOps or another manager owns a CRD, stop and use that owner's delivery path instead. A field-manager name is ownership bookkeeping, not extra Kubernetes permission.

```bash
kubectl get crd iacstacks.iacstack.io iacstackapprovals.iacstack.io \
  iacstackreconcilerequests.iacstack.io iacstackrunrequests.iacstack.io \
  --ignore-not-found --show-managed-fields -o json |
  jq -e '
    [.items[].metadata.name] as $names |
    ($names | index("iacstacks.iacstack.io") != null) and
    ($names | index("iacstackapprovals.iacstack.io") != null) and
    ($names | index("iacstackreconcilerequests.iacstack.io") != null) and
    all(.items[]; any(.metadata.managedFields[]?;
      .manager == "helm" and .fieldsV1["f:spec"]["f:versions"] != null))' || {
    printf '%s\n' 'CRD owner is not verified as helm; use the existing CRD manager.' >&2
    exit 1
  }
```

Apply the released CRD manifests **before** `helm upgrade`:

```bash
CRD_BASE=https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.5.0/charts/iacstack-controller/crds
kubectl apply --server-side --field-manager=helm \
  -f "$CRD_BASE/iacstack.yaml" \
  -f "$CRD_BASE/approval.yaml" \
  -f "$CRD_BASE/reconcile-request.yaml" \
  -f "$CRD_BASE/run-request.yaml"
kubectl wait --for=condition=Established --timeout=120s \
  crd/iacstacks.iacstack.io crd/iacstackapprovals.iacstack.io \
  crd/iacstackreconcilerequests.iacstack.io crd/iacstackrunrequests.iacstack.io
```

The command below updates the controller image to v0.5.0 and clears an old image digest override. If your policy pins by digest, replace the empty `image.digest` with the verified v0.5.0 digest from the release. Keep the remaining saved values and alias registrations.

```bash
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --reuse-values --values values.yaml \
  --set-string image.tag=v0.5.0 --set-string image.digest="" --wait --timeout 4m
test "$(kubectl -n platform-system get iacstack "$STACK" -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
kubectl -n platform-system get iacstack "$STACK"
```

Check the rollout, the existing stack's status and the same backend/state key. Runner images belong to your WorkflowTemplates, so update their pins separately when needed; do not edit an active attempt. Individual OnDemand requests need compatible v0.5.0 Controller, CRDs and runner CLI. The [RunRequest reference]({{< relref "/docs/reference/run-requests" >}}) describes that opt-in contract.

On a fresh install, Helm installs the selected chart's bundled CRDs. If another application owns them, let it apply all four first and use `--skip-crds` for Helm installation. [Helm CRD lifecycle](https://helm.sh/docs/topics/charts/#limitations-on-crds).

### Earlier upgrade paths

The v0.3.0 → v0.4.0 schemas were unchanged. The historical [v0.1.0 → v0.1.1 Kind upgrade tests](https://github.com/iacstack/iac-stack-controller/actions/runs/49851679971) checked both engines and preserved existing stacks and backend state; those results do not replace the v0.5.0 acceptance.

For v0.2.0 → v0.3.0, explicitly set `controller.watchAllNamespaces: false` to retain the older watch scope. Preserve `controller.stackNamespace`, fixed-namespace aliases and backend state. Do not let two controllers watch the same stack or move a stack/backend merely to enable cluster-wide watch.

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
