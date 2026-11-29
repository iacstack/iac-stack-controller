# Planned evolutions

**Status:** Planning record for extraction of the standalone IaC Stack Controller.  
**Purpose:** Preserve agreed product/API changes and planned improvements until the controller code is separated from the Platform Engineering proof of concept.

This document is not an implementation status report. The POC remains unchanged; apply these evolutions in the standalone repository during or after extraction. Each item requires implementation, validation and review before being marked complete.

## Summary

| ID | Evolution | Status | Target |
| --- | --- | --- | --- |
| EVO-001 | Standalone declarative API refinement | Agreed design; pending implementation | Code extraction / initial standalone API |
| EVO-002 | Official optional Execution Contract CLI | Agreed direction; pending implementation | After API and protocol alignment, before public alpha target |

## Evolution 001 — Standalone declarative API refinement

**Motivation:** Improve API clarity and lifecycle intent without coupling the CRD to an IaC tool or workflow implementation.

### Agreed changes

| Field | Current POC | Proposed standalone API |
| --- | --- | --- |
| Resource kind | `TerraformStack` | `IaCStack` |
| Resource names | `terraformstacks` / `terraformstack` | `iacstacks` / `iacstack`; proposed short name `iacs` |
| API group | `platform.example.io` | `iacstack.io` (provisional; confirm domain ownership) |
| API version | `v1alpha1` | `v1alpha1` |
| Generic workflow data | `spec.context` | `spec.inputs` |
| Explicit destruction | `spec.lifecycle.destroy` | Retain field and semantics; default false |
| Deletion behavior | `spec.lifecycle.destroyResourcesOnDeletion` boolean | `spec.lifecycle.deletionPolicy`: `Retain` or `Destroy`; default `Retain` |

Keep `sourceRef`, `workflowRef`, `dependsOn`, `suspend`, `reconciliation.driftCheckInterval` and `reconciliation.retryPolicy` as defined in the current design. The user-defined keys of `inputs` remain workflow-specific; the initial format is a map of strings. Support for structured/typed inputs is not included in this agreed change and would require a separate design decision.

The deletion policy changes the API representation, not the intent to preserve the existing safety guarantees. `destroy: true` requests explicit destruction while the CR exists. `deletionPolicy: Destroy` requests governed teardown on CR deletion. Neither bypasses workflow governance or the configured authorization protocol.

### Proposed contract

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

This is the intended standalone API, not an installable manifest for the current POC.

### Implementation checklist

- [ ] Confirm final API group and resource naming before publishing the API.
- [ ] Update Go API types, CRD schema, OpenAPI descriptions, validation and defaults.
- [ ] Update controller reconciliation and deletion/finalizer logic without changing existing safety semantics.
- [ ] Align intent serialization, hashing, dependency logic and execution adapter; decide the protocol version/migration strategy for `context` → `inputs`.
- [ ] Review labels, annotations, finalizers, RBAC, admission policies, manifests, metrics and documentation for the new resource identity.
- [ ] Update reference workflows, configuration resolution, examples, tests and CI.
- [ ] Decide migration/compatibility strategy for any real existing CRs; do not assume renaming a CRD preserves resource ownership or finalizers.
- [ ] Verify defaults, both deletion policies, explicit destruction, updates, retention, safe adoption and backward compatibility as applicable.
- [ ] Verify end-to-end reconciliation and authorization behavior before declaring the API ready.

**Acceptance:** A consumer can express the complete proposed stack using the new fields; the workflow receives the intended inputs; retain is safe by default; explicit and on-deletion destroy remain governed; no regression in dependency handling, drift, retries, concurrency or authorization. The POC is not retroactively changed as part of this record.

## Evolution 002 — Execution Contract CLI

**Motivation:** Make custom and brownfield workflow integration straightforward without weakening the standardized protocol.

**Design:** [IaC Stack CLI — Execution Contract Client](design/execution-cli.md).

Create a single, optional, versioned Go CLI that implements the client side of the Execution Contract. It reads intents, emits resolved source, progress, authorization requests and results, and registers authorization claims with the Kubernetes API. The protocol stays standardized across consumers; workflow steps, tool choices and user-defined inputs stay flexible.

### Implementation checklist

- [ ] Establish a canonical shared Go protocol package and explicit contract version/compatibility policy.
- [ ] Implement intent reading and validation, envelope creation, output mapping and diagnostics.
- [ ] Implement authorization request and atomic claim with fail-closed behavior; preserve current controller invariants.
- [ ] Implement and test commands and error semantics, including workflows without the handshake.
- [ ] Integrate the CLI into reference Terraform/OpenTofu workflows and provide direct Argo step examples.
- [ ] Keep direct protocol integration available and document custom transport mappings.
- [ ] Build and publish versioned binaries and OCI artifacts with supply-chain metadata.
- [ ] Provide unit, integration, end-to-end and conformance tests.
- [ ] Demonstrate brownfield adoption by an independent workflow author and quantify integration effort.

**Acceptance:** The same released CLI can serve multiple compatible workflows without per-consumer recompilation or controller changes. The native protocol and security guarantees are preserved, and the CLI does not assume responsibility for IaC execution, target resolution or business governance.

## Execution order

1. Extract and establish the standalone baseline, preserving the validated POC behavior.
2. Implement EVO-001 and align the Execution Contract and tests.
3. Implement EVO-002 against the aligned contract; migrate reference workflows and validate compatibility.
4. Run end-to-end and brownfield acceptance checks before treating either evolution as complete.

The exact release schedule, domain, distribution artifacts and versioning policy are still pending. No implementation or migration is performed by this planning record.
