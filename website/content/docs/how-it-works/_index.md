---
title: How it works
description: Follow an IaCStack from declaration to execution in Argo and its next reconciliation.
weight: 22
toc_hide: true
hide_summary: true
---

An `IaCStack` is a Kubernetes API resource that describes infrastructure intent. The controller watches the declaration, determines when an execution can start, and tracks its result. Argo Workflows runs the selected pipeline.


{{< execution-flow >}}

A **WorkflowTemplate** is the reusable recipe. A **Workflow** is one run of that recipe in Argo. The pipeline is the recipe’s sequence of stages and the scripts and tools you choose. Add security checks, use your own runner image, or run without a pause.

**When there is manual approval:** Plan saves the plan and Argo pauses. The workflow reports that it is waiting, and the controller updates the status. A person reviews and decides in Argo. Reject skips Apply. If they approve and the alias requires technical authorization, the pipeline requests it from the controller, which checks that this is still the current attempt. Before applying, the runner checks the saved plan and claims authorization. The reviewer accepts the change; the controller checks the attempt.

[Find the corresponding EKS lab files]({{< relref "/docs/eks-labs" >}}) · [Create or adapt a workflow]({{< relref "/docs/tutorials/create-workflow" >}}) · [Argo WorkflowTemplates documentation](https://argo-workflows.readthedocs.io/en/latest/workflow-templates/)

## 1. Declare the stack

This is the manifest used in [Get started]({{< relref "/docs/getting-started" >}}). It creates a ConfigMap with a small OpenTofu module.

```yaml
{{< quickstart-stack >}}
```

- **`sourceRef`** identifies the module and revision. In this lab, the workflow resolves `main` to a specific commit before execution.
- **`workflowRef.name`** selects an alias registered by the operator. Here, `direct` points to the direct-apply WorkflowTemplate.
- **`inputs`** supplies the values the workflow passes to the module. In this case, `message` becomes the ConfigMap content.
- **`lifecycle.deletionPolicy`** determines what happens when deleting the stack. `Retain` preserves the managed resource. `Destroy` requests a teardown execution.

The same manifest can be applied with `kubectl` or delivered through GitOps. [API reference]({{< relref "/docs/reference/iacstack-api" >}})

## 2. From declaration to workflow

When intent changes, the controller checks the alias, dependencies and suspension. When the stack is eligible, it submits the intent to the registered workflow in Argo. The workflow uses a ServiceAccount with access to the target and state backend.

In the direct example, the runner resolves the commit, validates the module, plans and applies if there are changes. A governed workflow can also run OPA and request human approval. When the authorization contract is enabled, the workflow requests a controller grant for the current attempt and records its claim before apply. Authorization and human approval are distinct steps.

[Configure workflows in Argo]({{< relref "/docs/how-it-works/argo-workflows" >}})

## 3. Follow the result

Start with the Kubernetes status. The `status.execution.workflow` field identifies the execution in Argo.

```bash
kubectl -n platform-system describe iacstack hello-stack
kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.workflow}'
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=hello-stack
```

A `Ready` result indicates a completed execution for that intent. Its reason distinguishes `Verified`, when the workflow applied and verified a change, from `NoChanges`, when the plan confirmed the existing state. If the workflow is suspended for approval, open that node in Argo to review the plan. If an attempt fails or is blocked, compare the stack condition with the workflow result and logs.

## 4. Reconcile after the first execution

In the lab, changing `spec.inputs.message` starts a new attempt and updates the ConfigMap. In a governed environment, a stack can also depend on another stack, schedule drift checks, and choose its deletion policy. For example, with a registered `governed` alias:

```yaml
spec:
  workflowRef:
    name: governed
  dependsOn:
    - name: network
  reconciliation:
    driftCheckInterval: 24h
  lifecycle:
    deletionPolicy: Retain
```

This snippet is part of a stack. The workflow implements the check and reports the result to the controller. The interval schedules the attempt. The workflow policy determines whether detected drift needs review or can be corrected automatically. Try drift without AWS in the [Kind labs]({{< relref "/docs/kind-labs" >}}). To see governance for AWS resources, follow the [OPA lab on EKS]({{< relref "/docs/eks-labs/opa-governance" >}}).

[Architecture and responsibilities]({{< relref "/docs/architecture" >}}) · [Operations]({{< relref "/docs/operations" >}})
