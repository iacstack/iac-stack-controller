---
title: Documentation
type: docs
weight: 1
---

IaC Stack is an open-source Kubernetes controller for infrastructure as code. A pipeline can succeed today and a resource can change tomorrow. Schedule checks to catch those changes, decide who can approve a fix and see the result in Kubernetes.

[What is IaC Stack?]({{< relref "/docs/what-is-iacstack" >}}) · [Why Kubernetes?]({{< relref "/docs/concepts/kubernetes-api-first" >}}) · [Stack or Composition?]({{< relref "/docs/concepts" >}}) · [Compare controllers]({{< relref "/docs/concepts/choosing-a-controller" >}})

## Run your first stack

An **IaCStack** is a Kubernetes resource that holds your request and the latest observed result. It persists across runs.

**[Deploy an NGINX page with Terraform on Kind]({{< relref "/docs/getting-started/quickstart" >}}).** Choose Argo Workflows or Tekton Pipelines. Review and approve the plan in the CLI. Scale from two replicas to five outside Terraform, then review the proposed fix and verify that NGINX returns to two.

[Prefer Tekton, an existing cluster or EKS? Compare the quickstarts.]({{< relref "/docs/getting-started" >}})

## Create two Stacks with one request

**[Your first Composition on Kind]({{< relref "/docs/getting-started/composition-kind" >}}).** The platform offers HTTP Echo and NGINX together. Submit one **IaCStackComposition** and the controller creates two Stacks, each with its own plan. Scale NGINX from two replicas to five, then verify the correction without rerunning Echo.

[Read v0.9.2 status]({{< relref "/docs/reference/operator-cli#operational-status" >}}) · [Output impact · historical v0.9.0 guide]({{< relref "/docs/platform-090/impact" >}}) · [Upgrade from 0.9.0]({{< relref "/docs/operations/helm-lifecycle#upgrade-092" >}})

## Use automation you already have

- [Generate and validate a workflow locally]({{< relref "/docs/getting-started/generate" >}}) for Argo Workflows or Tekton Pipelines.
- Connect [a Terraform or OpenTofu module]({{< relref "/docs/tutorials/bring-your-own" >}}), [an Ansible playbook]({{< relref "/docs/tutorials/ansible" >}}) or [a shell script]({{< relref "/docs/tutorials/day2-scripts" >}}).
- [Evaluate adoption]({{< relref "/docs/tutorials/evaluating-adoption" >}}) and [compare eight reference architectures]({{< relref "/docs/reference-architectures" >}}).

## Add the controls your team needs

| Question | Guide |
| --- | --- |
| Who can request, approve and apply a change? | [Governance and approval]({{< relref "/docs/operations/approval" >}}) · [RBAC and identity]({{< relref "/docs/operations/rbac-identity" >}}) |
| How do I monitor all Stacks? | [Observability]({{< relref "/docs/operations/observability" >}}) · [Fleet dashboard]({{< relref "/docs/tutorials/fleet-dashboard" >}}) |
| Which step failed or needs approval? | [Status, steps and logs]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) · [Operator CLI]({{< relref "/docs/reference/operator-cli" >}}) |
| What changed outside the workflow? | [Try drift in Kind]({{< relref "/docs/getting-started/quickstart" >}}#verified) |
| When can a periodic repair start? | [Cron, intervals and remediation windows]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) |
| Can I request one operation? | [RunRequest]({{< relref "/docs/reference/run-requests" >}}) · [Hands-on example]({{< relref "/docs/tutorials/manual-run-request" >}}) |
| How can a team request its own environment? | [Self-service with Backstage]({{< relref "/docs/reference-architectures/patterns/self-service" >}}) · [Lab · Backstage]({{< relref "/docs/labs/backstage" >}}) |

[Components]({{< relref "/docs/components" >}}) · [Architecture]({{< relref "/docs/architecture" >}}) · [API and contract]({{< relref "/docs/reference" >}}) · [Helm upgrades]({{< relref "/docs/operations/helm-lifecycle" >}})

The [Backstage plugin](https://github.com/iacstack/backstage-plugin-iacstack) and [MCP server](https://github.com/iacstack/iacstack-mcp) are separate projects. Check each project's compatible versions and permissions before connecting it to a cluster.
