# Planned evolutions: design history

> For current priorities and delivery status, use the [product roadmap](product-roadmap.md). The entries below preserve the original proposals, identifiers, and design details; their historical checklists are not a second roadmap.

**Status as of 2026-11-30.** Checked items are implemented in the [POC baseline](https://github.com/DavidFerreira21/platform-engineering-poc/tree/a96650935c67f0a14e4858608c9d7d53f52e476f). Open items track standalone delivery, future design or acceptance evidence. The official repository currently contains the product and design documentation.

## Summary

| ID | Evolution | POC | Standalone milestone |
| --- | --- | --- | --- |
| EVO-001 | Declarative API | Implemented | Extract and validate the published API |
| EVO-002 | Optional Execution Contract CLI | Implemented and used by the reference runner | Publish versioned artifacts and demonstrate independent adoption |

| EVO-003 | API-first operational inventory and actions | Planned | Add on-demand and calendar-based reconciliation of existing stacks |
| EVO-004 | Ansible reference workflow | Planned | Validate day 1, daily drift, and on-demand reconciliation |

## Evolution 001 — Standalone declarative API refinement

**Motivation:** Improve API clarity and lifecycle intent without coupling the CRD to an IaC tool or workflow implementation.

### Agreed changes

| Field | Previous API | Implemented POC API |
| --- | --- | --- |
| Resource kind | `TerraformStack` | `IaCStack` |
| Resource names | `terraformstacks` / `terraformstack` | `iacstacks` / `iacstack`; use the full resource name with kubectl (no short name) |
| API group | `platform.example.io` | `iacstack.io` (provisional; confirm domain ownership) |
| API version | `v1alpha1` | `v1alpha1` |
| Generic workflow data | `spec.context` | `spec.inputs` |
| Explicit destruction | `spec.lifecycle.destroy` | Retain field and semantics; default false |
| Deletion behavior | `spec.lifecycle.destroyResourcesOnDeletion` boolean | `spec.lifecycle.deletionPolicy`: `Retain` or `Destroy`; default `Retain` |

Keep `sourceRef`, `workflowRef`, `dependsOn`, `suspend`, `reconciliation.driftCheckInterval` and `reconciliation.retryPolicy` as defined in the current design. The user-defined keys of `inputs` remain workflow-specific; the initial format is a map of strings. Support for structured/typed inputs is not included in this agreed change and would require a separate design decision.

The deletion policy changes the API representation, not the intent to preserve the existing safety guarantees. `destroy: true` requests explicit destruction while the CR exists. `deletionPolicy: Destroy` requests governed teardown on CR deletion. Neither bypasses workflow governance or the configured authorization protocol.

### API example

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

The example uses the POC schema. The workflow alias and source must exist in the installation.

### Implementation checklist

- [x] Implement `iacstack.io/v1alpha1`, kind `IaCStack`, plural `iacstacks`, singular `iacstack`. The naming decision is closed.
- [x] Align Go types, CRD defaults and validation, intent serialization, identity checks, dependency handling, finalizers and adapter with the new resource and inputs. [Controller, CRD and examples](https://github.com/DavidFerreira21/platform-engineering-poc/tree/a96650935c67f0a14e4858608c9d7d53f52e476f/control-plane/iacstack)
- [x] Update manifests, admission, RBAC, telemetry, reference workflow, examples, documentation and CI in the POC. [Reference workflow](https://github.com/DavidFerreira21/platform-engineering-poc/tree/a96650935c67f0a14e4858608c9d7d53f52e476f/workflow-plane/argo-workflows/iacstack) · [CI](https://github.com/DavidFerreira21/platform-engineering-poc/tree/a96650935c67f0a14e4858608c9d7d53f52e476f/.github/workflows)
- [ ] Verify domain ownership before publishing the API group.
- [ ] Decide and document standalone migration/compatibility for existing CRs, finalizers, ownership and the former `context` payload, including which versions are supported.
- [ ] Validate the extracted installation end to end: defaults, updates, retain, both destroy paths, authorization, recovery and applicable migration scenarios.

## Evolution 002 — Execution Contract CLI

**Motivation:** Make custom and brownfield workflow integration straightforward without weakening the standardized protocol.

**Design:** [IaC Stack CLI — Execution Contract Client](design/execution-cli.md).

Create a single, optional, versioned Go CLI that implements the client side of the Execution Contract. It reads intents, emits resolved source, progress, authorization requests and results, and registers authorization claims with the Kubernetes API. The protocol stays standardized across consumers; workflow steps, tool choices and user-defined inputs stay flexible.

### Implementation checklist

- [x] Use shared Go execution types and validation across the controller, Argo adapter and CLI. [Protocol](https://github.com/DavidFerreira21/platform-engineering-poc/tree/a96650935c67f0a14e4858608c9d7d53f52e476f/control-plane/iacstack/controller/internal/execution)
- [x] Implement the seven commands, intent validation, envelopes, diagnostics, output files, exit codes, timeout and atomic claim. Document workflows with and without the handshake. [CLI and tests](https://github.com/DavidFerreira21/platform-engineering-poc/tree/a96650935c67f0a14e4858608c9d7d53f52e476f/control-plane/iacstack/controller/internal/cli) · [CLI guide](https://github.com/DavidFerreira21/platform-engineering-poc/tree/a96650935c67f0a14e4858608c9d7d53f52e476f/docs/flows/iacstack-execution-cli.md)
- [x] Integrate the CLI into the Terraform/OpenTofu reference workflow and retain direct protocol integration and configurable Argo transport mappings. [Template](https://github.com/DavidFerreira21/platform-engineering-poc/tree/a96650935c67f0a14e4858608c9d7d53f52e476f/workflow-plane/argo-workflows/iacstack/workflowtemplate.yaml) · [Contract](https://github.com/DavidFerreira21/platform-engineering-poc/tree/a96650935c67f0a14e4858608c9d7d53f52e476f/docs/flows/iacstack-execution-contract.md)
- [x] Exercise the implementation with unit tests and Kubernetes API integration tests in POC CI.
- [ ] Define contract version discovery, compatibility and upgrade rules for the controller, CLI and workflows.
- [ ] Finalize standalone package/image layout, reusable Argo packaging and the release matrix. Publish versioned binaries and OCI artifacts, checksums, SBOM, signatures and provenance.
- [ ] Run real Argo end-to-end and protocol conformance tests against the standalone artifacts.
- [ ] Demonstrate adoption by an independent author using an existing workflow and state. Record changes required, integration effort and evidence that ownership is preserved.

## Evolution 003 — API-first operational inventory and actions

**Status:** Planned; design and implementation pending. Tracking: [Issue #1](https://github.com/iacstack/iac-stack-controller/issues/1).

**Motivation:** Operate the entire IaCStack lifecycle at scale through the Kubernetes API, without depending on an execution-engine UI or committing to a portal.

### Operational discovery and filtering

- List and watch `iacstacks` across authorized namespaces, with pagination and useful printer columns.
- Filter by execution phase and independent conditions: pending approval, running, succeeded, failed, rejected, cancelled, suspended, dependency-blocked, retry-exhausted, interrupted, timed out, stalled and drifted. These are operational categories, not finalized enum values.
- Distinguish execution phase, approval state and drift condition; they may coexist. Expose reason, transition timestamps, observedGeneration, execution identity and age. Distinguish legitimate approval waits from stalled executions.
- Support arbitrary user-defined Kubernetes metadata labels (team, application, environment, country, domain, etc.), equality/set selectors and combined operational/label/namespace filters. Preserve user labels.
- Evaluate selectableFields where supported, controller-owned derived labels with reserved prefixes, and documented client-side fallback. Do not assume arbitrary status fields support server-side selection.

### Investigation and actions

- Inspect individual stacks and execution history, including structured change summaries, plan references, governance results, logs and events correlated to the exact execution. Terraform/OpenTofu and OPA are reference examples, not mandatory tools.
- Keep large artifacts external; define secure access, retention, redaction and expired-artifact behavior.
- Provide programmatic approve/reject, cancel, retry/reexecute and request-drift-check operations where supported by the workflow contract. Preserve existing retry and recovery semantics.
- Evaluate a dedicated action/decision CRD versus other Kubernetes-native mechanisms through an ADR. Bind approval to the exact execution, current intent and immutable plan or equivalent artifact digest; prevent stale decisions, replay and concurrent conflicts.
- Enforce RBAC, separation of duties, auditability, expiration and idempotency. Human approval remains distinct from controller authorization; neither bypasses workflow governance.
- Keep the controller tool-agnostic and translate executor-specific operations through adapters. Preserve one active execution per stack and workflow freedom.

### First increment: request reconciliation of an existing stack

- Accept a Kubernetes API request to reconcile a named, existing `IaCStack` now. The request is a signal, not a new desired state or a new execution mode. External automation maps its event to the target stack; the controller does not consume cloud-specific events or raw alarm payloads.
- Reuse the stack's registered workflow, scheduling and authorization contract. Honor suspension and dependencies, keep one active execution per stack, and do not bypass workflow policy or human approval. Preserve the periodic drift check for cases that produce no event.
- Design the API and RBAC so a caller can request reconciliation on an authorized stack without editing its spec or gaining approval rights. Record the request identity and its outcome. Decide the Kubernetes API shape separately.
- [ ] Test a manual request and an automation request, including duplicate delivery, an already-active execution, controller restart, and unauthorized targets. Verify no change when converged, approval when configured, and automatic correction only when workflow policy allows it.

### Acceptance checklist

- [ ] Simulate 100 stacks with mixed states, including 50 drifted, pending approvals, failures and stalled executions; verify individual and combined label/state filters.
- [ ] Validate status transitions, watch, pagination, namespace scope and RBAC.
- [ ] Retrieve correlated plan, governance results and logs without the Argo UI.
- [ ] Approve/reject programmatically; reject stale, unauthorized, expired and replayed decisions; test concurrent spec changes and controller restart.
- [ ] Demonstrate kubectl and independent client integration; validate executor-neutral contract and adapter conformance.
- [ ] Document API schema, selectors, security, compatibility and operational examples.

**Non-goals:** No portal, Backstage/Headlamp plugin or operator-facing CLI implementation in this evolution. The optional Execution Contract CLI in EVO-002 remains a separate workflow integration concern. Exact fields, action resource names, indexing strategy and delivery milestone remain design decisions.

### Calendar-based reconciliation

Deliver calendar scheduling alongside the on-demand API request above. A stack can keep its existing `reconciliation.driftCheckInterval` or opt in to a calendar schedule, but cannot set both. Keep interval behavior and existing manifests unchanged. Use Kubernetes-style five-field cron and an explicit, separately validated IANA time zone, such as `America/Sao_Paulo`. For example, `0 8,18 * * 1-5` requests reconciliation at 08:00 and 18:00 on weekdays in that zone. Field names and schema details remain design decisions.

The IaC Stack Controller owns scheduling and submits through the same reconciliation path as interval and on-demand checks. Argo executes the registered workflow; it does not own a separate schedule. Honor suspension, dependencies, one active execution per stack, and the existing workflow authorization and approval rules. Do not replay stale schedule occurrences after downtime. An on-demand request is independent of the chosen schedule.

- [ ] Validate expressions, time zones, and interval/cron exclusivity; preserve legacy interval behavior.
- [ ] Verify weekday schedules with multiple hours, suspension and resumption, restart without duplicate execution or missed-run backfill, and an occurrence while execution is already active.

## Evolution 004 — Ansible reference workflow validation

**Status:** Planned. The goal is to validate Ansible through an Argo Workflows template registered by alias, alongside the existing Terraform and OpenTofu workflows. The controller remains cloud- and tool-agnostic. Ansible-specific inventory, access, credentials, checks, and remediation belong in the workflow. The planned pilot verifies daily cron and on-demand reconciliation after EVO-003 ships. The existing drift interval remains an alternative for the configuration workflow. See the [hands-on and acceptance roadmap](product-roadmap.md#hands-on-and-acceptance-roadmap) for evidence and release boundaries. No new one-shot execution mode or `OperationRun` resource is in scope.

1. **Day 1: provision and configure.** Use a Terraform or OpenTofu stack to provision a disposable VM. Link a separate Ansible stack with `dependsOn`. The workflow resolves and validates the target, waits for it to be reachable, configures Nginx, and verifies that the HTTP endpoint responds. Run again and verify no change. Use one lab environment as initial evidence; document inventory and transport as replaceable, not AWS-specific controller behavior.
2. **Day 2: maintain machine configuration.** Use a daily cron-triggered drift check and a small, reversible hardening setting on the lab VM. Introduce a controlled deviation and verify that Ansible detects it, follows the configured approval or automatic-remediation policy, then verifies the final state. Also verify a compliant run makes no changes and an unreachable machine is reported as a failed check rather than drift. An accelerated schedule may be used in the lab; the reference cadence is once daily.
3. **On-demand check.** Request reconciliation of the existing Ansible stack before the next scheduled check, without editing its spec. Demonstrate that the same workflow and approval rules apply and that the Terraform stack does not run again. An agent health check or managed proxy setting can be a follow-up example using the same contract.

## Lifecycle behavior to preserve during extraction

Implemented in the POC and merged in [PR #100](https://github.com/DavidFerreira21/platform-engineering-poc/pull/100).

- [x] Keep one active execution per stack. After a terminal failure, use the configured retry interval and budget. Exhaustion stops both automatic retry and drift for that intent.
- [x] Retry a failed or blocked execution explicitly via `iacstack.io/retry-execution` targeted to its workflow name. A blocked deletion keeps the finalizer and frozen destroy target across attempts.
- [x] Resume a run interrupted by the controller for a dependency once the previous execution has ended and dependencies are ready. Preserve its retry budget.
- [x] Apply the failure policy to a missing execution before a required claim. A missing execution with a claim or without a handshake requires operator acknowledgement after investigation.
- [ ] Validate these paths with the extracted controller and a real Argo installation, including restart, retry exhaustion and manual recovery.

The current reference workflow accepts Approve or Reject in Argo and verifies the saved plan internally. EVO-003 tracks future API-first operational access. Workflow steps, policy and human approval remain the workflow author's responsibility.

## Project license

- [x] Select Apache License 2.0 (`Apache-2.0`) for the standalone project.
- [ ] Include the license text in the standalone repository for release.

## Execution order

1. Extract the implemented POC baseline and establish standalone installation, documentation and reference workflows.
2. Resolve domain, compatibility, contribution, security and release decisions.
3. Validate standalone lifecycle, recovery, conformance and brownfield acceptance before public release.

Additional IaC tools require compatible workflows and validation. [Product roadmap](product-roadmap.md)
