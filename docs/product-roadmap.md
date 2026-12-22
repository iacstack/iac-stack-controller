# IaC Stack product roadmap

IaC Stack is a Kubernetes controller for orchestrating provisioning and Day-2 operations. It reconciles the declared intent, coordinates executions and records outcomes. The registered workflow owns the tool-specific steps, policy evaluation and infrastructure changes. Argo Workflows is the supported execution engine today.

## Released and validated baseline

- **[v0.2.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.2.0):** on-demand and calendar-based reconciliation with IANA time zones, fleet discovery by namespace, label and state, and operational metrics. Cron and API requests trigger reconciliation; neither authorizes an infrastructure change.
- **[v0.3.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.3.0):** a cluster-wide watch by default with a restricted option, stack-local execution and ServiceAccounts, and additive execution-output aliases that preserve earlier mappings.
- **[v0.4.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.4.0):** read-only `kubectl iacstack status` connects the stack, the reconciliation request and the recorded attempt without requiring read access to Argo Workflows. The [JSON contract](reconciliation-triggers.md#public-status-contract) distinguishes a missing request from a forbidden read and links policy decisions only to the displayed execution. Release evidence includes focused Terraform scenarios, packaged install and upgrade, and public quickstart acceptance in Kind; it does not imply fresh EKS acceptance.
- **Independent Ansible preview:** the [Nginx lab](https://github.com/iacstack/iac-stack-controller/actions/runs/50675411203) on v0.3.0 exercised creation, observed drift, repair and a no-op repeat in Kind. This is not v0.4.0 or EC2/SSM qualification.

The current resource is `IaCStack` in `iacstack.io/v1alpha1`. Read the [contract compatibility policy](../RELEASE_PROCESS.md#contract-compatibility-policy) for patch and minor releases and the packaged upgrade gate. The API and product version are separate; this policy does not declare a stable v1 API. The [EVO identifiers and original proposals](planned-evolutions.md) remain available as design history.

## 1. Operational contract and stability

- **Diagnostics and fleet:** build on the released CLI. Make remaining block reasons actionable, correlate the trigger, attempt and exact Workflow with supported logs, plan or report, and distinguish unevaluated results from no drift. Reuse existing status where possible. Keep execution history and large or sensitive artifacts out of CR status; document retention and access. Retain the 100-stack mixed-state validation target from EVO-003, including combined filters, namespace isolation, stale or expired decisions and recovery.
- **Governance:** standardize a policy summary with a reason and report reference where needed. Keep human approval separate from technical authorization. OPA, IaC Policy Gate, Checkov/Trivy and Infracost belong in reference workflows, not in the controller. The [RFC-001 proposal](design/rfc-001-iac-policy-gate-integration.md) defines the optional Policy Gate reference workflow, evidence lifecycle and acceptance criteria for Q1 2027.
- **Observability:** provide optional dashboards for an existing Grafana/Prometheus installation, without adding a Grafana dependency to the controller.
- **Compatibility:** enforce the policy on CLI, Helm and API changes. Preserve legacy aliases and active attempts on upgrade. Set criteria for a v1beta1 API and a stable product release independently; evolve the schema for concrete needs.

## 2. Hands-on and acceptance roadmap

Keep one progressive, hands-on index that links to the existing guides rather than duplicating instructions. Each walkthrough states the request, how the operator follows it through the Kubernetes API or CLI, the expected decision and outcome, and the cleanup. Label recorded Kind and EKS evidence separately; planned examples are not validated support.

### Current Terraform lifecycle

Present the existing behavior in five short walkthroughs, using the [README hands-on links](../README.md#hands-on-scenarios) and the [existing E2E suite](../tests/e2e/README.md):

1. **Direct apply:** create an `IaCStack`, follow plan/apply and inspect the final status without human approval.
2. **Manual approval:** inspect the saved plan, approve one request and reject another; verify nothing applies in the rejected case.
3. **Policy governance:** evaluate the plan with OPA and show when policy allows the workflow to proceed, asks for approval or blocks it.
4. **Continuous reconciliation:** change a managed setting outside the workflow and show detection, policy-controlled correction and verification. Include a no-change run.
5. **Lifecycle and cleanup:** follow a stack update and then a governed destroy on disposable resources. Contrast it with `Retain`; make clear that deleting the declaration does not always delete the infrastructure.

**Short diagnostic beat for existing demos:** in the Terraform direct, manual and OPA walkthroughs, stop once at the IaCStack condition, show the matching Workflow step and its review artifact, then connect the decision to the final status. Reuse that beat in the planned Ansible example with its own check or report rather than calling it a Terraform plan.

### Keep validating the released reconciliation triggers

- **Cron:** use a short calendar schedule with an explicit IANA time zone. Verify exclusivity with the interval, suspension, restart and no overlapping executions.
- **On demand:** request reconciliation of the existing stack via the API without changing its spec. Verify targeting, duplicate handling and that workflow approval applies the same way as for a scheduled check.

### Next Day-2 milestone: validate the Ansible workflow

- **Local first:** repeat the published-version Kind test against the version being demonstrated. Keep the v0.3.0 result labeled separately until that run passes.
- **Day 1 in an AWS sandbox:** Terraform provisions a disposable EC2 instance; a separate Ansible stack connects via SSM, installs Nginx, waits for reachability and verifies an HTTP response. Repeat and verify no change. The EC2/SSM journey is planned until validated end to end.
- **Day 2, via cron:** the Ansible stack checks a small, reversible hardening setting daily. Induce a deviation and show detection, approval or automatic correction according to policy, and verification.
- **Day 2, on demand:** change that setting, or use the health of a lab agent as a follow-up. Send a signal through an external adapter to the reconciliation API. Verify that only the existing Ansible stack runs, no Terraform apply is needed and approval rules still apply. An unreachable host is a check failure, not evidence of drift.
- **Follow-up configuration example:** maintain a managed proxy setting on the lab VM, using the same Ansible workflow contract. Keep cloud-specific inventory, transport and credentials out of the controller.

### Planned: operations without Ansible

- **Scheduled VM power state:** register a Shell workflow that uses the AWS CLI to inspect and start or stop a scoped group of lab EC2 instances. Configure weekday checks at 08:00 and 18:00 with a separate time zone on the `IaCStack`. The controller owns the schedule; the workflow evaluates the current window and the actual power state before acting. Verify both transitions, a no-op when already converged, and suspension of scheduled checks through the stack. Use scoped credentials and guard against changing instances outside the lab group. AWS CLI is one reference executor, not a controller dependency. This example is planned after release and is not a release gate.

### Planned: troubleshooting and traceability demos

Plan these as short operator walkthroughs and videos, not as release gates. Use disposable fixtures and redact credentials, raw state, sensitive plans, and logs before publishing. Present existing commands as the starting point; demonstrate new trigger fields, CLI behavior, or telemetry only after validation on the release being shown.

1. **What happened to my stack?** Introduce a reversible failure in a lab workflow after a review artifact has been produced. Start with `kubectl iacstack status "$STACK" -n "$STACK_NS"`, the stack details and matching Kubernetes Events. Capture the attempt sequence and the recorded Workflow namespace, name and UID; verify the UID before following the Workflow. While this is still the current attempt, use `kubectl iacstack steps "$STACK" -n "$STACK_NS"`, then `kubectl iacstack logs "$STACK" -n "$STACK_NS" --node "$NODE_ID"`. Retrieve the exact plan or report if that node emitted it with `kubectl iacstack artifacts "$STACK" -n "$STACK_NS" --node "$NODE_ID" --artifact "$ARTIFACT"`; show `kubectl iacstack plan "$STACK" -n "$STACK_NS"` separately while a review is pending. Preserve the failed attempt reference before retrying. Fix the lab cause, confirm the old execution is no longer running, then follow the supported retry path or submit corrected intent and review any fresh approval before a write. Finish with a verified result, not just a green Workflow.
2. **Which stacks need attention?** In the namespaces the operator can read, start with `kubectl -n "$STACK_NS" get iacstacks -l team=platform -o wide` and group the results by condition, phase and reason. Show one pending human approval, one drift case and one failed attempt; check the recorded gate because waiting alone does not prove approval is pending. Correlate `status.execution.trigger` and the exact attempt with `status.lastReconcileRequest` for an accepted on-demand request; compare a cron-triggered `DriftCheck` with the configured schedule and the execution timestamp. Try the documented metrics such as `iacstack_drift_pending`, if the lab exposes them, as a fleet signal rather than an audit trail. Trace the attempt across status, Events and logs; only add a distributed trace view if the demo environment actually emits one.

Use the [troubleshooting guide](../website/content/docs/operations/troubleshooting.md) for object identity, Events and log correlation, the [trigger guide](reconciliation-triggers.md) for request acknowledgement, and the [operational metrics notes](operations.md#observabilidade-operacional) for supported series and caveats.

## Reusable workflow templates

Adoption should not require writing an Argo Workflow from scratch. Ship runnable reference templates alongside the hands-on guides, with one documented extension path for teams bringing their own workflow.

- **Terraform and OpenTofu:** build on the existing examples. Reuse the same execution-contract and reporting steps where practical, while preserving tool-specific runner, plan, apply, state and artifact handling. Keep direct, manual-approval and policy-governed paths easy to find and run.
- **Ansible:** provide a minimal reference template and an OPA-governed example after validating the local pilot. Resolve and validate targets, inspect without writing, then execute and verify only when needed. The governed template sends OPA a structured summary of targets, environment, observed deviation and proposed correction. Demonstrate automatic remediation, a manual approval gate and policy denial. OPA evaluates the policy; the workflow enforces it. Do not pass Ansible output off as a Terraform plan or assume the existing IaC Policy Gate CLI accepts it.
- **Bring your own steps:** document the replaceable inventory, checks, policies and execution steps; keep execution identity, authorization (when enabled) and terminal status reporting intact. Show how to register an alias, run the example unchanged, and replace one step using the documented contract. Keep the references readable and avoid a single template with tool-specific branches for every engine.
- **Acceptance:** someone new can run a starter template, identify where the approval and result are reported, and adapt one of their own steps without controller code changes. For Ansible with OPA, verify denied and pending-approval runs do not write, and verify an approved run acts only on the reviewed target and change.

## Advanced scenarios: after the current validation roadmap

These demos follow validation of the existing roadmap. They are not release gates or claims of shipped support. Capture what an operator starts with, the decision they can see, and the evidence that the workflow stayed within scope.

1. **Adopt an existing Terraform stack without recreating resources.** Bring a versioned module, an existing state backend and a compatible workflow. Verify state identity and exclusive ownership, stop the previous executor before handing over control, and require a first plan with no infrastructure changes. Then demonstrate one small, reviewed change through the IaC Stack. The demo answers: can a team adopt it without rewriting everything?
2. **Handle an emergency change without immediately undoing it.** Make a controlled manual change to a disposable resource. Demonstrate an approved observe-only policy during the incident, with other writers accounted for. Afterward, either incorporate the change into Git or approve a fresh plan to revert it. Change the target or intent while a plan is waiting and verify that the stale approval cannot authorize a write. The demo answers: can emergency access coexist with auditable reconciliation?
3. **Roll out a fleet change in small batches.** Use a workflow to update a small first batch, check health and only then release the next batch. Inject a failure in the first batch and verify that the remaining machines were not touched; report results per target. The workflow owns batch sizing, health checks and the stop rule. The IaC Stack governs and tracks the execution. The demo answers: can operators make progress without risking the whole fleet?

After recording the evidence, consolidate these with the earlier walkthroughs into a short adoption story. Prefer demos that show a concrete operator problem and a verified outcome over a list of integrations.

## 3. Event-driven Day 2, experience and adapters

- **Events and actions:** start with Kubernetes dependency readiness as an event source and reuse the existing request, queue and approval path. Deduplicate events, preserve concurrency limits, and apply maintenance windows where needed. Keep continuous reconciliation separate from one-off actions. Add scoped shell/CLI start-stop and remediation recipes, and add external event sources only for concrete use cases.
- **Backstage:** pilot a plugin with read-only stack and execution views by domain, including drift, approvals and reports. The POC's preview does not establish live integration. Add retry, run-now and approval through the same API and RBAC only after validating the read path. Port is a later integration.
- **MCP:** start with read-only diagnostics via the structured API and CLI; no infrastructure mutation or approval.
- **In-cluster adapters:** Argo Workflows remains the reference. Add Tekton with a pilot adopter and evaluate a lightweight Kubernetes Job adapter for simple runs. GitHub Actions and GitLab CI remain clients or triggers, not controller executors. Preserve the execution contract and workload identity across adapters.

## Release versioning

The project is pre-1.0. See [the current release](https://github.com/iacstack/iac-stack-controller/releases/latest) for version-specific changes and packages. Future previews use an explicit `alpha.N`, `beta.N` or `rc.N` suffix.

Git tags, GitHub Releases, and the controller, OpenTofu runner, and Terraform runner image tags in GHCR use the same `vMAJOR.MINOR.PATCH` form, with no leading zeros in the numbers. The Helm chart uses the corresponding SemVer without the `v` prefix (for example, `0.1.0-alpha.1`), and `appVersion` records the Git tag. The Kubernetes API version, such as `v1alpha1`, tracks the resource schema separately.

[Helm chart](../charts/iacstack-controller/) · [Planned evolutions](planned-evolutions.md)

The release procedure and community governance now live in [RELEASE_PROCESS.md](../RELEASE_PROCESS.md) and [GOVERNANCE.md](../GOVERNANCE.md). Distribution review and independent acceptance remain prerequisites for public announcement.
