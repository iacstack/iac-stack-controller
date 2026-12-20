# IaC Stack product roadmap

IaC Stack is a Kubernetes-native control plane for provisioning and operating infrastructure. The controller reconciles intent, coordinates execution and tracks the outcome. Workflows retain ownership of tool-specific steps, policy evaluation and infrastructure changes.

## Baseline

- **Released in v0.2.0:** calendar-based reconciliation with an IANA time zone, on-demand reconciliation, fleet discovery by namespace, label and state, and operational metrics. Cron and on-demand requests signal reconciliation; neither authorizes an infrastructure change.
- **v0.3.0 milestone:** cluster-wide watch by default with a restricted option, stack-local execution and ServiceAccounts, and additive execution-output aliases that preserve existing mappings. This roadmap does not certify or change the release.
- The declarative API and optional execution-contract CLI are already in use. The compatibility work below is distinct from implementing them. See [design history and EVO identifiers](planned-evolutions.md).

## 1. Operational contract and stability

- **Controller:** make existing wait and block reasons actionable. For example, show that an accepted reconciliation request is waiting for the active attempt, and identify that attempt. Reuse existing status fields where possible; add only what is needed.
- **API and CLI:** consolidate fleet views for approval, phase, drift and failure. Correlate the trigger, attempt and Workflow with the exact logs, plan or report. Distinguish not evaluated from no drift. Keep execution history and large or sensitive artifacts out of CR status; document retention and access.
- **Governance:** standardize a policy decision summary with a reason and report reference where needed. Keep human approval separate from technical authorization. OPA and IaC Policy Gate, Checkov/Trivy and Infracost belong in reference workflows, not in the controller.
- **Observability:** provide optional dashboards for an existing Grafana/Prometheus installation. No Grafana dependency in the controller.
- **Compatibility:** document the supported CRD, status, CLI and execution contracts, the deprecation policy, and preservation of legacy aliases and active attempts on upgrade. Define the criteria for a v1beta1 API and a stable product release independently; evolve the schema only for concrete needs.

## Hands-on and acceptance roadmap

This is the second milestone: prove adoption and Day 2, then record the walkthroughs. Label Kind and EKS evidence separately; a planned example is not validated support.

- **First Day 2 recipe:** repeat the Ansible Kind lab against v0.3.0. On AWS, provision a disposable EC2 instance with Terraform, then use a separate Ansible stack via SSM to configure and verify it. Exercise induced drift, an on-demand and scheduled check, policy-controlled correction and a no-op repeat. An unreachable host is a check failure, not drift. Keep inventory, transport and AWS permissions in the workflow.
- **Adopt existing infrastructure:** preserve state ownership, locking and identity. Start with a plan that makes no changes, then make one reviewed change after the previous writer has handed over control. Cover clean installation and upgrade with retained in-flight execution and state.
- **Operate a fleet:** retain the 100-stack mixed-state target from EVO-003. Cover combined filters, namespace isolation, stale or expired decisions and recovery.
- **Reference catalog and demos:** direct apply, manual approval and rejection, policy allow/deny, drift and no-op, retain versus governed destroy, and troubleshooting from stack status to the exact workflow step and artifact. Include both Terraform/OpenTofu and Ansible or shell where relevant. Terraform plan reporting and Ansible check output are not interchangeable.
- **Advanced scenarios:** emergency change in observe-only mode, followed by a reviewed reconciliation; progressive rollout in batches with a stop on failed health checks. Reuse existing walkthroughs rather than duplicating them.

## 3. Event-driven Day 2, experience and adapters

- **Events and actions:** start with Kubernetes dependency readiness and reuse the existing request/queue and approval path. Deduplicate events, preserve concurrency limits, and apply maintenance windows where needed. Keep continuous reconciliation separate from one-off actions. Add scoped shell/CLI start-stop and remediation recipes; add external event sources only for concrete use cases.
- **Official Backstage plugin:** pilot in the platform POC. Start with read-only stack and execution views by domain, including drift, approvals and reports. Add retry, run now and approval through the same API and RBAC only after the read path is proven. Keep Port as a later integration.
- **MCP:** start with read-only diagnostics using the same structured API and CLI; no infrastructure mutation or approval.
- **In-cluster adapters:** Argo Workflows remains the reference. Add Tekton with a pilot adopter; evaluate a lightweight Kubernetes Job adapter for simple runs. GitHub Actions and GitLab CI are clients or triggers, not controller executors. Preserve the execution contract and workload identity across adapters.

The [release process](../RELEASE_PROCESS.md) and [project governance](../GOVERNANCE.md) are maintained separately from product priorities.
