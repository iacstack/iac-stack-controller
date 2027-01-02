---
title: Documentation
type: docs
weight: 1
---

[Components]({{< relref "/docs/components" >}}) · [Compare controllers]({{< relref "/docs/concepts/choosing-a-controller" >}}) · [Quickstart Kind · Composition]({{< relref "/docs/getting-started/composition-kind" >}})

IaC Stack is a control plane for infrastructure as code on Kubernetes. Connect an existing workflow to the execution contract, then follow each change from the initial request to the verified result.

## Run your first stack

**[Deploy an NGINX page with Terraform on Kind]({{< relref "/docs/getting-started/quickstart" >}}).** Review the plan, approve it with the CLI and open the page in your browser. Then scale from two replicas to five and approve the drift correction through Argo Workflows.

[Prefer Tekton, an existing cluster or EKS? Compare the quickstarts.]({{< relref "/docs/getting-started" >}})

## Create two Stacks with one request

**[Your first Composition on Kind]({{< relref "/docs/getting-started/composition-kind" >}}).** The platform defines an offering with HTTP Echo and NGINX. Submit one request and follow both Stacks. Scale NGINX from two replicas to five, then verify the correction without rerunning Echo.

[Read v0.9.2 status]({{< relref "/docs/reference/operator-cli#operational-status" >}}) · [Trace an output change]({{< relref "/docs/platform-090/impact" >}}) · [Upgrade from 0.9.0]({{< relref "/docs/operations/helm-lifecycle#upgrade-092" >}})

## Use automation you already have

- [Generate and validate a workflow locally]({{< relref "/docs/getting-started/generate" >}}) for Argo Workflows or Tekton Pipelines.
- Connect [a Terraform or OpenTofu module]({{< relref "/docs/tutorials/bring-your-own" >}}), [an Ansible playbook]({{< relref "/docs/tutorials/ansible" >}}) or [a shell script]({{< relref "/docs/tutorials/day2-scripts" >}}).
- [Evaluate adoption]({{< relref "/docs/tutorials/evaluating-adoption" >}}) and [compare eight reference architectures]({{< relref "/docs/reference-architectures" >}}).

## Add the controls your team needs

| Question | Guide |
| --- | --- |
| Which step failed or needs approval? | [Status, steps and logs]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) · [Operator CLI]({{< relref "/docs/reference/operator-cli" >}}) |
| What changed outside the workflow? | [Try drift in Kind]({{< relref "/docs/getting-started/quickstart" >}}#verified) · [Fleet dashboard]({{< relref "/docs/tutorials/fleet-dashboard" >}}) |
| When can a periodic repair start? | [Cron, intervals and remediation windows]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) |
| Can I request one operation? | [RunRequest]({{< relref "/docs/reference/run-requests" >}}) · [Hands-on example]({{< relref "/docs/tutorials/manual-run-request" >}}) |
| How can a team request its own environment? | [Self-service with Backstage]({{< relref "/docs/reference-architectures/patterns/self-service" >}}) · [Lab · Backstage]({{< relref "/docs/labs/backstage" >}}) |

[Architecture]({{< relref "/docs/architecture" >}}) · [API and contract]({{< relref "/docs/reference" >}}) · [Helm upgrades]({{< relref "/docs/operations/helm-lifecycle" >}})

The [Backstage plugin](https://github.com/iacstack/backstage-plugin-iacstack) and [MCP server](https://github.com/iacstack/iacstack-mcp) are separate projects. Check each project's compatible versions and permissions before connecting it to a cluster.
