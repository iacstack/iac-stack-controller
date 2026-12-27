---
title: IaCStack API
weight: 10
---

**v0.8.5** The chart installs seven CRDs. Upgrade the schemas before enabling the new options.

## Seven namespaced resources

All use `iacstack.io/v1alpha1`. Apply the matching CRDs before upgrading the controller. Permissions are separate for each kind. Grant only the verbs and namespaces required by the caller.

| Kind | When to use it |
| --- | --- |
| `IaCStack` | Persistent intent, workflow reference and lifecycle. Read status for observations and conditions. |
| `IaCStackReconcileRequest` | Request reconciliation of the current intent. The named slot coalesces advances of `spec.sequence` and binds to `spec.stackUID`. |
| `IaCStackRunRequest` | Submit one immutable operation in `Continuous` or `OnDemand` with a pinned stack reference and validated `runtimeOverrides`. Inspect its own status. |
| `IaCStackApproval` | Record a decision for the specific stack UID, execution UID, node and plan. Include `reviewDigest` when required by the integration. |
| `IaCStackClaim` | A trusted runner requests a technical claim against a specific grant. Reserve this permission for the integration. |
| `IaCStackRetryRequest` | Ask for a new attempt of an eligible failure. The immutable request preserves origin, snapshot, stack identity and failed execution. A terminal RunRequest stays closed. |
| `IaCStackCheckRequest` | Pin a read-only check to a stack revision and integration. Read its receipt. Stale targets and unsupported integrations must not fall back to Apply. |

### Select a workflow

In the [manual example](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/kind-lab/quickstart-stack.yaml), `spec.workflowRef.name: iacstack-kind-review` names a WorkflowTemplate. The [profile](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/kind-lab/quickstart-values.yaml) maps the stack namespace to one execution namespace, engine and runner ServiceAccount. Argo is the default. A Tekton profile resolves a Pipeline.

1. A matching static alias in `workflows` has precedence. Omitting `workflowRef` requires a static default.
2. Otherwise, an explicit name uses the `nativeWorkflows` profile for the stack namespace. Native lookup is opt-in. There is no registry CRD or cross-namespace search.
3. Native resolution checks the live template against the cache and records its UID, digest and runner account UID for the attempt. A missing or stale definition blocks a new launch. Limit template authors through RBAC. Enforce allowed names, images, input values and source repositories through external admission policies.

A failing static alias blocks resolution. A stack name grants no right to publish code or choose a runner identity. The trusted Pipeline declares [Tekton roles]({{< relref "/docs/reference/tekton-roles" >}}). An input or override cannot select them.

### Periodic drift and retention

Under `spec.reconciliation`, set either `driftCheckInterval` or `driftCheckSchedule` with a five-field cron and IANA time zone. Use `Continuous` for scheduling. `OnDemand` rejects schedules and `driftCheckMode`.

| `driftCheckMode` | When a check is due |
| --- | --- |
| `Reconcile` (default) | Runs the governed drift workflow. A window limits the start of periodic remediation. Approval and technical claim rules still apply. |
| `ReadOnly` | Requests an isolated `IaCStackCheckRequest`. Requires a verified base and `status.capabilities.check: true`. An unsupported integration blocks with `UnsupportedIntegration`. No Apply or fallback. |

`ReadOnly` applies only to the timer. Creation, changes to desired infrastructure and explicit reconciliation keep their own behavior. `status.check` carries the check observation. `status.lastScheduledCheckTime` tracks the cadence, including refused occurrences. It does not prove success. `status.capabilities.check: false` can coexist with a normal `DriftCheck` workflow.

`Retain` controls infrastructure ownership on stack deletion. Execution history depends on retained engine objects for that stack UID. Logs and artifacts have separate lifetimes and permissions. Preserve required evidence privately before cleanup.

### Dependencies

`spec.dependsOn[].checkOnOutputChange: true` opts into checks after a verified change of comparable output evidence on that direct dependency. The first digest establishes a baseline. An impact query lists potential descendants visible in the namespace. It cannot establish a downstream change.

### Public outputs and execution metadata

A producer can declare `spec.outputs: [vpc_id]`. After a confirmed base run, check `status.outputPublication.state` before using `status.outputs.vpc_id`. Only a `Fresh` publication from a ready, unsuspended producer can supply a new reference. A `Stale` value may still be visible. A confirmed destroy clears the publication.

To consume the value, use a `ControllerClaimV1` integration and add the producer to `spec.dependsOn` in the same namespace. The example passes the original JSON value to the consumer's `network_id` input.

```yaml
spec:
  dependsOn:
    - name: network
  inputRefs:
    network_id:
      stack: network
      output: vpc_id
```

