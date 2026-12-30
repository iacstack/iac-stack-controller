# Controller 0.9 development guide

[Português](platform-090-pt-br.md) · [RFC 013](design/rfc-013-platform-intent.md) · [Versioned samples](../tests/contract/conformance/platform-v1/)

This branch is for development. Each extension defaults to disabled. The seven existing resources keep alpha storage and their served alpha and beta versions. Direct stacks, native workflow registration and existing commands remain available. The optional composition resource is served only at `iacstack.io/v1alpha1`. No component in this feature publishes a release or runs infrastructure for the portal.

## Preparing an installation

1. Back up declarations. Review CRD and RBAC changes in a test installation. Apply the seven CRDs from [config/crd](../config/crd/) before enabling extensions. Helm upgrades do not update existing CRDs. Select a controller build from the same reviewed source. A chart version or tag alone does not prove what is running.
2. For history set `history.enabled=true`. For output contracts set `outputContracts.enabled=true` and allow only reviewed, digest-pinned read-only checker images in `outputContracts.checkerImages`. Keep the existing isolated check account and engine profiles. Reserve the `impact-` prefix for the manager and retain immutable requests during distribution. Install equivalent admission protection separately if the composition policy is absent. Do not delegate status updates. A V2 request additionally requires the delivery UID recorded by the controller.
3. For composition, require Kubernetes 1.30+ with ValidatingAdmissionPolicy enabled. Install the [optional CRD](../charts/iacstack-controller/optional/iacstackcomposition.yaml) explicitly. Inventory existing names, annotations and parents first. Resolve any collision under `iacsc-` or `iacstack.io/composition-` before granting access. Keep the policy, Deny binding and controller running until all parents and retained children have a reviewed disposition.
4. Assign a unique `configRevision` to the reviewed installation, grants, catalog projections and executable profiles. See [install.yaml](../tests/contract/conformance/platform-v1/install.yaml) for synthetic chart values. Supply real approved integrations with immutable checkout verification. For a mounted catalog use `composition.volumes` and `composition.mounts` with the same volume name and an absolute mountPath. Supply exact files under `catalog/NAME/VERSION/template.yaml` from the reviewed Git commit, without symlinks. For HTTPS use an approved raw-blob URL root ending in the full commit, TLS, restricted egress and an optional origin-specific token file at `credentialFile`. Never use a moving ref. Keep previously used versions available.
5. Maintain one protected ConfigMap per visibility audience in the installation namespace. Its name must match the visibility entry. Store a [public index](../tests/contract/conformance/platform-v1/catalog.json) in `data["catalog.json"]`. Reconcile its revision, parameter schema, digest, public child IDs and dependency summary with the exact bytes. Use only non-secret parameters. Enable leader election. The leader updates the pre-created `iacstack-capabilities` every minute with a 180-second validity.
6. Validate the live admission policy and binding, status, named ConfigMap GETs and negative impersonation tests before granting submission RBAC. A consume grant maps each of `create`, `update`, `upgrade`, `delete` and `destroy` to explicit `users` and/or `groups`. Upgrades require both grants. The chart grants the manager CREATE of stacks only through Roles in opted-in namespaces. Separately grant each consumer only the Kubernetes verbs and resource names it needs. An audience, author string or catalog entry confers no permission to submit, approve or operate. If protection is lost, suspend submissions, audit existing objects and require controlled readmission before resuming.

## Client path

Pin the trusted cluster and set `IACSTACK_INSTALLATION_NAMESPACE` separately from the target namespace. Run the commands below with a current compatible installation. The example names and commits are synthetic. Provide `params.json` containing `{"size":"medium","dataClassification":"sensitive"}`.

```sh
export IACSTACK_INSTALLATION_NAMESPACE=platform
kubectl iacstack catalog list --catalog payments-public -n payments
kubectl iacstack catalog describe relational-database --version 1.0.0 --catalog payments-public -n payments
kubectl iacstack composition generate payments-db --template relational-database --version 1.0.0 --catalog payments-public --parameters-file params.json -n payments -o yaml > request.yaml
kubectl iacstack composition validate -f request.yaml --catalog payments-public -n payments
kubectl iacstack composition preview -f request.yaml --catalog payments-public -n payments -o json
kubectl apply --server-side --dry-run=server --validate=strict -f request.yaml -n payments
kubectl iacstack composition list -n payments
kubectl iacstack composition describe payments-db -n payments -o json
kubectl iacstack composition history payments-db -n payments --limit 10 -o json
kubectl iacstack history network --receipts -n payments --attempt run-42 -o json
kubectl iacstack impact network --outputs -n payments -o json
```

Generation writes a local manifest. Preview validates only the public schema. Submit through one approved channel. A direct client uses a named CREATE, saves the returned UID and generation, and verifies the admitted spec. A GitOps client verifies the delivered commit and admitted object. On timeout or conflict, read back the original target and require authenticated delivery correlation. Never adopt by name. Check observed generation, pin, child UIDs and Ready condition together. Denied or uncertain evidence cannot authorize an operation. For portal-specific readback and compatibility see the [handoff](../tests/contract/conformance/platform-v1/README.md).

## Operations and rollback

- One parent renders 1–16 stacks and up to 64 local edges. The controller stages the set suspended and releases only after readback. Watch `status.nextAction` and the per-child phases. Existing review, scheduling, claim, backend locks and verification apply independently to each child. OnDemand still requires an explicit request.
- Ordinary DELETE suspends and retains children and infrastructure, including ongoing costs. For explicit destruction submit a separate, reviewed update of the live Ready parent with `spec.teardown={mode: Destroy, parentUID: <UID>, renderDigest: <status.renderDigest>}`. The offering must set `allowDestroy`, with all children Continuous and deletionPolicy Destroy. This is irreversible. Confirm current resolution, integrations, dependencies and approvals. Children proceed one at a time in reverse dependency order. Stop on uncertainty. Never remove a finalizer or clear destroy to force progress.
- An opted-in edge uses `checkOnOutputChange: true` plus a complete `checkOutputKeys` set. Broad subscribers use V1. A comparable disjoint change suppresses the check. Missing coverage only falls back to an independent valid V1 event. Only direct eligible consumers receive automatic read-only checks. Descendants remain possible impacts. No output value is returned in the V2 assessment.
- History keeps 16 receipts for up to seven days by default. Set `maxEntries` from 1 to 32 and `maxAgeHours` from 1 to 720. Limits of 3 KiB per item and 48 KiB per window apply. Bind lookups with `--uid`. Use `--continue` from the previous response and restart after PageChanged. Add `--child-id` for a composition attempt. Expiry, partial coverage, unavailable artifacts and uncertain execution are distinct. Re-read the live approval before making decisions. Deleting the stack or namespace ends this window. Export separately under ADR 0026 when longer retention is required.
- Before disabling, freeze submissions, resolve pending checks and operations, drain filters and receipt windows, preserve evidence and handle each retained object under change control. Retire RBAC and admission last. Never start an older writer over active extensions. Avoid deleting CRDs as a rollback mechanism.
