---
title: Create your own workflow
description: Build an Argo WorkflowTemplate with plan, approval, and apply.
weight: 65
---

You'll build a workflow with three phases: **Plan → Approval → Apply**. **Argo** executes the graph, **IaC Stack** sends intent and tracks the contract and authorization, and the **runner** implements each step.

## 1. Build the WorkflowTemplate

To follow this example, use a Kind cluster with Argo Workflows and IaC Stack installed ([installation guide]({{< relref "/docs/getting-started/quickstart" >}})). The [direct Quickstart template](https://github.com/iacstack/iac-stack-controller/blob/v0.2.0/website/static/examples/quickstart/workflow.yaml) shows the basic structure. Download the manual example into a directory in your own repository:

```bash
mkdir -p my-workflows
BASE=https://iacstack.io/examples/workflow-authoring
for file in workflow.yaml claim-rbac.yaml kustomization.yaml alias.yaml stack.yaml; do
  curl -fSL "$BASE/$file" -o "my-workflows/$file" || exit 1
done
```

Open [workflow.yaml]({{< site-asset "examples/workflow-authoring/workflow.yaml" >}}). In the header, `apiVersion` and `kind` identify an Argo WorkflowTemplate; `metadata` names it and sets its namespace. In `spec`, find:

```yaml
spec:
  entrypoint: main
  serviceAccountName: iacstack-quickstart
  arguments:
    parameters:
      - name: intent
  templates:
    - name: main
      steps: # the example defines the graph here
```

`entrypoint: main` tells Argo to start with the local template named `main`, which contains the graph. **It isn't a parameter** or the Git branch name: rename the local template if you also update the entrypoint. `arguments` declares inputs, and `serviceAccountName` is the Pods' identity. Each template's `container.image`, `command`, `args`, and `env` select and invoke a runner.

The helper step `prepare` reads the `main` branch **once per execution**, records its SHA, and saves only the scripts directory on the Workflow's private volume. Plan and Apply check the digest and use that same copy even if `main` moves during review. A new execution picks up the new revision; a commit does not itself start the workflow. IaC Stack's public URL is **illustrative and may change without notice**. Copy the scripts into your organization's repository and set `scripts-repository` and `scripts-path` in your template. Use a protected, reviewed `main`. For the lab, the public reference lets you repeat the example without credentials.

Plan resolves the module and saves the plan; it returns `NoChanges` when there is nothing to do. For a change, Argo pauses at `approval`; only `Approve` leads to technical authorization and applying the saved plan. You can change the steps, conditions, runner, environment, and artifacts, use steps or a DAG, or keep scripts in the image, a ConfigMap, or a volume. None of those choices is imposed by the controller. See Argo's [WorkflowTemplate guide](https://argo-workflows.readthedocs.io/en/release-3.7/workflow-templates/), [field reference](https://argo-workflows.readthedocs.io/en/release-3.7/fields/), and [Suspend approval](https://argo-workflows.readthedocs.io/en/release-3.7/intermediate-inputs/).

```bash
kubectl apply -k my-workflows
```

{{< workflow-authoring-yaml "Full WorkflowTemplate YAML (including outputs)" >}}

## 2. Keep the contract and register the alias

| Field | Who uses it |
|---|---|
| `intent` | The controller sends the stack's operation, source, and inputs to the workflow. |
| `resolved-source` | If intent requests `infra/s3` on `main`, the runner returns the module's actual commit and the state binding used for the plan. It isn't the scripts SHA. |
| `execution-state` | Progress reported by the workflow, such as waiting for approval. It is neither Terraform state nor the final result. |
| `execution-result` | The workflow returns a result such as `Verified`, `NoChanges`, or `Blocked`. |
| `authorization-request` | With `contract.authorization: true`, the workflow requests authorization for the reviewed plan and the runner claims the grant before applying. Approval decides **whether** to apply; the grant confirms **which attempt** may still apply. |

Argo reads the files named in `outputs.parameters.valueFrom.path` and publishes those with `globalName` on the Workflow. Argo names are configurable; contract keys and payload format are not. For example, set `output.resolvedSource: source-info` in the alias and `globalName: source-info` in Argo. `output.result` maps the output name, not values such as `Verified`. If a trusted integration disables authorization, omit only the authorization request and the grant claim. See the [full execution contract]({{< relref "/docs/reference/execution-contract" >}}).

To register the alias, update the controller's startup configuration. Once active runs have finished, copy the current configuration:

```bash
NS=platform-system
DEPLOY=iacstack-controller
PREVIOUS_CM="$(kubectl -n "$NS" get deploy "$DEPLOY" \
  -o jsonpath='{.spec.template.spec.volumes[?(@.name=="controller-config")].configMap.name}')"
kubectl -n "$NS" get cm "$PREVIOUS_CM" \
  -o jsonpath='{.data.controller-config\.yaml}' > my-workflows/controller-config.yaml
```

Insert the item from `my-workflows/alias.yaml` **under `workflows:`**, preserving the default and existing aliases. As a convention, give the alias and the `WorkflowTemplate` the same name. Mount a separate ConfigMap for the registry instead of editing the Helm-generated one:

```bash
REGISTRY_CM=iacstack-workflow-registry
kubectl -n "$NS" create configmap "$REGISTRY_CM" \
  --from-file=controller-config.yaml=my-workflows/controller-config.yaml \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$NS" patch deploy "$DEPLOY" --type=strategic \
  -p "{\"spec\":{\"template\":{\"spec\":{\"volumes\":[{\"name\":\"controller-config\",\"configMap\":{\"name\":\"$REGISTRY_CM\"}}]}}}}"
kubectl -n "$NS" rollout status "deployment/$DEPLOY" --timeout=120s
```

In GitOps, keep the ConfigMap and volume patch together. Later content edits under the same name require a rollout if your composition doesn't trigger one. To roll back the patch in the lab, use `$PREVIOUS_CM` as the ConfigMap name.

**RBAC:** the runner reuses the Quickstart ServiceAccount: `workflowtaskresults` in Argo, and ConfigMaps, Secrets, and Leases for the target and state in the lab namespace. `claim-rbac.yaml` adds `get` on the stack and `patch` on its status **only for `compose-my-manual`**, so it can claim the grant. The controller and reviewer have separate identities; do not give the runner the right to approve its own workflow.

## 3. Submit, approve, and verify

The [stack.yaml]({{< site-asset "examples/workflow-authoring/stack.yaml" >}}) points `sourceRef` at the module, passes `inputs.message`, and selects the alias with `workflowRef.name`.

```bash
kubectl apply -f my-workflows/stack.yaml
kubectl -n platform-system get iacstack compose-my-manual
```

Once the status lists the Workflow name, open it in Argo and inspect the plan. This lab's logs contain test data; use private evidence for real changes.

```bash
WF="$(kubectl -n platform-system get iacstack compose-my-manual \
  -o jsonpath='{.status.execution.workflow}')"
argo -n argo-workflows get "$WF"
argo -n argo-workflows logs "$WF"
```

On the suspended `approval` node, supply `Approve` and resume that node. `Reject` blocks the change. The stack finishes `Ready` with reason `Verified`. In Argo, inspect both the workflow output and the scripts SHA:

```bash
kubectl -n argo-workflows get workflow "$WF" -o jsonpath='{.status.outputs.parameters}'
kubectl -n iacstack-quickstart get configmap compose-my-manual -o jsonpath='{.data.message}'
```

The ConfigMap should contain `Hello from my approved workflow`.
