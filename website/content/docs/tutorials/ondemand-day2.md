---
title: Run a Day-2 operation on demand
linkTitle: OnDemand Day 2
description: Register once, request an operation and verify a real local effect.
weight: 63
---

**Historical lab.** Keep the pinned versions together. For a new installation use the [Quickstart]({{< relref "/docs/getting-started" >}}).

**v0.8.5** Use the matching controller, runner CLI and kubectl plugin.

Already using IaC Stack and Argo? Register a workflow once, then request **install** or **verify** without editing the stack. Here, `instance_id` selects one of two enrolled local ConfigMaps. Install marks its agent installed; verify only checks it. This learning recipe uses no AWS or Policy Gate.

{{< day2-flow >}}

There are three objects: **WorkflowTemplate → alias → IaCStack**. OnDemand waits for your request; creating or editing the definition does not run it. Continuous remains the default for other stacks.

Download [workflow.yaml]({{< site-asset "examples/day2-ondemand/workflow.yaml" >}}), [controller-values.yaml]({{< site-asset "examples/day2-ondemand/controller-values.yaml" >}}) and [stack.yaml]({{< site-asset "examples/day2-ondemand/stack.yaml" >}}). Commands assume the runner and permissions are ready; otherwise open the [optional setup]({{< relref "/docs/tutorials/ondemand-day2-setup" >}}).

[Beta manifests for 0.9.2]({{< relref "/docs/reference/iacstack-api#beta" >}}). This 0.8.5 walkthrough uses alpha.

## 1. Workflow: prepare → authorize → apply → verify

The execution order is visible in the same YAML you install:

{{< day2-flow-source >}}

| Step | Responsibility |
| --- | --- |
| prepare | Validate inputs and target enrollment; save the action context. |
| authorize | Request technical authorization for that saved action. |
| apply | Recheck the target, obtain the matching claim, then change it. |
| verify | Read the actual effect and publish Verified or NoChanges. |

A read-only/no-op request skips authorize and apply. Invalid input, an unenrolled target or verify-before-install stops before mutation.

{{< day2-file "workflow.yaml" >}}

Choose your trusted Day-2 runner and substitute only that value:

```bash
set -euo pipefail
RUNNER_IMAGE=YOUR_TRUSTED_DAY2_RUNNER_IMAGE
[[ "$RUNNER_IMAGE" =~ ^[A-Za-z0-9][A-Za-z0-9._/@:-]+$ ]]
sed "s|REPLACE_WITH_RUNNER_IMAGE|$RUNNER_IMAGE|g" workflow.yaml > workflow-installed.yaml
kubectl apply -f workflow-installed.yaml
```

## 2. Alias: register the contract roles

Add this entry to your existing **workflows** list and apply your usual Helm configuration. Preserve other aliases and global values.

{{< day2-file "controller-values.yaml" "open" >}}

The mapping matches the YAML's global outputs. This recipe uses technical authorization and has no human approval pause. A request is not business approval. If review is required, add the [managed approval pattern](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md) before authorization.

## 3. Stack: register once, request separately

{{< day2-file "stack.yaml" "open" >}}

```bash
kubectl apply -f stack.yaml
kubectl iacstack status local-day2 -n day2-operations
```

**Result: Idle.** No operation has run. The local `sourceRef` names this recipe; the workflow validates it without claiming to fetch Git.

## Install, then verify

```bash
kubectl iacstack run local-day2 --name install-a -n day2-operations \
  --input instance_id=local-a --input operation=install
kubectl iacstack request install-a -n day2-operations
kubectl -n day2-operations wait iacstackrunrequest/install-a \
  --for=jsonpath='{.status.phase}'=Succeeded --timeout=180s
kubectl -n day2-targets get configmap local-a -o jsonpath='{.data.agent}{"\n"}'
```

**Result: installed.** The workflow obtained authorization and a claim, changed the ConfigMap and checked the effect. Submission itself means neither acceptance nor success. If the wait fails, inspect that named request before retrying.

A fresh request without overrides uses the base inputs: local-a / verify.

```bash
kubectl iacstack run local-day2 --name verify-a -n day2-operations
kubectl -n day2-operations wait iacstackrunrequest/verify-a \
  --for=jsonpath='{.status.phase}'=Succeeded --timeout=180s
kubectl iacstack request verify-a -n day2-operations -o json
kubectl iacstack requests -n day2-operations --stack local-day2
```

**Result: NoChanges, without mutation.** Installing again is also a no-op. Another instance needs another request: `--name install-b --input instance_id=local-b --input operation=install`. Earlier overrides never become defaults.

An unlisted operation such as `--input operation=remove` is Rejected before a Workflow is created. The spec and target remain unchanged. Reusing a request name with different inputs or preconditions is Conflict; it does not replace the first request.

Success belongs to that operation, not whole-stack convergence. When adapting it, see the [API/retention contract](https://github.com/iacstack/iac-stack-controller/blob/main/docs/run-request-api.md) or [Keeping your workflows secure]({{< relref "/docs/tutorials/secure-workflows" >}}). Runner, namespaces, permissions and cleanup stay in the [optional setup]({{< relref "/docs/tutorials/ondemand-day2-setup" >}}).