Leave `network_id` out of `spec.inputs` and `spec.allowedOverrides`. A changed output alone never starts an Apply. Reconcile the consumer to pick up the change. Destroy uses the last successfully applied values.

Use `spec.executionData` to select public environment variables for the runner to collect. Inspect `status.executionData` and `status.executionDataPublication` for values and provenance. These fields have no effect on inputs or authorization. Keep secrets out of both collections. See the [runner flags and limits]({{< relref "/docs/reference/execution-contract" >}}).

### Reading a result

Compare `metadata.generation` and `status.observedGeneration`. In `kubectl iacstack status -o json`, read `execution` and `capabilities` at the top level. The raw resource nests them under `status`. The CLI returns a projection of the resource.

- `execution.workflowUID` identifies the observed native attempt. `closure` can be `Active`, `Confirmed` or `Unknown`. A blocked request may have confirmed closure. A missing execution or uncertain outcome is insufficient evidence of completion.
- `execution.retryEligible` can be true, false or absent. Inspect `execution.retryBlockedReason` when present. Recheck the UID before submitting. RBAC and live preconditions still apply.
- `execution.nextAllowedWindow` is a calculable UTC opening in RFC 3339 for periodic remediation. Absence supplies no opening time. Deny takes precedence. An explicit request follows its own governance.
- `capabilities` describes the registration as observed. Missing and false are distinct. Capability data cannot prove runtime readiness or authorize an action.

Inspect first. These commands only read resources.

```sh
kubectl iacstack status consumer -n team -o json
kubectl iacstack impact source -n team -o json
kubectl get iacstackcheckrequests,iacstackretryrequests -n team
```

Choose the applicable request below. Each command creates a resource. A check requires a compatible read-only integration. For retry, use the exact UID of the confirmed failed attempt.

```sh
kubectl iacstack check consumer --name inspect-42 -n team -o json
kubectl iacstack retry consumer -n team --execution-uid "$FAILED_UID" -o json
```

## From the first stack to its result

The [Kubernetes guide]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) submits `hello-stack` using the `iacstack-kind-review` template. Inspect the result after the plan is approved and the change verified.

```bash
kubectl iacstack status hello-stack -n platform-system
kubectl get iacstack hello-stack -n platform-system -o yaml
```

In the CLI, expect `STATE ready` and `REASON Verified`. The second command shows the raw Kubernetes resource. Abbreviated `status` after the first run:

```yaml
status:
  observedGeneration: 1
  execution:
    workflowRef: iacstack-kind-review
    phase: Succeeded
  conditions:
    - type: Ready
      status: "True"
      reason: Verified
```

Compare `observedGeneration` with `metadata.generation`. For failures, check the true condition, such as `Failed` with reason `ExecutionFailed`. When present, `driftPending: true` means drift was reported and reconciliation has not been confirmed; absence means unknown, not “no drift”. [Inspect status and diagnose failures]({{< relref "/docs/operations/troubleshooting#stack-status" >}}).

## Direct module inputs

The following stack supplies string values that a registered workflow maps to IaC module variables. Use a trusted repository, pinned revision and authorized integration. The static aliases below are examples and must exist in your installation.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: app-compute
spec:
  sourceRef:
    repository: https://github.com/org/infrastructure.git
    path: stacks/compute
    version: v1.0.0
  workflowRef:
    name: direct
  inputs:
    instance_type: t3.medium
    instance_count: "3"
```

## Higher-level intent

The following example describes an EKS stack that uses an existing IaC repository, a governed execution workflow, and a network dependency.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: eks-production

spec:
  sourceRef:
    repository: https://github.com/org/infrastructure.git
    path: stacks/eks
    version: v1.0.0

  workflowRef:
    name: governed

  inputs:
    entity: br
    environment: prod
    region: us-east-1

  dependsOn:
    - name: network-production

  suspend: false

  reconciliation:
    driftCheckInterval: 24h
    retryPolicy:
      strategy: ExponentialBackoff
      interval: 30s
      maxInterval: 10m
      maxRetries: 3

  lifecycle:
    destroy: false
    deletionPolicy: Retain
```

| Field | Purpose |
| --- | --- |
| `sourceRef` | Identifies the existing IaC source, path, and revision. The workflow resolves and pins the effective revision. |
| `workflowRef` | Selects a static alias or a native name within the approved profile. Omission requires a static default. |
| `inputs` | A JSON object of workflow-defined data. Omission produces `{}` in the envelope. |
| `dependsOn` | Declares prerequisite stacks in the same namespace. |
| `suspend` | Controls whether new reconciliation attempts may be scheduled. |
| `reconciliation` | Configures periodic drift checks and retry behavior. |
| `lifecycle` | Expresses explicit destruction intent and the policy for deleting the stack resource. |

