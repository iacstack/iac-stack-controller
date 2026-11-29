# IaC Stack CLI — Execution Contract Client

**Status:** Planned design — not implemented or distributed.  
**Scope:** Standalone IaC Stack Controller, after extraction from the Platform Engineering proof of concept.  
**Related:** [Planned evolutions](../planned-evolutions.md#evolution-002--execution-contract-cli) · [Product overview](../../README.md)

## 1. Purpose

The IaC Stack CLI is the proposed official, optional client of the Execution Contract. It makes integrating existing and custom workflows easier without changing the responsibilities of the controller or prescribing an IaC tool, governance policy, or workflow structure.

**Standardized contract. Flexible execution.**

Today, the reference workflow implements protocol integration in Bash using jq and kubectl. It extracts the intent, builds JSON envelopes, emits outputs, checks authorization, and atomically registers claims. Other workflow developers should not have to reimplement these mechanics.

The CLI advances Seamless Adoption and Workflow Freedom by packaging reusable protocol logic in one versioned binary. It is not a new server or workflow engine.

## 2. Responsibilities and boundaries

| Component | Responsibility |
| --- | --- |
| Controller | Reconcile stack intent, manage dependencies, lifecycle, concurrency, retry, drift scheduling and authorization coordination. |
| Execution adapter | Translate the protocol into the execution engine's inputs, outputs and native execution state. |
| CLI | Read and validate the request, produce contract-compliant messages, and implement the client side of authorization and claim. |
| Workflow | Resolve source and target, handle credentials and state, select tools, enforce policies and approvals, execute and verify infrastructure. |
| Execution engine | Schedule steps and expose the configured transport outputs. |

The CLI does not execute Terraform or OpenTofu, resolve an organization's backend, authorize business decisions, decide whether a change is safe, or verify infrastructure on its own. Reporting a result does not prove the result independently of the trusted workflow. The controller remains responsible for validating and accepting protocol messages.

One CLI serves different workflows, IaC tools and governance strategies compatible with the same contract version. No organization-specific builds or forks should be required for normal customization.

## 3. Communication architecture

```mermaid
flowchart TD
    S["IaCStack resource"] <--> C["IaC Stack Controller"]
    C <--> A["Execution adapter"]
    A --> W["Workflow input: intent"]
    W --> P["Custom workflow step"]
    P --> CLI["IaC Stack CLI"]
    CLI --> F["Contract output files"]
    F --> O["Argo global output parameters"]
    O --> A
    CLI <-->|"Read authorization / atomic claim"| K["Kubernetes API: stack status"]
    K <--> C
    P --> T["IaC tools, policies and verification"]
```

In the Argo integration, the controller creates the Workflow and passes an intent JSON parameter. The CLI receives it from the workflow environment or an explicitly supplied input, validates it, and writes contract output files. Argo publishes the configured global output parameters in the Workflow resource's status. The controller watches that resource and reconciles the associated stack. There is no separate REST endpoint, message broker or webhook.

The authorization claim is the exception to output-only communication: the client must read and conditionally update the stack's status subresource through the Kubernetes API. It requires appropriately scoped credentials.

## 4. Fixed protocol, configurable transport

The consumer may choose workflow steps, toolchain, inputs and governance. The project owns the message field names, types, identity checks, allowed values and protocol semantics. They must not be customized independently by each consumer.

The current POC permits mapping Argo input/output parameter names. This is a transport configuration, not a change to the JSON payload. The CLI should use documented standard file paths and support explicit transport configuration where necessary. The WorkflowTemplate output mappings must agree with those configured in the controller.

### Contract baseline

The following table describes the existing protocol baseline. The planned standalone API renames the POC's `context` to `inputs`; the corresponding intent payload and compatibility/version strategy must be finalized during extraction.

| Message | Direction | Core fields |
| --- | --- | --- |
| Intent | Controller → workflow | `workflow`, `intentHash`, `intent` (stack identity, generation, revision, source, operation and user data); optional `pinnedReference`, `binding` |
| Resolved source | Workflow → controller | `workflow`, `intentHash`, `reference`, `binding` |
| Execution state | Workflow → controller | `workflow`, `intentHash`, `phase` (Running / Waiting); optional drift and diagnostics |
| Authorization request | Workflow → controller | `workflow`, `intentHash`, `token` |
| Authorization grant | Controller → workflow | Matching token in `status.execution.authorization` of the current stack execution |
| Claim | Workflow → stack status | `workflow`, `intentHash`, `authorization` |
| Execution result | Workflow → controller | `workflow`, `intentHash`, `outcome`; optional diagnostics |

The existing POC outcomes are `NoChanges`, `Verified`, `Blocked` and `Cancelled`. Operational failure is observed through the execution engine's native status; it is not a new outcome invented by the CLI. Progress is optional. Resolution is required before progress, authorization and successful results; a functional Blocked result can be returned before resolution if the input is rejected.

Example result envelope:

```json
{
  "workflow": "execution-123",
  "intentHash": "<hash from the received intent>",
  "outcome": "Verified",
  "reason": "PlanVerified",
  "message": "Infrastructure verified"
}
```

This is illustrative, not a complete valid execution identity. The client must preserve the actual identity received in the request, never construct a replacement identity or hash on the workflow's behalf.

## 5. Proposed command interface

All command names, flags and artifact locations below are design proposals, subject to implementation and testing.

| Command | Purpose |
| --- | --- |
| `iacstack intent read` | Read and validate the complete received intent. |
| `iacstack intent get sourceRef.repository` | Retrieve an intent field for use by the workflow. |
| `iacstack resolve --reference REV --binding BINDING` | Emit the immutable source and destination binding supplied by the workflow. |
| `iacstack progress --phase Waiting` | Report progress or waiting; optionally include drift and diagnostics. |
| `iacstack authorization request --token TOKEN` | Emit the authorization request for a specific proposed mutation. |
| `iacstack authorization claim --token TOKEN` | Wait for the matching grant, validate current intent, and atomically claim authorization immediately before mutation. |
| `iacstack result --outcome Verified` | Emit a functional result with optional reason, message and bounded details. |

Input can default to the existing `INTENT` environment variable, with `WORKFLOW` available for transport identity validation. Exact input precedence, timeout flags, output directory override and exit codes are implementation decisions. Commands must fail closed on malformed requests, invalid output or unsuccessful claims; they must not silently invent values or proceed on missing authorization.

The CLI must be usable without contacting Kubernetes for ordinary JSON output construction. Kubernetes access is needed for the claim operations, not simply for emitting a result file.

### Before and after

Current reference pipeline (simplified):

```bash
jq -cn --arg workflow "$WORKFLOW" --arg hash "$intent_hash" \
  '{workflow:$workflow, intentHash:$hash, outcome:"Verified"}' \
  > /tmp/execution-result
```

Proposed:

```bash
iacstack result --outcome Verified
```

Both produce the same versioned protocol envelope. The CLI validates and writes the output; Argo remains responsible for collecting and publishing it.

## 6. Workflow integration

### Reuse an existing script

A workflow developer can include the CLI binary in their execution image, call it from an existing shell script, and preserve the orchestration and business logic. The example below is pseudocode split into workflow stages, not a complete runnable Terraform pipeline.

```bash
# Preparation stage: resolve and verify source and destination.
iacstack resolve --reference "$GIT_COMMIT" --binding "$TARGET_BINDING"

# Planning and governance stages: existing toolchain.
terraform plan -out=plan.bin
# Evaluate policy, obtain approval if necessary, preserve approved plan identity.

# Authorization request stage: publish output before the claim stage starts.
iacstack authorization request --token "$PLAN_HASH"
```

```bash
# Apply stage: validate approved plan, target binding, and state first.
# Fail closed if the claim is not obtained.
iacstack authorization claim --token "$PLAN_HASH" || exit 1
terraform apply plan.bin
```

```bash
# Verification stage: report success only after verification.
# Perform the organization's actual verification first.
iacstack result --outcome Verified --reason PlanVerified
```

The workflow must branch correctly for NoChanges, Blocked, Cancelled and operational failures, verify the approved artifact and preserve locking. The CLI is not a substitute for those controls.

### Use the CLI directly in Argo

A separate step can call the CLI directly after verified execution. Proposed image name and version are placeholders, not published artifacts.

```yaml
- name: report-verified
  container:
    image: ghcr.io/iacstack/iac-stack-cli:v0.1.0
    command: [iacstack]
    args: [result, --outcome, Verified]
    env:
      - name: INTENT
        value: "{{workflow.parameters.intent}}"
      - name: WORKFLOW
        value: "{{workflow.name}}"
  outputs:
    parameters:
      - name: execution-result
        globalName: execution-result
        valueFrom:
          path: /tmp/execution-result
```

This step must depend on actual successful verification. The same pattern can be used for resolution and progress. The claim should remain within the mutation step, immediately before mutation and after workflow-specific integrity and binding validation.

### Argo output mapping

| Message | Proposed default output file | Standard global parameter |
| --- | --- | --- |
| Resolved source | `/tmp/resolved-source` | `resolved-source` |
| Progress | `/tmp/execution-state` | `execution-state` |
| Authorization request | `/tmp/authorization-request` | `authorization-request` |
| Result | `/tmp/execution-result` | `execution-result` |

Argo collects file-based outputs on step completion; writing a local file does not itself notify the controller. Publish the authorization request in a completed step before a later step waits for the grant. Do not combine a request that has not yet been published with a blocking claim command in the same step. Any reusable template must preserve this ordering. The workflow must handle conditional outputs and stale files according to the contract and Argo template semantics.

## 7. Authorization and safety invariants

Authorization is enabled by default in the current POC integration. The client must preserve the existing handshake guarantees, rather than reduce them to a best-effort check.

- Validate stack identity (UID and namespace/name), generation, revision and deletion intent, execution identity, matching authorization token, suspension and cancellation state, as required by the protocol.
- Use a conditional status patch with a resourceVersion test for the claim; do not overwrite another claim or modify arbitrary stack status.
- Re-read and validate on retryable conflicts; distinguish rejected, expired and ambiguous operations. If claim success cannot be established, do not mutate infrastructure. Define explicit recovery behavior for ambiguous responses.
- Keep the claim close to the mutation, and preserve the controller's cancellation-versus-claim arbitration. Once a valid claim wins, the controller must track the active mutation rather than assume it can safely terminate it.
- A successful CLI call is not an approval of the plan or target. The workflow must validate artifact integrity, current target binding, locking, credentials and business authorization.
- Use least-privilege RBAC and admission controls; only trusted workflow identities may write the permitted claim. Never log raw secrets, plans, state, tokens or full unredacted intent.
- Preserve bounded output sizes and strict decoding rules; current adapter limits envelopes to 4 KiB. Reject invalid field types, unknown/duplicate fields where the contract requires strictness, and contradictory messages.

When an integration explicitly disables the handshake, it must not emit authorization requests or claims. The same CLI can still be used for intent, resolution, optional progress and results. The current controller observes an active execution to completion rather than assuming it can cancel it safely, and conservatively blocks ambiguous missing executions. This mode does not remove governance or state-locking requirements.

## 8. Implementation and distribution

Proposed structure (not an existing repository layout):

```text
cmd/
  controller/
  iacstack/
pkg/
  contract/           # Shared protocol types, codecs and validation
internal/
  controller/         # Reconciliation
  execution/          # Execution adapters
  cli/                # Command handling, output transport and claim client
examples/
  workflows/         # Reference templates and integration examples
```

Implement the CLI in Go and reuse canonical contract definitions and validation primitives with the controller. Do not couple the CLI to the Terraform reference runner or duplicate protocol logic unnecessarily. The Kubernetes claim client and controller have distinct responsibilities even when sharing types.

Build once per release and target platform, test and publish immutable artifacts through the project release pipeline. Consumers select a compatible version rather than compiling the CLI themselves.

Proposed artifacts:

- Versioned CLI binaries for relevant platforms and architectures (initially Linux amd64/arm64 is a candidate).
- Minimal OCI image for direct execution or multi-stage copying.
- Controller and CLI release compatibility documentation, checksums, SBOM, signatures and provenance.
- Reusable Argo templates and reference workflows.

Example for a consumer-owned execution image:

```dockerfile
FROM ghcr.io/iacstack/iac-stack-cli:v0.1.0 AS cli
FROM organization/terraform-executor:1.0.0
COPY --from=cli /usr/local/bin/iacstack /usr/local/bin/iacstack
```

These image tags are illustrative. The actual distribution and image paths must be established and verified. Production consumers should pin immutable artifact digests under their supply-chain policy.

## 9. Versioning and future engines

Define a formal Execution Contract version and compatibility policy before public release. This is distinct from the Kubernetes API version and CLI binary version. The controller and CLI must agree on the contract version; workflows should not silently negotiate an incompatible schema. Specify version discovery, validation and upgrade behavior before choosing a version field or changing message layouts.

Argo Workflows is the initial and only implemented engine integration. Future Tekton support may require a transport implementation for Tekton Results and its execution identity semantics, while keeping the same user-facing commands and shared protocol types where feasible. Pulumi is a potential IaC integration, not validated support.

No separate CLI is needed for each IaC tool, environment, governance policy or custom workflow. Changes to the CLI are justified by protocol evolution, new transports, compatibility fixes or defects, not routine changes to consumer pipelines.

## 10. Acceptance criteria

- One CLI build per target platform/version works across the Terraform and OpenTofu reference workflows and at least two independently authored workflow designs.
- Existing workflow logic can be reused without depending on the project's Terraform executor image.
- Output envelopes match the canonical contract and are accepted by the controller; malformed, oversized, stale, duplicate or incompatible messages are rejected as appropriate.
- Verify real Argo publication, including resolution before progress, request publication before claim, functional results and native terminal phase agreement.
- Verify authorization enabled and disabled, manual approval and automatic policy approval, NoChanges, Blocked, Cancelled, failure and destroy paths.
- Test claim races, concurrent claims, resourceVersion conflicts, stale intent, suspend/delete, cancellation, API failure, timeouts and ambiguous responses; no mutation follows an unconfirmed claim.
- Unit, integration and end-to-end tests cover protocol compatibility, output mappings and actual controller behavior. Provide a reusable conformance test suite for custom workflows.
- Publish versioned artifacts and practical integration documentation; demonstrate a brownfield migration with measurable integration effort and no unintended infrastructure recreation.

## 11. Open implementation decisions

- Final executable/package/image naming and release matrix.
- CLI command/flag conventions, output configuration, error codes and timeouts.
- Exact contract version mechanism and compatibility policy, including the `context` → `inputs` change.
- Shared Go package boundaries and reusable Argo template packaging.
- Recovery semantics for ambiguous claims and exact transport implementation for future engines.

The CLI remains optional. Direct protocol implementation must remain a supported integration approach for advanced consumers. No code, binaries or release artifacts are delivered by this design document.
