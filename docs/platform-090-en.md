# Controller v0.9.0 guide

[Português](platform-090-pt-br.md) · [RFC 013](design/rfc-013-platform-intent.md) · [Versioned samples](../tests/contract/conformance/platform-v1/)

Each extension defaults to disabled. The seven existing resources keep alpha storage and their served alpha and beta versions. Direct stacks, native workflow registration and existing commands remain available. The optional composition resource is served only at `iacstack.io/v1alpha1`. No component in this feature publishes a release or runs infrastructure for the portal.

[Release v0.9.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.0) · [Install the CLI](../website/content/docs/platform-090/installation.md) · [Check the destination](../website/content/docs/platform-090/_index.md) · [API](api-reference.md#optional-resources-and-projections-in-v090)

Kind validation paired Argo and Tekton with Terraform and OpenTofu against test resources. EKS and an integrated portal were outside that validation. The source chart still carries 0.8.6 metadata. Verify the image and effective values before installation.

## Preparing an installation

1. Back up declarations. Review CRD and RBAC changes in a test installation. Apply the seven CRDs from [config/crd](../config/crd/) before enabling extensions. Helm upgrades do not update existing CRDs. Select a controller build from the same reviewed source. A chart version or tag alone does not prove what is running.
2. For output contracts set `outputContracts.enabled=true` and allow only reviewed, digest-pinned read-only checker images in `outputContracts.checkerImages`. Keep the existing isolated check account and engine profiles. Reserve the `impact-` prefix for the manager and retain immutable requests during distribution. Install equivalent admission protection separately if the composition policy is absent. Do not delegate status updates. A V2 request additionally requires the delivery UID recorded by the controller.
3. For composition, require Kubernetes 1.30+ with ValidatingAdmissionPolicy enabled. Install the [optional CRD](../charts/iacstack-controller/optional/iacstackcomposition.yaml) explicitly. Inventory existing names, annotations and parents first. Resolve any collision under `iacsc-` or `iacstack.io/composition-` before granting access. Keep the policy, Deny binding and controller running until all parents and retained children have a reviewed disposition.
4. Assign a unique `configRevision` to the reviewed installation, grants, catalog projections and executable profiles. See [install.yaml](../tests/contract/conformance/platform-v1/install.yaml) for synthetic chart values. Supply real approved integrations with immutable checkout verification. For a mounted catalog use `composition.volumes` and `composition.mounts` with the same volume name and an absolute mountPath. Supply exact files under `catalog/NAME/VERSION/template.yaml` from the reviewed Git commit, without symlinks. For HTTPS use an approved raw-blob URL root ending in the full commit, TLS, restricted egress and an optional origin-specific token file at `credentialFile`. Never use a moving ref. Keep previously used versions available.
5. Maintain one protected ConfigMap per visibility audience in the installation namespace. Its name must match the visibility entry. Store a [public index](../tests/contract/conformance/platform-v1/catalog.json) in `data["catalog.json"]`. Reconcile its revision, parameter schema, digest, public child IDs and dependency summary with the exact bytes. Use only non-secret parameters. Enable leader election. The leader updates the pre-created `iacstack-capabilities` every minute with a 180-second validity.
6. Validate the live admission policy and binding, status, named ConfigMap GETs and negative impersonation tests before granting submission RBAC. A consume grant maps each of `create`, `update`, `upgrade`, `delete` and `destroy` to explicit `users` and/or `groups`. Upgrades require both grants. The chart grants the manager CREATE of stacks only through Roles in opted-in namespaces. Separately grant each consumer only the Kubernetes verbs and resource names it needs. An audience, author string or catalog entry confers no permission to submit, approve or operate. If protection is lost, suspend submissions, audit existing objects and require controlled readmission before resuming.

## Client path

Check the trusted context and namespaces. Run one command at a time in an empty private directory with Python 3 and the matching CLI. Stop on error. Use an approved lab offering. The [sample](../tests/contract/conformance/platform-v1/) commits and timestamps are synthetic.

```sh
kubectl config current-context
export IACSTACK_INSTALLATION_NAMESPACE=platform
kubectl -n platform get configmap iacstack-capabilities -o jsonpath='{.data.capabilities\.json}'
```

Verify `iacstack.io/capabilities/v1`, `controllerVersion=v0.9.0`, revision, `"history":"disabled"` and a UTC `readyUntil` within the next 180 seconds. For the request require `composition=v1alpha1` and `catalog=v1`. For impact require `outputContracts=v2`. Missing, forbidden or expired discovery stops that path.

```sh
kubectl iacstack catalog list --catalog payments-public -n payments
kubectl iacstack catalog describe relational-database --version 1.0.0 --catalog payments-public -n payments
printf '%s\n' '{"size":"medium","dataClassification":"sensitive"}' > params.json
kubectl iacstack composition generate payments-db --template relational-database --version 1.0.0 --catalog payments-public --parameters-file params.json -n payments -o yaml > request.yaml
kubectl iacstack composition validate -f request.yaml --catalog payments-public -n payments
kubectl iacstack composition preview -f request.yaml --catalog payments-public -n payments -o json
kubectl create --dry-run=server --validate=strict -n payments -f request.yaml
```

The `PublicSchema` preview checks the local request. Compare `specDigest`, revision and logical IDs with the [expected preview](../tests/contract/conformance/platform-v1/preview.json). The dry run checks admission without writing. For GitOps, submit the manifest through the repository and verify the delivered revision and admitted object. **Skip the direct CREATE.**

Only for an authorized direct destination, the following command can initiate real work and costs. Perform one named CREATE.

```sh
kubectl create --validate=strict -n payments -f request.yaml -o json > receipt.json
```

With a complete receipt check the destination, admitted spec and generation. Use the authenticated UID from that delivery. Stop on an empty or mismatched UID.

```sh
PARENT_UID=$(python3 -c 'import json; print(json.load(open("receipt.json"))["metadata"]["uid"])')
kubectl iacstack composition describe payments-db --uid "$PARENT_UID" -n payments -o json
```

On lost response or 409 use only the following query. Keep the request pending until you can correlate its UID and spec with the authenticated delivery. Never adopt by name, switch channels or resubmit.

```sh
kubectl -n payments get iacstackcomposition payments-db -o json
```

`WaitingForRequest` requires an authorized OnDemand request. For `WaitingForApproval` the reviewer checks the child UID and current plan. For `Partial` inspect quota, UIDs and observed generations. For 403 ask the operator to check RBAC and grant. When uncertain preserve the receipt and verify the effect before acting. See the [database and web paths](../website/content/docs/platform-090/composition.md).

## Impact and native history

In a separate example `network` publishes `database_subnets` and `compute_subnets`. This section of the `db` spec declares the dependency and typed input.

```yaml
dependsOn:
  - name: network
    checkOnOutputChange: true
    checkOutputKeys: [database_subnets]
inputRefs:
  subnets:
    stack: network
    output: database_subnets
```

Read the producer and the consumer projection. The CLI needs to list stacks in the namespace.

```sh
kubectl iacstack impact network --outputs -n payments -o json
kubectl -n payments get iacstack db -o jsonpath='{.status.dependencyImpactV2}'
```

When only `database_subnets` changes, look for `Affected` on `db` and `Unchanged` on the `compute_subnets` consumer. A dependent of `db` remains `Possible`. Verify the exact request before interpreting `Requested`. Missing or partial results cannot prove equality. See [limits and interpretation](../website/content/docs/platform-090/impact.md).

```sh
kubectl iacstack status db -n payments -o json
kubectl iacstack history db -n payments -o json
```

Use `kubectl iacstack status db -n payments --sequence 2 -o json` only if sequence 2 is available. After native garbage collection or a denied read, treat evidence as unavailable. Optional external telemetry may be incomplete and never authorizes a decision. Neither the CLI nor the portal guarantees retention.

## Operations and rollback

- One parent renders 1–16 stacks and up to 64 local edges. The controller stages the set suspended and releases only after readback. Watch `status.nextAction` and the per-child phases. Existing review, scheduling, claim, backend locks and verification apply independently to each child. OnDemand still requires an explicit request.
- Ordinary DELETE suspends and retains children and infrastructure, including ongoing costs. For explicit destruction submit a separate, reviewed update of the live Ready parent with `spec.teardown={mode: Destroy, parentUID: <UID>, renderDigest: <status.renderDigest>}`. The offering must set `allowDestroy`, with all children Continuous and deletionPolicy Destroy. This is irreversible. Confirm current resolution, integrations, dependencies and approvals. Children proceed one at a time in reverse dependency order. Stop on uncertainty. Never remove a finalizer or clear destroy to force progress.
- An opted-in edge uses `checkOnOutputChange: true` plus a complete `checkOutputKeys` set. Broad subscribers use V1. A comparable disjoint change suppresses the check. Missing coverage only falls back to an independent valid V1 event. Only direct eligible consumers receive automatic read-only checks. Descendants remain possible impacts. No output value is returned in the V2 assessment.
- The current execution, last required outcome, approval, claim, Check and delivery state are preserved. The controller keeps no cumulative execution window. Native history and sequence reads depend on identity, access and engine retention. In capabilities/v1, `history` is always the string `"disabled"`. Check each feature independently.
- Before disabling, freeze submissions, resolve pending checks and operations, drain filters and pending deliveries, preserve evidence and handle each retained object under change control. Retire RBAC and admission last. Never start an older writer over active extensions. Avoid deleting CRDs as a rollback mechanism.

## Migration and supported downgrade

Back up authorized evidence before changing experimental 0.9 installations. Pause submissions, drain claims, Checks, cursors and requests, disable the old history writer with the old chart and stop it. Keep the readable schemas until an authorized owner has inventoried both served versions, selectively removed only experimental history fields with UID and resourceVersion preconditions and verified their absence. Stop on conflict. Preserve current execution, decisions, delivery, backend and state. Remove obsolete `history` configuration including inherited values. Never rely on automatic pruning, `--reuse-values` or CRD deletion. For a clean 0.8.7 upgrade, apply the reviewed CRDs first and enable capabilities separately. No backfill or automatic Apply is required.

For a supported return to 0.8.7 keep the updated CRDs. Allow no other writers for the entire operation. Freeze GitOps, portal and manual writes, finish or resolve operations, and scale the controller Deployment to zero. Verify all replicas have stopped. Use an independently verified, immutable unpacked chart and protected values for the same release, namespace, stack identities, state keys, backend and engine profiles. Verify the kube-system UID against your trusted cluster inventory. Use a fresh private receipt path outside the chart. The following command **performs the upgrade to the earlier chart** if both reads agree.

```sh
python3 scripts/downgrade-controller.py --exclusive --context "$CONTEXT" \
  --cluster-uid "$EXPECTED_KUBE_SYSTEM_UID" --namespace "$NAMESPACE" \
  --release "$RELEASE" --chart "$VERIFIED_087_CHART" --receipt "$NEW_PRIVATE_PATH" \
  < reviewed-087-values.yaml
```

The [guard](../scripts/downgrade-controller.py) requires a Deployment named after the release, full visibility across namespaces and both served versions. It checks storage, identity, object versions, the chart and incompatible state twice before calling Helm. A live parent, marked child, unknown finalizer, unresolved effect, undepleted cursor, V2 state or filter, experimental residue, loss of visibility or concurrent revision prevents the switch. Keep the compatible writer on refusal and resolve forward. A read-only inventory cannot lock the cluster or intercept independent Helm commands. Without exclusive control, stop. On success verify UIDs, backend lineage and unchanged effects before reopening submissions. Treat a lost Helm response as uncertain and inspect the live release before acting.
