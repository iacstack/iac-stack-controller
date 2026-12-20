# Product roadmap

The standalone project originates in a Platform Engineering proof of concept. During the initial alpha phase, the project aims to:

- Extract and consolidate the controller, API, and execution contract.
- Establish standalone installation, documentation, and reference workflows.
- Validate brownfield adoption with existing infrastructure and state.
- Validate end-to-end reconciliation, governance, failure recovery, and operational behavior.
- Establish release, contribution, security, and licensing practices.

Additional IaC tools require compatible workflows and separate validation.

## Planned: on-demand and scheduled reconciliation, and Ansible

**Release target:** the next controller release targets on-demand reconciliation and calendar scheduling (EVO-003). Ansible reference validation (EVO-004) remains planned after that release. No version number is assigned here.

- [On-demand reconciliation](planned-evolutions.md#first-increment-request-reconciliation-of-an-existing-stack): request a check of an existing stack through the Kubernetes API, without changing its desired state or bypassing workflow approval.
- [Calendar-based reconciliation](planned-evolutions.md#calendar-based-reconciliation): use Kubernetes-style cron and a separate IANA time zone as an alternative to the existing drift interval. The controller owns both schedules and on-demand requests; Argo only executes the workflow.
- [Ansible reference workflow](planned-evolutions.md#evolution-004--ansible-reference-workflow-validation): provision a VM and verify Nginx on day 1, then maintain a small configuration baseline on day 2 with daily drift checks and an on-demand check. The controller remains independent of cloud, inventory and connection method.

The implemented Kubernetes resource kind is `IaCStack`, with an initial `v1alpha1` API. The current API group is `iacstack.io`. Installation uses the versioned OCI Helm chart and GHCR images. The alpha API does not imply a stable compatibility guarantee.

## Hands-on and acceptance roadmap

Keep one progressive, hands-on index that links to the existing guides rather than duplicating instructions. Each walkthrough states the request, how the operator follows it through the Kubernetes API or CLI, the expected decision and outcome, and the cleanup. Label recorded Kind and EKS evidence separately; planned examples are not validated support.

### Current Terraform lifecycle

Present the existing behavior in five short walkthroughs, using the [README hands-on links](../README.md#hands-on-scenarios) and the [existing E2E suite](../tests/e2e/README.md):

1. **Direct apply:** create an `IaCStack`, follow plan/apply and inspect the final status without human approval.
2. **Manual approval:** inspect the saved plan, approve one request and reject another; verify nothing applies in the rejected case.
3. **Policy governance:** evaluate the plan with OPA and show when policy allows the workflow to proceed, asks for approval or blocks it.
4. **Continuous reconciliation:** change a managed setting outside the workflow and show detection, policy-controlled correction and verification. Include a no-change run.
5. **Lifecycle and cleanup:** follow a stack update and then a governed destroy on disposable resources. Contrast it with `Retain`; make clear that deleting the declaration does not always delete the infrastructure.

**Short diagnostic beat for existing demos:** in the Terraform direct, manual and OPA walkthroughs, stop once at the IaCStack condition, show the matching Workflow step and its review artifact, then connect the decision to the final status. Reuse that beat in the planned Ansible example with its own check or report rather than calling it a Terraform plan.

### Next release: prove the reconciliation triggers

- **Cron:** use a short calendar schedule with an explicit IANA time zone. Verify exclusivity with the interval, suspension, restart and no overlapping executions.
- **On demand:** request reconciliation of the existing stack via the API without changing its spec. Verify targeting, duplicate handling and that workflow approval applies the same way as for a scheduled check.

### After release: Ansible pilot

- **Day 1:** Terraform provisions a disposable VM; a separate Ansible stack installs Nginx, waits for reachability and verifies an HTTP response. Repeat and verify no change.
- **Day 2, via cron:** the Ansible stack checks a small, reversible hardening setting daily. Induce a deviation and show detection, approval or automatic correction according to policy, and verification.
- **Day 2, on demand:** change that setting, or use the health of a lab agent as a follow-up. Send a signal through an external adapter to the reconciliation API. Verify that only the existing Ansible stack runs, no Terraform apply is needed and approval rules still apply. An unreachable host is a check failure, not evidence of drift.
- **Follow-up configuration example:** maintain a managed proxy setting on the lab VM, using the same Ansible workflow contract. Keep cloud-specific inventory, transport and credentials out of the controller.

### After release: a workflow without Ansible

- **Scheduled VM power state:** register a Shell workflow that uses the AWS CLI to inspect and start or stop a scoped group of lab EC2 instances. Configure weekday checks at 08:00 and 18:00 with a separate time zone on the `IaCStack`. The controller owns the schedule; the workflow evaluates the current window and the actual power state before acting. Verify both transitions, a no-op when already converged, and suspension of scheduled checks through the stack. Use scoped credentials and guard against changing instances outside the lab group. AWS CLI is one reference executor, not a controller dependency. This example is planned after release and is not a release gate.

### After release: troubleshooting and traceability demos

Plan these as short operator walkthroughs and videos, not as release gates. Use disposable fixtures and redact credentials, raw state, sensitive plans, and logs before publishing. Present existing commands as the starting point; demonstrate new trigger fields, CLI behavior, or telemetry only after validation on the release being shown.

1. **What happened to my stack?** Introduce a reversible failure in a lab workflow after a review artifact has been produced. Start with `kubectl -n "$STACK_NS" describe iacstack "$STACK"`, the stack status and matching Kubernetes Events. Capture the attempt sequence and the recorded Workflow namespace, name and UID; verify the UID before following the Workflow. While this is still the current attempt, use `kubectl iacstack steps "$STACK" -n "$STACK_NS"`, then `kubectl iacstack logs "$STACK" -n "$STACK_NS" --node "$NODE_ID"`. Retrieve the exact plan or report if that node emitted it with `kubectl iacstack artifacts "$STACK" -n "$STACK_NS" --node "$NODE_ID" --artifact "$ARTIFACT"`; show `kubectl iacstack plan "$STACK" -n "$STACK_NS"` separately while a review is pending. Preserve the failed attempt reference before retrying. Fix the lab cause, confirm the old execution is no longer running, then follow the supported retry path or submit corrected intent and review any fresh approval before a write. Finish with a verified result, not just a green Workflow.
2. **Which stacks need attention?** In the namespaces the operator can read, start with `kubectl -n "$STACK_NS" get iacstacks -l team=platform -o wide` and group the results by condition, phase and reason. Show one pending human approval, one drift case and one failed attempt; check the recorded gate because waiting alone does not prove approval is pending. Once reconciliations are validated, correlate `status.execution.trigger` and the exact attempt with `status.lastReconcileRequest` for an accepted on-demand request; compare a cron-triggered `DriftCheck` with the configured schedule and the execution timestamp. Try the documented metrics such as `iacstack_drift_pending`, if the lab exposes them, as a fleet signal rather than an audit trail. Trace the attempt across status, Events and logs; only add a distributed trace view if the demo environment actually emits one.

Use the [troubleshooting guide](../website/content/docs/operations/troubleshooting.md) for object identity, Events and log correlation, the [trigger guide](reconciliation-triggers.md) for request acknowledgement, and the [operational metrics notes](operations.md#observabilidade-operacional) for supported series and caveats.

## Reusable workflow templates

Adoption should not require writing an Argo Workflow from scratch. Ship runnable reference templates alongside the hands-on guides, with one documented extension path for teams bringing their own workflow.

- **Terraform and OpenTofu:** build on the existing examples. Reuse the same execution-contract and reporting steps where practical, while preserving tool-specific runner, plan, apply, state and artifact handling. Keep direct, manual-approval and policy-governed paths easy to find and run.
- **Ansible:** provide a minimal reference template and an OPA-governed example after the controller release. Resolve and validate targets, inspect without writing, then execute and verify only when needed. The governed template sends OPA a structured summary of targets, environment, observed deviation and proposed correction. Demonstrate automatic remediation, a manual approval gate and policy denial. OPA evaluates the policy; the workflow enforces it. Do not pass Ansible output off as a Terraform plan or assume the existing IaC Policy Gate CLI accepts it.
- **Bring your own steps:** document the replaceable inventory, checks, policies and execution steps; keep execution identity, authorization (when enabled) and terminal status reporting intact. Show how to register an alias, run the example unchanged, and replace one step using the documented contract. Keep the references readable and avoid a single template with tool-specific branches for every engine.
- **Acceptance:** someone new can run a starter template, identify where the approval and result are reported, and adapt one of their own steps without controller code changes. For Ansible with OPA, verify denied and pending-approval runs do not write, and verify an approved run acts only on the reviewed target and change.

## Advanced scenarios: after the current validation roadmap

These demos follow validation of the existing roadmap. They are not release gates or claims of shipped support. Capture what an operator starts with, the decision they can see, and the evidence that the workflow stayed within scope.

1. **Adopt an existing Terraform stack without recreating resources.** Bring a versioned module, an existing state backend and a compatible workflow. Verify state identity and exclusive ownership, stop the previous executor before handing over control, and require a first plan with no infrastructure changes. Then demonstrate one small, reviewed change through the IaC Stack. The demo answers: can a team adopt it without rewriting everything?
2. **Handle an emergency change without immediately undoing it.** Make a controlled manual change to a disposable resource. Demonstrate an approved observe-only policy during the incident, with other writers accounted for. Afterward, either incorporate the change into Git or approve a fresh plan to revert it. Change the target or intent while a plan is waiting and verify that the stale approval cannot authorize a write. The demo answers: can emergency access coexist with auditable reconciliation?
3. **Roll out a fleet change in small batches.** Use a workflow to update a small first batch, check health and only then release the next batch. Inject a failure in the first batch and verify that the remaining machines were not touched; report results per target. The workflow owns batch sizing, health checks and the stop rule. The IaC Stack governs and tracks the execution. The demo answers: can operators make progress without risking the whole fleet?

After recording the evidence, consolidate these with the earlier walkthroughs into a short adoption story. Prefer demos that show a concrete operator problem and a verified outcome over a list of integrations.

## Release versioning

The project is pre-1.0. [v0.1.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.1.0) was the first official release after the alpha candidates. See [the current release](https://github.com/iacstack/iac-stack-controller/releases/latest) for version-specific changes and packages. Future previews use an explicit `alpha.N`, `beta.N` or `rc.N` suffix.

Git tags, GitHub Releases, and the controller, OpenTofu runner, and Terraform runner image tags in GHCR use the same `vMAJOR.MINOR.PATCH` form, with no leading zeros in the numbers. The Helm chart uses the corresponding SemVer without the `v` prefix (for example, `0.1.0-alpha.1`), and `appVersion` will record the Git tag. The Kubernetes API version, such as `v1alpha1`, tracks the resource schema separately.

[Helm chart](../charts/iacstack-controller/) · [Planned evolutions](planned-evolutions.md)

The release procedure and community governance now live in [RELEASE_PROCESS.md](../RELEASE_PROCESS.md) and [GOVERNANCE.md](../GOVERNANCE.md). Distribution review and independent acceptance remain prerequisites for public announcement.
