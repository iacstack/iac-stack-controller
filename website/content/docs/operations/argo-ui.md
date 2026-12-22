---
title: Argo Workflows UI
description: Open the Argo UI and find the logs, parameters, and artifacts for an execution.
weight: 10
---

The Argo UI shows the steps of the execution associated with your `IaCStack`. Use the name in `status.execution.workflow` and the integration namespace to open the correct attempt. The [troubleshooting guide]({{< relref "/docs/operations/troubleshooting" >}}) shows how to retrieve those values with `kubectl`.

## 1. Open the UI locally

If your environment provides an Argo Workflows URL, use the access configured by your team. In the lab, check that Argo Server is running and forward the Service port to your machine.

```bash
WORKFLOW_NS=argo-workflows
kubectl -n "$WORKFLOW_NS" rollout status deployment/argo-workflows-server --timeout=120s
kubectl -n "$WORKFLOW_NS" port-forward svc/argo-workflows-server 2746:2746
```

Open [http://localhost:2746](http://localhost:2746) with the defaults of Helm chart `2.0.20` used in [Get started]({{< relref "/docs/getting-started" >}}). With `server.secure: true`, as in the [Kind lab]({{< relref "/docs/operations/kind-test-suite" >}}), open [https://localhost:2746](https://localhost:2746). The local certificate may be self-signed.

To set the configuration explicitly when installing Argo for the lab, save the snippet below as `argo-ui-values.yaml` and add `--values argo-ui-values.yaml` to the Get started Helm command. For an existing installation, apply any required changes through the values your team manages.

```yaml
server:
  enabled: true
  serviceType: ClusterIP
  secure: true
  authModes:
    - client
```

[Argo Workflows 2.0.20 chart values](https://github.com/argoproj/argo-helm/blob/argo-workflows-2.0.20/charts/argo-workflows/values.yaml)

## 2. Sign in and select the Workflow

In `client` mode, sign in with a Kubernetes token for a read-only identity. If the lab has no viewer identity yet, the cluster operator can create this ServiceAccount and RoleBinding in the workflow namespace.

```bash
kubectl -n "$WORKFLOW_NS" apply -f - <<'YAML'
apiVersion: v1
kind: ServiceAccount
metadata:
  name: argo-workflow-viewer
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: argo-workflow-viewer
rules:
  - apiGroups: ["argoproj.io"]
    resources: ["workflows"]
    verbs: ["get", "list", "watch"]
  - apiGroups: [""]
    resources: ["pods"]
    verbs: ["get", "list", "watch"]
  - apiGroups: [""]
    resources: ["pods/log"]
    verbs: ["get"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: argo-workflow-viewer
subjects:
  - kind: ServiceAccount
    name: argo-workflow-viewer
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: argo-workflow-viewer
YAML
```

Use an identity allowed to issue tokens for the viewer ServiceAccount to request a short-lived token.

```bash
kubectl -n "$WORKFLOW_NS" create token argo-workflow-viewer --duration=15m
```

Paste `Bearer ` followed by the token into the login screen. To inspect runs, the identity needs read access to `workflows.argoproj.io`, Pods, and `pods/log` in the execution namespace. If the UI denies access, check the namespace, identity, and RBAC. In shared environments, use the team's authentication setup, such as SSO with RBAC. [Argo Server authentication modes](https://argo-workflows.readthedocs.io/en/latest/argo-server-auth-mode/)

In **Workflows**, select the namespace and find the name recorded on the stack. Open the workflow and select a step in the graph.

| Where to look | What to expect |
| --- | --- |
| Execution graph | Completed, failed, skipped, or waiting nodes. A `Suspend` node can represent a manual approval. |
| Node details | Messages, input and output parameters, and references to artifacts published by the step. |
| Node logs | Container output for the step. In the direct quickstart, open the executor node for validate, plan, and apply output. |
| Governed lab plan node | The `plan-summary` parameter and `plan-review` artifact. Review the plan for the same attempt before making the approval decision. |

## 3. Publish what operators need to see

Argo reads logs from the Pod's stdout and stderr. To display a structured summary or make a file available, the pipeline must write that data and the `WorkflowTemplate` must declare it as an output.

| Output | How the pipeline publishes it |
| --- | --- |
| Short summary | Writes a file and references it in `outputs.parameters[].valueFrom.path`. Use `globalName` when the summary should also appear in the Workflow's `status.outputs.parameters`, as with `plan-summary`. |
| Detailed report | Writes the file and declares it in `outputs.artifacts`. Configure an artifact repository and give Argo the access required to write and serve the file. The governed lab uses this for `plan-review`. |
| Controller result | Publishes the global parameters defined by the integration's [execution contract]({{< relref "/docs/reference/execution-contract" >}}). The direct quickstart publishes `execution-binding` and `execution-result`. |

This fragment shows how the plan node declares its outputs. Match the paths to the files the runner writes.

```yaml
outputs:
  parameters:
    - name: plan-summary
      globalName: plan-summary
      valueFrom:
        path: /tmp/plan-summary
  artifacts:
    - name: plan-review
      path: /state/{{workflow.name}}/plan-review.txt
```

Keep full plans and reports containing sensitive data in storage with restricted access and defined retention. To read logs after Pods are deleted, configure centralized logging or Argo log archiving with an artifact repository. The Workflow Archive retains workflow status. [Artifacts](https://argo-workflows.readthedocs.io/en/latest/configure-artifact-repository/) · [Workflow Archive](https://argo-workflows.readthedocs.io/en/latest/workflow-archive/) · [Log archiving](https://argo-workflows.readthedocs.io/en/latest/configure-archive-logs/)

[Manual approval tutorial]({{< relref "/docs/eks-labs/manual-approval" >}}) · [Observability]({{< relref "/docs/operations/observability" >}})
