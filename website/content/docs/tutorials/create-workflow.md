---
title: Create your own workflow
description: Build an Argo WorkflowTemplate with plan, approval, and apply.
weight: 65
---

You'll build a workflow with three phases: **Plan → Approval → Apply**. **Argo** executes the graph, **IaC Stack** sends intent and tracks the contract and authorization, and the **runner** implements each step.

## 1. Build the WorkflowTemplate

To follow this example, use a Kind cluster with Argo Workflows and IaC Stack installed ([installation guide]({{< relref "/docs/getting-started/quickstart" >}})). The [direct Quickstart template](https://github.com/iacstack/iac-stack-controller/blob/main/website/static/examples/quickstart/workflow.yaml) shows the basic structure. Download the manual example into a directory in your own repository:

```bash
mkdir -p my-workflows
BASE=https://raw.githubusercontent.com/iacstack/iac-stack-controller/main/website/static/examples/workflow-authoring
for file in workflow.yaml claim-rbac.yaml kustomization.yaml alias.yaml stack.yaml; do
  curl -fSL "$BASE/$file" -o "my-workflows/$file" || exit 1
done
```

Open [workflow.yaml]({{< site-asset "examples/workflow-authoring/workflow.yaml" >}}). `apiVersion` and `kind` select the Argo API; `metadata` names the WorkflowTemplate and sets its namespace. In `spec`, `entrypoint: main` points to the local `main` template, which contains the graph. It is neither a parameter nor the Git branch. In `steps`, groups run in order, and steps in one group can run in parallel. `arguments` declares inputs; `serviceAccountName` gives the Pods an identity. Each `container` selects its image and command and passes data through `args` and `env`. `securityContext` keeps Pods non-root and sets a shared group for writing to the volume.

{{< workflow-authoring-yaml "Full WorkflowTemplate YAML (including outputs)" >}}

### Follow the execution in the YAML

| Argo step | What it does and why |
|---|---|
| `prepare` | Reads the **scripts** `main` once per run, records its SHA in `scripts-revision`, and saves a tar on the private `workspace` PVC. The shell helper checks `scripts-digest` before extracting and running each step's script; Apply does not fetch Git again. |
| `validate` | Reads intent, checks out the exact **IaC module** commit, and validates formatting and configuration without opening the backend. This separates source validation from access to state. |
| `plan` | Opens the stack backend, publishes `resolved-source` (**contract**), and saves the binary plan on the PVC. It passes the plan's identity, `plan-id`, to later steps. It exports `plan-exit`: `0` goes to `no-changes`, which calls `report-result` with `NoChanges`; `2` calls `review`. Other exit codes fail rather than reaching approval. |
| `review` → `mark-waiting` → `approval` | `mark-waiting` publishes `execution-state` (**optional progress**) so the controller can show that it is waiting. `approval` suspends in Argo for the reviewer's decision. Rejection or timeout follows `rejected`, which calls `report-result` with `Blocked` without running Apply. |
| `authorize` → `apply` | Only `Approve` reaches this path. `authorize` emits an `authorization-request` (**required with authorization**) for the reviewed `plan-id`. `apply` checks the revision and plan identity, claims the grant, applies the saved plan, and runs another plan to check that no changes remain. Successful verification emits the `execution-result` (**contract**) with `Verified`. |

The PVC carries **scripts and plan**, not persistent state: in this lab state lives in the Kubernetes backend, and Argo deletes the PVC on Workflow completion. Review uses the test logs; this example does not publish review artifacts. In another environment, you can publish private review evidence without exposing state or the binary plan in parameters.

The graph and runner are yours to design; preserve the contract below. The public scripts URL is illustrative and can change without notice: point `scripts-repository` and `scripts-path` at your organization's repository with a protected, reviewed `main`. The next run reads the new revision; a commit does not itself start the stack. See [WorkflowTemplate](https://argo-workflows.readthedocs.io/en/release-3.7/workflow-templates/), [Argo field reference](https://argo-workflows.readthedocs.io/en/release-3.7/fields/), and [Suspend](https://argo-workflows.readthedocs.io/en/release-3.7/intermediate-inputs/).

```bash
kubectl apply -k my-workflows
```

## 2. Keep the contract and register the alias

**The minimum:** accept intent and report the resolved source and result. If the alias requires authorization, request and claim the grant for the correct plan before applying. The controller does not require the example's step layout.

| Field | Who uses it |
|---|---|
| `intent` | The controller sends the stack's operation, source, and inputs to the workflow. |
| `resolved-source` | If intent requests `infra/s3` on `main`, the runner returns the module's actual commit and the state binding used for the plan. It isn't the scripts SHA. |
| `execution-state` | Optional progress reported by the workflow, such as waiting for approval. It is neither Terraform state nor the final result. |
| `execution-result` | The workflow returns a result such as `Verified`, `NoChanges`, or `Blocked`. |
| `authorization-request` | With `contract.authorization: true`, the workflow requests authorization for the reviewed plan and the runner claims the grant before applying. Approval decides **whether** to apply; the grant confirms **which attempt** may still apply. |

Argo reads the files named in `outputs.parameters.valueFrom.path` and publishes those with `globalName` on the Workflow. Argo names are configurable; contract keys and payload format are not. For example, set `output.resolvedSource: source-info` in the alias and `globalName: source-info` in Argo. `output.result` maps the output name, not values such as `Verified`. If a trusted integration disables authorization, omit the request, `output.authorization` mapping, and grant claim. Keep the three minimum signals. See the [full execution contract]({{< relref "/docs/reference/execution-contract" >}}).

The sample runner includes the [`iacstack` execution CLI]({{< relref "/docs/reference/execution-cli" >}}). The scripts use it to format contract responses. For example, `report-result` calls `iacstack result --outcome NoChanges --reason NoChanges`: the CLI writes `/tmp/execution-result`, and Argo publishes it for the controller to read.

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
