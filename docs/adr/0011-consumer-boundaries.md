# ADR 0011 — Keep Backstage and MCP as independent, authorized contract consumers


> Partially superseded by [ADR 0035](0035-composition-admission.md) only for direct submission of Composition in explicitly authorized, dedicated destinations. GitOps remains the exclusive writer in GitOps destinations.

- Status: Accepted (retrospective architecture/design record)
- Date (UTC): 2026-12-24 (registration)
- Product / context: IaC Stack Controller
- Base and official references: main baseline `1cb0b8cf6fba`; [docs/design/rfc-004-backstage-integration.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/design/rfc-004-backstage-integration.md); [docs/design/rfc-006-mcp-integration.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/design/rfc-006-mcp-integration.md)
- Related RFC/design: [docs/design/rfc-004-backstage-integration.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/design/rfc-004-backstage-integration.md); [docs/design/rfc-006-mcp-integration.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/design/rfc-006-mcp-integration.md)
- Decision authority: project maintainer; recorded public design and contract sources above.

## Context and problem

Platform engineers and squads need self-service, fleet operation and assisted diagnostics, without duplicating orchestration or allowing a UI/agent to undo GitOps reconciliation.

## Options considered

- Build a UI, catalog, or AI assistant into the controller: adds unrelated runtime dependencies and product responsibilities.
- Give clients broad status/spec patch permissions and direct apply: bypasses contracts and conflicts with desired state in Git.
- Maintain separately released consumers of the controller's documented contract (chosen).

## Decision

Backstage renders and operates on authorized observations; declarative creation and modification use governed Git changes and PR/MR review via configured SCM integrations. Golden Paths compose approved definitions but do not create a second executor. MCP provides diagnostic tools first and narrowly authorized operations for existing stacks, using the controller's typed requests and approval contracts; it must not rewrite desired YAML, directly invoke a Terraform apply or bypass GitOps/policy. Both consumers identify target cluster, namespace and UID, use observed capabilities and eligibility, preserve request IDs on ambiguous submissions and track actual terminal results. Policy Gate evaluation remains independent.

## Consequences and guarantees

Clients release and qualify independently while sharing the same contract. Their UX filters and ownership labels do not replace Kubernetes RBAC and admission. History is bounded by retained native/contract evidence; don't infer missing artifacts, display secrets or invent a second authoritative operational database. No MCP or Backstage runtime dependency in the controller.

## Validation

Verify read-only diagnostics, distinct permission scopes, stale target identity, ambiguous request delivery and source-controlled GitOps flow without direct infrastructure mutation.

## Related decisions

- [ADR 0001 — Kubernetes-native lifecycle coordination, not an infrastructure executor](0001-kubernetes-native-lifecycle.md)
- [ADR 0002 — Use a versioned execution contract and platform-registered integrations](0002-contract-and-registered-integrations.md)
- [ADR 0003 — Bind authorization to an exact attempt and serialize writes](0003-execution-identity-and-claim.md)
- [ADR 0004 — Keep deterministic policy, human approval and controller authorization separate](0004-policy-and-human-approval.md)
- [ADR 0005 — Keep Continuous reconciliation and OnDemand operations distinct](0005-continuous-and-individual-requests.md)
- [ADR 0007 — Delegate only evidence-bound manual retry](0007-manual-retry-and-closure.md)
- [ADR 0009 — Detect dependency impact without cascading infrastructure mutation](0009-dependency-impact-and-isolated-checks.md)
- [ADR 0010 — Expose optional, truthful fleet observability without a monitoring dependency](0010-observability.md)