The `deletionPolicy` field uses `Retain` as the safe default and `Destroy` to request governed teardown upon deletion. Setting `destroy: true` expresses explicit destruction intent while the stack resource still exists. Neither setting bypasses workflow governance or grants implicit authorization to modify infrastructure.

### Namespace and reconciliation

`dependsOn` resolves stacks in the same namespace. The controller can observe them cluster-wide, and the integration selects the execution namespace. Kubernetes namespace separation does not isolate backend state or cloud resources. For drift, choose an interval **or** a cron expression with a separate IANA time zone. External systems can request governed reconciliation through the `IaCStackReconcileRequest` API; there is no native event integration. [See trigger examples and RBAC](https://github.com/iacstack/iac-stack-controller/blob/main/docs/reconciliation-triggers.md).

## Input mapping

The controller passes the declared inputs to the execution workflow. It does not interpret them as Terraform variables or enforce a specific infrastructure configuration model.

For teams using centralized configuration, the workflow can use identifiers such as `entity` and `environment` to resolve the appropriate configuration files, backend, and target.

For teams using traditional IaC inputs, a compatible workflow can instead map the supplied values directly to the module's variables.

```yaml
# Alternative inputs for a workflow that maps them to module variables.
inputs:
  instance_type: t3.medium
  instance_count: "3"
  enable_monitoring: "true"
```

The workflow is responsible for validation and any conversion to the types expected by the IaC tool.

## Native JSON inputs {#json-inputs}

Version 0.8.5 keeps `iacstack.io/v1alpha1`. Supply a JSON object in `spec.inputs`. The workflow receives the effective object at `intent.inputs`. Omit `inputs` for `{}`. This fragment requires a workflow that accepts these five names.

```yaml
spec:
  inputs:
    replicas: 2
    enabled: true
    zones: [east, west]
    sizing: {cpu: 0.5, memory: 512}
    code: "001"
```

- Use up to 32 top-level names, eight levels of nesting and 256 Unicode characters per string value. Each top-level value starts at depth 1. The canonical JSON object must fit in 32 KiB. No `null` is valid at any depth. For compatibility, a string-only map may exceed 32 KiB after JSON escaping if the entire request still fits the original 64 KiB limit.
- Before reservation, the controller checks the 65,536-byte limit on the complete JSON request, including identity, individual request metadata, `binding` and `pinnedReference` when present. For `RequestTooLarge`, reduce the data and correct the spec. No new sequence is consumed. A rejected `IaCStackRunRequest` stays terminal (`NotStarted`). Submit a new name against the current generation.
- Use integers from −9007199254740991 to 9007199254740991 and finite binary64 fractions in that range. Use positive zero and avoid `-0.0`. `1` and `1.0` compare equal. `"1"` remains a string. Quote identifiers and exact decimal strings.
- Arrays retain order. Object key order does not matter. The controller never parses JSON embedded in a string.
- Validate names, types and domain constraints in the trusted workflow. Keep credentials out of inputs, overrides and snapshots. Readers of these resources may see their contents.

[Runner variables]({{< relref "/docs/reference/execution-contract#json-files" >}}) · [Credentials]({{< relref "/docs/tutorials/evaluating-adoption#runner-credentials" >}}) · [Upgrade and rollback]({{< relref "/docs/operations/helm-lifecycle" >}})

[Operations]({{< relref "/docs/operations" >}}) · [Workflow tutorials]({{< relref "/docs/tutorials" >}})

## OnDemand and temporary inputs

`reconciliation.mode: OnDemand` registers an operation without automatic create/edit/drift runs; absent/Continuous keeps the behavior above. Use `lifecycle.deletionPolicy: Retain` and no drift schedule or destroy setting. `allowedOverrides` permits whole-value replacements of existing names with the same type. Non-string values require an exact `enum`. A matching value does not authorize the target. Read the [individual request reference]({{< relref "/docs/reference/run-requests" >}}) or start with [Day2 OnDemand]({{< relref "/docs/tutorials/ondemand-day2" >}}).

### Execution and drift are separate

Starting in 0.8.5, the human-readable `kubectl iacstack status` and
`kubectl iacstack list` views show execution and drift separately. During
managed approval of remediation, a stack can report:

```text
EXECUTION            Awaiting approval
DRIFT                Outstanding
```

After successful, confirmed reconciliation and current drift observation:

```text
EXECUTION            Ready
DRIFT                InSync
```

The controller still keeps a single current true condition. A historical
`DriftDetected=False` merely means it is no longer the current condition,
not that the divergence was repaired. `Outstanding` reflects unresolved
drift evidence, including `driftPending: true`. `InSync` requires
current, identity-bound confirmed evidence and no active reconciliation;
a false or absent pending flag alone is insufficient. Missing, stale,
unbound or uncertain evidence is `Unknown`. The existing JSON output and
fleet state filters are unchanged.
