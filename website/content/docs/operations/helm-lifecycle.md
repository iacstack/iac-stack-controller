---
title: Helm upgrades and uninstall
description: Upgrade the controller, roll back its configuration, and preserve IaCStacks and state.
weight: 17
---

## Before upgrading to 0.9.2 {#upgrade-092}

Fresh installations store the seven core resources and optional Composition as `v1beta1`. Helm does not upgrade existing CRDs automatically. Review `status.storedVersions`, clients and admission policies before planning an upgrade. Changing the default does not convert older objects. Preserve both served versions and storage history. Never apply alpha-only CRDs over beta data. [Decision and limits](https://github.com/iacstack/iac-stack-controller/blob/v0.9.2/docs/adr/0043-beta-new-installations.md).

The procedures below are historical.

## From v0.9.0 to v0.9.1 {#upgrade-091}

1. **Upgrade the [v0.9.1 CLI]({{< relref "/docs/getting-started/install-cli#cli-091" >}}) and other readers first.** The newer CLI understands both versions. Use `kubectl iacstack status NAME -n NAMESPACE -o json` in scripts. The default table changed even through pipes. Use `--legacy` for the previous support keys.
2. **Update CRDs before rolling the Controller.** Use the [v0.9.1 schemas](https://github.com/iacstack/iac-stack-controller/tree/v0.9.1/config/crd) and check the optional CRD separately if you use Composition. Helm does not automatically upgrade existing CRDs from `crds/`.
3. **Roll out the Controller** with the released chart and image, preserving reviewed values. Check the context and namespace. `kubectl iacstack version` checks the client, not the image running in the cluster.
4. **Inspect an existing Stack.** [Read v0.9.1 status]({{< relref "/docs/reference/operator-cli#operational-status" >}}). If the summary is missing, do not start another run just to populate it. Check the observed generation and evidence in the [migration and rollback guide](https://github.com/iacstack/iac-stack-controller/blob/v0.9.1/docs/operational-status-v0.9.1.md#migration-and-rollback).

The following steps cover older installations.

[v0.9.0 · Guarded return to 0.8.7]({{< relref "/docs/platform-090/installation" >}})

**v0.8.5** Match the controller, chart, plugin and runner versions. The [installation guide]({{< relref "/docs/getting-started/helm" >}}) covers new installations.

## Upgrade from v0.8.0 to v0.8.5

Keep existing workflows until the upgrade has been verified. Apply the 0.8.5 CRDs and upgrade the controller before enabling `outputs`, `inputRefs` or `executionData`. Use a compatible runner and pin the script revision that collects results. Collecting execution metadata requires an explicit opt-in in the workflow.

Test rollback before enabling composition. Version 0.8.0 cannot resolve references between stacks. If existing references or executions depend on the new fields, pause new attempts and keep the compatible reader until migration is complete. Helm rollback preserves the installed CRDs and infrastructure state.

Both versions use **seven** namespaced resources. Update the schemas in place before Helm. A new registry CRD is unnecessary. Start with the current static integrations and the same watch scope. Enable native profiles and scheduled read-only checks separately after migration.

### 1. Check the release and pause new work

Set `NAMESPACE` and `RELEASE_NAME` to the installed release. Use an approved local chart archive in `CHART_PACKAGE` and the complete reviewed values file in `REVIEWED_VALUES`. Confirm the cluster, release revision, image digest, scope and authorization. Save existing values and backend state privately.

```bash
kubectl config current-context
helm history "$RELEASE_NAME" -n "$NAMESPACE"
helm show chart "$CHART_PACKAGE"
```

Drain all attempts, decisions and claims. Record stack UIDs, execution bindings, resource IDs, state keys and lineage. Keep the existing template and runner until the last attempt finishes. Never allow two controllers to own the same stack.

Keep existing string inputs quoted. Enforce string-only writes while any old component remains. Enable [native JSON values]({{< relref "/docs/reference/iacstack-api#json-inputs" >}}) only after verifying the CRDs, controller, clients, integrations and runners. A type change may change intent identity.

### 2. Inspect all seven CRDs

Helm 3.19 can concatenate definitions without separators in `helm show crds`. Extract individual files from the verified chart. Save the current names and UIDs for comparison.

```bash
STAGE="$(mktemp -d)"
tar -xzf "$CHART_PACKAGE" -C "$STAGE" iacstack-controller/crds
CRD_DIR="$STAGE/iacstack-controller/crds"
kubectl get -f "$CRD_DIR" -o custom-columns=NAME:.metadata.name,UID:.metadata.uid
kubectl diff --server-side -f "$CRD_DIR"
```

Diff exit code 1 indicates differences. Stop on errors or ownership conflicts. Ask the existing CRD owner to apply the reviewed files in place using its normal field manager. Never force ownership or delete and recreate CRDs. Helm upgrades skip existing CRDs.

A chart installed by Helm 3 can own the whole `spec.versions` list through an update. A server-side apply can then report a conflict even when only one field was added. Check `kubectl get crd iacstacks.iacstack.io --show-managed-fields -o yaml`. The authorized owner can review an in-place update of the complete versions list using the live UID and resourceVersion as preconditions. Compare a server dry run with the existing schema first. Stop on any unrelated change, concurrent edit or unexpected owner. Keep the new schema on compatible application rollback.

```bash
kubectl wait --for=condition=Established --timeout=120s -f "$CRD_DIR"
kubectl get -f "$CRD_DIR" -o custom-columns=NAME:.metadata.name,UID:.metadata.uid
kubectl explain iacstack.spec.reconciliation.driftCheckMode
```

Require all original UIDs and the updated schema. The new optional field accepts `Reconcile` or `ReadOnly`. Omitting it preserves the normal governed workflow. A periodic `ReadOnly` check requires an isolated check integration. A missing capability blocks it.

### 3. Upgrade and verify

Preserve existing `workflows`, `defaultWorkflow`, ServiceAccounts and backend locations. Helm replaces whole lists even with `--reuse-values`. Keep any explicit image digest aligned with the selected release. The default is two replicas and cluster-wide observation.

```bash
helm upgrade "$RELEASE_NAME" "$CHART_PACKAGE" -n "$NAMESPACE" \
  --values "$REVIEWED_VALUES" --wait --timeout 5m
kubectl rollout status deployment/"$RELEASE_NAME" -n "$NAMESPACE"
```

Confirm the image, original stack UIDs, state lineage and resources before resuming submissions. Watch for unexpected GitOps executions. A Helm rollout alone cannot prove infrastructure convergence.

## Change the execution profile

[Native profiles]({{< relref "/docs/getting-started/helm#rbac-and-namespaces" >}}) let trusted maintainers publish compatible templates in one execution namespace per stack namespace without another Helm upgrade. Changing the profile or static catalog requires a reviewed Helm update. Drain attempts first. A static alias wins over an identical native name. Prevent unintended redirection when changing or removing aliases.

## Roll back only when compatible

Stop new work. Check all watched namespaces. **Do not roll back to v0.6.0 with native references or read-only drift settings in use.** An older controller could run a normal reconciliation for a timer intended only for detection. Restore compatible static bindings and suspend affected schedules through a reviewed migration first. If any attempt, grant, approval, backend or schema is uncertain, recover forward.

Before publishing Pipelines with [Tekton roles]({{< relref "/docs/reference/tekton-roles" >}}), inventory any use of the reserved `iacstack-contract-role` parameter in old definitions. Upgrade controller and readers before producers. To revert, drain attempts and restore compatible literal Pipelines and pins. Preserve bindings and required history. A marked run cannot be reinterpreted under the older profile.

### Check retained inputs before rollback {#legacy-inputs}

Freeze **all writers** including GitOps, API clients, request producers and controllers after draining active work. Take a protected, restorable backup of the CRs including status, CRDs, release values and state. Keep writes frozen throughout the check and transition. A list across kinds is not an atomic snapshot.

Run the following from the reviewed v0.8.5 source tree with Python 3 and permission to list both kinds in every namespace. The checker reads the JSON list locally. Keep raw data out of terminals and CI logs. Treat unavailable or partial evidence as a blocker.

```bash
set -eo pipefail
kubectl get iacstacks,iacstackrunrequests -A -o json | python3 tests/acceptance/check_legacy_inputs.py
```

The check includes `spec.inputs`, enums, `spec.runtimeOverrides`, `status.execution.intent`, `status.execution.baseIntent` and `status.deletionIntent`. Reconcile the inventory by namespace and UID. The checker cannot prove completeness of the reader's RBAC.

Stop on any error or native non-string value in stack inputs, allowed values, RunRequest overrides or retained snapshots, including status and terminal records. Editing the live spec alone cannot make old snapshots readable. Never patch status, rewrite immutable requests, delete evidence or stringify data to pass the check. Recover forward if the old reader is incompatible. Even a successful check only covers inputs. Keep the upgraded schemas and prevent incompatible new writes for as long as old readers remain.

Choose the exact compatible revision from `helm history`. Keep all seven CRDs at their upgraded schema. Helm restores controller configuration. Provider effects and state remain unchanged by that rollback.

```bash
helm history "$RELEASE_NAME" -n "$NAMESPACE"
read -rp 'Revision: ' REVISION
helm rollback "$RELEASE_NAME" "$REVISION" -n "$NAMESPACE" --wait --timeout 5m
kubectl get -f "$CRD_DIR" -o custom-columns=NAME:.metadata.name,UID:.metadata.uid
```

Repeat the identity, binding and state checks. Confirm compatibility again before restoring the newer release.

## Uninstall and retention

Finish governed destroys and verify their effects while the controller and runners are available. Save necessary engine, log and artifact evidence before retention expires. `Retain` keeps managed infrastructure. Charges can continue.

```bash
helm uninstall "$RELEASE_NAME" -n "$NAMESPACE" --wait
kubectl get crd iacstacks.iacstack.io
```

Keep the CRDs, stack namespaces and state volumes for any stacks you may resume.
