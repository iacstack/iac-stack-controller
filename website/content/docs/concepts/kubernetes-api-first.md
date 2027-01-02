---
title: Why Kubernetes for infrastructure as code?
linkTitle: Why Kubernetes?
description: Compare a CI job with a persistent IaCStack and see what your team still operates.
weight: 10
---

Suppose a pipeline applied a Terraform change last Friday. Today someone edits an EC2 tag in the AWS console. The last job still shows success, and Argo CD may still show the manifest as synced. How does the on-call engineer find the difference?

With an `IaCStack`, the team can look up the same resource before, during and after each run. Kubernetes stores the request in `spec` and the latest observation in `status`. The controller runs in the cluster. The target can be an external resource such as an EC2 instance or an S3 bucket.

## What changes if we already use CI?

| Question | A typical one-off job | With IaC Stack |
| --- | --- | --- |
| What did the team request? | Find the revision and parameters of the relevant run. | Read the source, inputs and workflow on the Stack. |
| How do we notice a later change? | Schedule a comparison and publish its result in CI. | Set an interval or cron schedule on a Stack in `Continuous` mode. A compatible workflow compares the target and reports drift. |
| Who can act? | Set permissions for the pipeline and its environments. | Use Kubernetes RBAC and admission policies for requests. The selected workflow governs changes. |
| Where did it stop? | Find the run and inspect its logs. | Read the Stack’s status and next action, then follow its reference to the workflow and logs. |

A CI system can implement these controls too. The advantage for a platform team is that `kubectl`, GitOps and a self-service portal can all use the same API across different workflows. Keep pull request tests in CI. [Evaluate the operating costs]({{< relref "/docs/tutorials/evaluating-adoption" >}}) before adding a controller and a workflow engine.

## Read a Stack

This example requests three instances and a check 24 hours after the last run finishes. Register the workflow alias and supply a real repository, revision and inputs before trying it.

```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStack
metadata:
  name: app-compute
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/your-org/infrastructure.git
    path: stacks/compute
    version: v1.0.0
  workflowRef:
    name: governed
  inputs:
    instance_count: "3"
  reconciliation:
    driftCheckInterval: 24h
  lifecycle:
    deletionPolicy: Retain
```

The interval schedules a check. The [workflow and its policy]({{< relref "/docs/operations/orchestration" >}}) determine whether to report drift, ask for approval or repair the tag. Check the latest observation before acting. With `Retain`, deleting the Stack leaves the infrastructure in place.

## What stays with the team?

Operate Argo Workflows or Tekton Pipelines and adapt the steps to the [execution contract]({{< relref "/docs/tutorials/bring-your-own" >}}). The runner needs its own provider credentials. Terraform or OpenTofu still uses its backend for state and locking. The controller coordinates one active attempt per Stack. Keep a single writer per state key even across different Stacks.

[Platform engineering]({{< relref "/docs/concepts/platform-engineering" >}}) · [Follow a run]({{< relref "/docs/how-it-works" >}}) · [Try it on Kind]({{< relref "/docs/getting-started/quickstart" >}})
