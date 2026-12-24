---
title: IaCStack API
weight: 10
---

## Seven namespaced resources in the v0.6.0 candidate

All use `iacstack.io/v1alpha1`. Apply the matching CRDs before upgrading the controller. Permissions are separate for each kind. Grant only the verbs and namespaces required by the caller.

| Kind | When to use it |
| --- | --- |
| `IaCStack` | Persistent intent, alias and lifecycle. Read status for observations and conditions. |
| `IaCStackReconcileRequest` | Ask a continuous stack to reconcile. The named slot coalesces advances of `spec.sequence` and binds to `spec.stackUID`. |
| `IaCStackRunRequest` | Submit an individual immutable OnDemand operation with a pinned stack reference and validated `runtimeOverrides`. Inspect its own status. |
| `IaCStackApproval` | Record a decision for the specific stack UID, execution UID, node and plan. Include `reviewDigest` when required by the integration. |
| `IaCStackClaim` | A trusted runner requests a technical claim against a specific grant. Reserve this permission for the integration. |
| `IaCStackRetryRequest` | Ask for a new attempt of an eligible failure. The immutable request preserves origin, snapshot, stack identity and failed execution. A terminal RunRequest stays closed. |
| `IaCStackCheckRequest` | Pin a read-only check to a stack revision and integration. Read its receipt. Stale targets and unsupported integrations must not fall back to Apply. |

`spec.workflowRef.name` selects a registered alias. Argo is the default. Tekton is experimental. `spec.dependsOn[].checkOnOutputChange: true` opts into checks after a verified change of comparable output evidence on that direct dependency. The first digest establishes a baseline. An impact query lists potential descendants visible in the namespace. It cannot establish a downstream change.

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

In the [Kubernetes installation example]({{< relref "/docs/getting-started/helm" >}}), `hello-stack` selects `spec.workflowRef.name: direct`. The [example registration](https://github.com/iacstack/iac-stack-controller/blob/main/website/static/examples/quickstart/controller-config.yaml) maps `direct` to `WorkflowTemplate/iacstack-quickstart-direct`. In your installation, `governed` also needs a registered entry; its template defines the policies and approvals.


```bash
kubectl iacstack status hello-stack -n platform-system
kubectl get iacstack hello-stack -n platform-system -o yaml
```

In the CLI, expect `STATE ready` and `REASON Verified`. The second command shows the raw Kubernetes resource. Abbreviated `status` after the first run:

```yaml
status:
  observedGeneration: 1
  execution:
    workflowRef: direct
    phase: Succeeded
  conditions:
    - type: Ready
      status: "True"
      reason: Verified
```

Compare `observedGeneration` with `metadata.generation`. For failures, check the true condition, such as `Failed` with reason `ExecutionFailed`. When present, `driftPending: true` means drift was reported and reconciliation has not been confirmed; absence means unknown, not “no drift”. [Inspect status and diagnose failures]({{< relref "/docs/operations/troubleshooting#stack-status" >}}).

## Direct module inputs

The following stack supplies string values that a registered workflow maps to IaC module variables. Choose a repository, revision, and workflow alias configured in your installation.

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
| `workflowRef` | Selects a registered execution integration by alias. If omitted, the configured default is used. |
| `inputs` | Supplies user-defined data to the execution workflow without imposing tool-specific semantics. The current format is a map of string values. |
| `dependsOn` | Declares prerequisite stacks in the same namespace. |
| `suspend` | Controls whether new reconciliation attempts may be scheduled. |
| `reconciliation` | Configures periodic drift checks and retry behavior. |
| `lifecycle` | Expresses explicit destruction intent and the policy for deleting the stack resource. |

The `deletionPolicy` field uses `Retain` as the safe default and `Destroy` to request governed teardown upon deletion. Setting `destroy: true` expresses explicit destruction intent while the stack resource still exists. Neither setting bypasses workflow governance or grants implicit authorization to modify infrastructure.

### Namespace and reconciliation

`dependsOn` resolves stacks in the same namespace. The controller can observe them cluster-wide, but the alias decides whether the Workflow runs in the stack namespace or a fixed namespace. Kubernetes namespace separation does not isolate backend state or cloud resources. For drift, choose an interval **or** a cron expression with a separate IANA time zone. External systems can request checks through the `IaCStackReconcileRequest` API; there is no native event integration. [See trigger examples and RBAC](https://github.com/iacstack/iac-stack-controller/blob/main/docs/reconciliation-triggers.md).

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

In `v1alpha1`, the `spec.inputs` schema accepts only string values. The controller forwards them without assuming Terraform, OpenTofu, or Ansible types. Quote numbers and booleans. For lists and maps, design your workflow to decode a JSON string or accept a reference to a versioned configuration file. The controller does not perform that conversion. Never include secrets in `inputs`, even inside JSON. [Runner identity and credentials]({{< relref "/docs/tutorials/evaluating-adoption#runner-credentials" >}}).

[Operations]({{< relref "/docs/operations" >}}) · [Workflow tutorials]({{< relref "/docs/tutorials" >}})

## OnDemand and temporary inputs (v0.5.0)

`reconciliation.mode: OnDemand` registers an operation without automatic create/edit/drift runs; absent/Continuous keeps the behavior above. Use `lifecycle.deletionPolicy: Retain` and no drift schedule or destroy setting. `allowedOverrides` is a map of existing input names to enum/pattern constraints, with optional maxLength. A matching value does not authorize the target. Read the [individual request reference]({{< relref "/docs/reference/run-requests" >}}) or start with [Day2 OnDemand]({{< relref "/docs/tutorials/ondemand-day2" >}}). These capabilities are available in v0.5.0; v0.4.0 does not implement them.
