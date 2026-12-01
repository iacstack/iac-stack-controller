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

Start with direct apply in Kind, then reuse that environment for manual approval. The OPA scenario creates its own Kind cluster. The Checkov and Infracost tutorials include plan-only exercises and reusable Argo analysis templates.

[Bring your own workflow]({{< relref "/docs/tutorials/bring-your-own" >}})
