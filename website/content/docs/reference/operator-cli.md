---
title: Operator CLI
description: Inspect stacks, review plans and retrieve logs with kubectl.
weight: 24
---

The operator CLI uses your authorized Kubernetes context. It is distinct from the [internal runner CLI]({{< relref "/docs/reference/execution-cli" >}}).

## Installation and prerequisites

On Linux or WSL x86-64, use Docker to [extract the CLI from the v0.6.0 runner]({{< relref "/docs/eks-labs" >}}#cli). Run only the plugin installation block. It uses no AWS credentials. The [source build]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) is an alternative. Keep both `kubectl-iacstack` and `iacstack` on `PATH`.

## Follow a stack

Replace the stack name and namespace with your environment's values.

```bash
kubectl iacstack --help
kubectl iacstack list -n platform-system
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
```

## Command reference

| Command | Purpose |
| --- | --- |
| list | List stacks; accepts -A, -l SELECTOR, --state STATE and -o json. |
| status STACK | Inspect status; accepts -o json. |
| steps STACK | List current execution nodes. |
| logs STACK | Retrieve logs using --step STEP or --node ID; optional --container NAME. |
| artifacts STACK | List outputs; select --step STEP or --node ID and --artifact NAME. |
| plan STACK | Retrieve the exact pending approval artifact. |
| approve STACK | Approve with --plan-id ID and required --field KEY=VALUE fields. |
| reject STACK | Reject with --plan-id ID and required fields. |

Use the exact name returned by steps. The default container is main. Logs select the current execution; retain previous workflow references for diagnosis.

## Approval and security

Approval requires a compatible managed gate, artifact access and appropriate permissions. Approval is distinct from the technical claim. Do not patch Argo status to approve. Artifact retrieval may require IACSTACK_ARGO_URL (trusted HTTPS) and IACSTACK_ARGO_TOKEN. See [approval]({{< relref "/docs/operations/approval" >}}) and [RBAC]({{< relref "/docs/operations/rbac-identity" >}}).

The syntax above matches the help observed in the v0.6.0 EKS lab; consult your installed version's help for additional commands.
