---
title: Workflow tutorials
description: Explore five pipelines, from direct apply to policy, security, and cost review.
weight: 40
---

The five example workflows use the same controller and Kubernetes API. Select the configured alias through `spec.workflowRef.name`.

- [Direct apply]({{< relref "/docs/tutorials/direct-apply" >}})
- [Manual approval]({{< relref "/docs/tutorials/manual-approval" >}})
- [OPA governance]({{< relref "/docs/tutorials/opa-governance" >}})
- [Checkov security review]({{< relref "/docs/tutorials/checkov-security-review" >}})
- [Infracost review]({{< relref "/docs/tutorials/infracost-review" >}})

Start with the direct apply tutorial in Kind. Manual approval and OPA use the Kind test suite environment, which includes the lab policies and approval gates. The Checkov and Infracost tutorials include plan-only exercises and reusable Argo analysis templates.

[Bring your own workflow]({{< relref "/docs/tutorials/bring-your-own" >}})

## Build your own integration

- [Create your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}) — register a new alias and run a second stack.
- [Build a custom runner image]({{< relref "/docs/tutorials/custom-runner" >}}) — add tools or bring your own base image.
- [Execution CLI reference]({{< relref "/docs/reference/execution-cli" >}}) — commands, transport and authorization.
