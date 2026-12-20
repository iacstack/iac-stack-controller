---
title: Create your own workflow
description: Create an Argo WorkflowTemplate with plan, approval, and apply, and connect it to an IaCStack.
weight: 65
---

You will create an Argo WorkflowTemplate with three phases: **Plan → Approval → Apply**. The workflow first prepares a plan and then waits for the reviewer's decision. If approved, it applies that same plan and verifies the result.

## 1. Separate the responsibilities

- **Argo Workflows** executes the graph. You define its steps, order, conditions, and approval pause in the WorkflowTemplate.
- **IaC Stack** receives intent, calls the associated workflow, and tracks the contract signals. When configured to do so, it grants technical authorization to the attempt still permitted to apply the reviewed change.
- **The runner** implements each step: it resolves the source, runs the engine, saves the plan, applies it, and reports the outcome. Here it runs OpenTofu on disposable Kind without cloud credentials.

## 2. Read the template from top to bottom

Start with the header. The full YAML comes from the manual reference template; these annotated fragments don't replace that file.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: WorkflowTemplate
metadata:
  name: my-manual
  namespace: argo-workflows
spec:
  entrypoint: pipeline
  serviceAccountName: iacstack-quickstart
  arguments:
    parameters:
      - name: intent
      - name: runner-image
        value: ghcr.io/iacstack/iacstack-runner-opentofu:v0.2.0
      - name: approval-mode
        value: native
```

- `apiVersion` and `kind` declare an **Argo WorkflowTemplate**, not an IaCStack. `metadata` names the reusable object and its namespace. That name does not have to match its alias.
- `spec.entrypoint: pipeline` points to the starting template in `spec.templates`. Its `steps` and `when` clauses set the order and conditions, not the controller. **Plan** validates the source, pins the revision, and saves a binary plan. An unchanged plan returns `NoChanges`. For a change, **Approval** pauses at the Argo `approval` node; rejection or timeout cannot reach apply. In **Apply**, the workflow requests technical authorization, verifies and claims the grant for that exact plan, applies the saved plan, and verifies the result. The three phases include explicit helper steps in the YAML.
- `spec.serviceAccountName` is the identity used by execution Pods. The platform manages the alias and binds the permitted identity; the stack author does not select a privileged ServiceAccount in the CR.
- `spec.arguments.parameters` declares workflow inputs. The controller supplies JSON in `intent`. The `runner-image`, `approval-mode`, and other example arguments are template choices, not mandatory contract fields.

Argo instantiates a `Workflow` from the `WorkflowTemplate` for each run. The outer `steps` list gives sequential groups; steps in the same inner list can run in parallel. Here, the plan must finish before review. The apply branch runs only when the `approval` node returns `Approve`. See [Argo's intermediate parameters guide](https://argo-workflows.readthedocs.io/en/release-3.7/intermediate-inputs/).

```yaml
# Fragment of the review template; see the full file for other branches.
steps:
  - - name: approval
      template: approval
  - - name: apply-approved
      template: apply-approved
      when: '{{steps.approval.outputs.parameters.approval}} == Approve'
```

This fragment of the `plan` template shows how a Pod runs a command and returns data:

```yaml
      container:
        image: '{{workflow.parameters.runner-image}}'
        command: [bash]
        args: [/lab/scripts/plan.sh]
        env:
          - name: INTENT
            value: '{{workflow.parameters.intent}}'
        envFrom:
          - configMapRef: {name: iacstack-compose-settings}
        volumeMounts:
          - {name: lab-scripts, mountPath: /lab/scripts, readOnly: true}
          - {name: workspace, mountPath: /workspace}
      outputs:
        parameters:
          - name: resolved-source
            globalName: resolved-source
            valueFrom: {path: /tmp/resolved-source}
```

`spec.volumes` (`lab-scripts`) reads the scripts ConfigMap. Kustomize packages the files under `scripts/` into it, and the Pod mounts a read-only copy at `/lab/scripts`. The ConfigMap built from `settings.env` gives `envFrom` the lab settings, such as the engine and backend. The `workspace` PVC, declared separately in the workflow, transports the checkout and saved plan between Pods. Use appropriate storage in your environment; do not put state, credentials, or whole plans into Argo parameters.

The `container` is your runner. `image` points at the reference runner, `command` and `args` select a script, and `env` maps Argo values to variables the script reads. You can supply your own runner, commands, and variables while keeping the contract. `outputs.parameters.valueFrom.path` reads a file from the Pod. The template publishes signals that the controller needs at Workflow scope using `globalName`; step-local outputs such as `plan-exit` and `plan-token` wire the example together.

This is **one** design, not an IaC Stack constraint. You can use `steps` or a DAG, add checks and policies, replace the runner image and scripts, and define your own parameters, environment variables, and artifacts. These are Argo choices; IaC Stack only needs the contract signals, including enforcement of technical authorization when enabled. Identity, permissions, and storage still follow platform rules. Explore Argo's [WorkflowTemplate guide](https://argo-workflows.readthedocs.io/en/release-3.7/workflow-templates/), [field reference](https://argo-workflows.readthedocs.io/en/release-3.7/fields/), and [DAG guide](https://argo-workflows.readthedocs.io/en/release-3.7/walk-through/dag/).

### Three ConfigMaps with different jobs

| ConfigMap | Who uses it and why |
|---|---|
| Registry (`controller-config.yaml`) | The **IaC Stack Controller** reads it at startup. It tells the controller **which** WorkflowTemplate to call for each alias. |
| Scripts (`iacstack-compose-scripts`) | **Argo** mounts scripts as files in the runner Pod. They tell the runner **how** to run the example. Neither the ConfigMap nor its script names is a contract requirement; you can bake the scripts into the runner image and remove the volume. |
| Settings (`iacstack-compose-settings`) | The Pod uses `envFrom` to read lab runtime settings such as engine and backend. It doesn't register aliases and isn't a place for credentials. |

### Which signals are part of the contract?

| Signal | Responsibility |
|---|---|
| `intent` | **Controller → workflow.** JSON containing the operation, desired source, inputs, and attempt identity. The reference runner parses it with `iacstack intent read`. |
| `resolved-source` | **Workflow → controller.** The actual source revision and target/state binding, emitted by `iacstack resolve`. This is a contract signal, not the plan command's return value. |
| `execution-result` | **Workflow → controller.** Functional result such as `Verified`, `NoChanges`, or `Blocked`, emitted by `iacstack result`. A zero Pod exit code alone doesn't replace it. |
| `authorization-request` | **Workflow → controller when authorization is enabled.** The token identifies the reviewed change. The controller grants only a valid attempt; the runner waits and claims the grant before applying. |
| `execution-state` and `approval-request` | Additional signals. The first exposes progress such as waiting for review. The second is for **IaC Stack-managed approval**; this guide's native Argo pause does not need that envelope. |

Keep `contract.authorization: true` in this guide. **Human approval** answers “is this change acceptable?”; **technical authorization** answers “may this attempt still perform this exact change?”. One does not replace the other. If a trusted integration uses `false`, remove the authorization request, the `output.authorization` mapping, and the runner's claim (also set `AUTHORIZATION_ENABLED` to false in this example). Keep `intent`, `resolved-source`, and `execution-result`. Disabling the technical grant does not require deleting human approval. See the [execution contract]({{< relref "/docs/reference/execution-contract" >}}).

## 3. Create the template in your repository

To start from a known example, compare the [direct Quickstart template](https://github.com/iacstack/iac-stack-controller/blob/v0.2.0/website/static/examples/quickstart/workflow.yaml) with the [complete manual template](https://github.com/iacstack/iac-stack-controller/blob/v0.2.0/examples/composable-pipeline/manual/workflow.yaml). Copy the manual example to a directory in your own repository. Its helper steps separate review and carry the saved plan between Pods.

Set up a disposable cluster using the [Kind Quickstart]({{< relref "/docs/getting-started/quickstart" >}}). At version selection, use `CHART_VERSION=0.2.0` and `APP_VERSION=v0.2.0` before installing. If your disposable cluster already runs a different version, prepare a new Kind cluster with these versions. Keep the controller in `platform-system`, Argo in `argo-workflows`, and the example target in `iacstack-quickstart`. You'll use Git, Python 3, `kubectl`, and the `argo` CLI. The commands below use `my-workflows/` as the destination.

The commands copy the template **with its supporting scripts and settings**. The `resources` list is reduced to the manual scenario and the claim RBAC is restricted to the new stack.

```bash
LAB_REF=v0.2.0
REF_DIR="$(mktemp -d)"
git clone --depth 1 --branch "$LAB_REF" https://github.com/iacstack/iac-stack-controller.git "$REF_DIR"
mkdir my-workflows
cp -R "$REF_DIR/examples/composable-pipeline/." my-workflows/
SOURCE_SHA="$(git -C "$REF_DIR" rev-parse HEAD)"

# Use only the manual WorkflowTemplate; leave the original examples untouched.
python3 - <<'PY'
from pathlib import Path
root = Path("my-workflows")
k = root / "kustomization.yaml"
yaml = k.read_text()
start, end = yaml.index("resources:\n"), yaml.index("configurations:\n")
k.write_text(yaml[:start] + "resources:\n- claim-rbac.yaml\n- manual/workflow.yaml\n" + yaml[end:])
workflow = root / "manual/workflow.yaml"
workflow.write_text(workflow.read_text()
    .replace("name: iacstack-compose-manual", "name: my-manual")
    .replace("iacstack-runner-opentofu:compose-dev", "ghcr.io/iacstack/iacstack-runner-opentofu:v0.2.0"))
rbac = root / "claim-rbac.yaml"
rbac.write_text(rbac.read_text().replace("iacstack-compose-claim", "my-manual-claim")
    .replace("  - compose-manual\n  - compose-opa\n  - compose-checkov\n  - compose-combined", "  - compose-my-manual"))
PY

kubectl kustomize my-workflows > /tmp/my-workflow-rendered.yaml
kubectl apply --dry-run=server -f /tmp/my-workflow-rendered.yaml
kubectl apply -f /tmp/my-workflow-rendered.yaml
kubectl -n argo-workflows get workflowtemplate my-manual
```

## 4. Register an alias without reinstalling the controller

**Updating the steps of an already registered template** is an Argo operation: publish the WorkflowTemplate YAML through the team's GitOps flow. No controller restart is needed if the alias and its binding stay the same. Keep the files and ConfigMaps in-flight runs still use. **Adding an alias** is a platform operation: v0.2.0 reads its registry on startup. There is no dynamic registry API or hot reload. Keep that data in the platform's deployment configuration, separate from the teams' YAML.

For this lab, a platform administrator copies the effective configuration into a **new platform-managed ConfigMap**. Don't edit the Helm-generated ConfigMap. Preserve `controller`, `defaultWorkflow`, and all existing entries:

```bash
NS=platform-system
DEPLOY=iacstack-controller
PREVIOUS_CM="$(kubectl -n "$NS" get deploy "$DEPLOY" \
  -o jsonpath='{.spec.template.spec.volumes[?(@.name=="controller-config")].configMap.name}')"
test -n "$PREVIOUS_CM"
kubectl -n "$NS" get cm "$PREVIOUS_CM" \
  -o jsonpath='{.data.controller-config\.yaml}' > my-workflows/controller-config.yaml
```

Add this item **inside the existing `workflows:` list**. For additional workflows, repeat the pattern with unique aliases. The default and old aliases remain available.

```yaml
- name: my-manual
  namespace: argo-workflows
  templateRef: {name: my-manual}
  serviceAccountName: iacstack-quickstart
  contract: {authorization: true}
  parameters:
    input: {intent: intent}
    output:
      resolvedSource: resolved-source
      result: execution-result
      state: execution-state
      authorization: authorization-request
```

On Kind, with existing attempts finished, mount the new ConfigMap. For an ongoing installation, declare the ConfigMap and volume patch in the same GitOps/Kustomize layer that manages the deployment, for example on top of rendered Helm manifests. The following is the manual lab variant; another reconciler or future Helm upgrade can reset the volume unless that composition is part of your source of truth.

```bash
REGISTRY_CM=iacstack-workflow-registry
kubectl -n "$NS" create configmap "$REGISTRY_CM" \
  --from-file=controller-config.yaml=my-workflows/controller-config.yaml \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$NS" patch deploy "$DEPLOY" --type=strategic \
  -p "{\"spec\":{\"template\":{\"spec\":{\"volumes\":[{\"name\":\"controller-config\",\"configMap\":{\"name\":\"$REGISTRY_CM\"}}]}}}}"
kubectl -n "$NS" rollout status "deployment/$DEPLOY" --timeout=120s
```

The first patch changes the volume reference and triggers a rollout. After later edits under the same ConfigMap name, explicitly roll the Deployment with `kubectl -n "$NS" rollout restart deployment/"$DEPLOY"` or have your declarative composition trigger a rollout. For a lab rollback, use the same patch with `$PREVIOUS_CM` as the source, wait for the rollout, and only then remove the separate ConfigMap if unused. Schedule registry changes rather than rebinding an alias used by an active attempt.

### Identities and RBAC

- **Runner:** needs the Argo executor permission to publish `workflowtaskresults` (typically `create`/`patch` in its execution namespace), plus the minimum permissions for the backend and target. The Quickstart already provisions the lab ServiceAccount: in `iacstack-quickstart`, its Role supports the target ConfigMap, state Secrets, and Kubernetes backend locking Leases. In production, use an approved identity and backend for the target.
- **IaC Stack technical authorization:** the copied `claim-rbac.yaml` gives the runner only `get` on `iacstacks` and `patch` on `iacstacks/status` for `compose-my-manual`, in the stack namespace. This lets the runner read and claim the grant, not edit the spec or approve for another person.
- **Controllers and reviewer:** the Argo controller ServiceAccount observes and executes Workflows. The IaC Stack controller ServiceAccount observes IaCStacks and submits and watches Workflows. Neither replaces the runner identity. An Argo reviewer needs authorized access to the Workflow and its review evidence; don't let the runner decide its own approval gate.

## 5. Declare intent, approve, and verify

The CR selects the **alias**, not a Pod or an active workflow. `sourceRef` selects the module and immutable revision; `inputs.message` is a module input. The name `compose-my-manual` matches both the narrow claim RBAC and the lab script's name check. Use a new name so neither the state nor the target is shared with the Quickstart.

```bash
cat > my-workflows/stack.yaml <<EOF
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: compose-my-manual
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/iacstack/iac-stack-controller.git
    path: website/static/examples/quickstart/module
    version: "$SOURCE_SHA"
  workflowRef:
    name: my-manual
  inputs:
    message: Hello from my approved workflow
  lifecycle:
    deletionPolicy: Retain
EOF
kubectl apply -f my-workflows/stack.yaml
```

Once `status.execution.workflow` is set, inspect the steps and review the proposed change. This lab's plan log contains sample data only; publish private, authorized evidence for real changes.

```bash
WF="$(kubectl -n platform-system get iacstack compose-my-manual \
  -o jsonpath='{.status.execution.workflow}')"
argo -n argo-workflows get "$WF"
argo -n argo-workflows logs "$WF"
```

In Argo, select the suspended `approval` node, explicitly supply `Approve` for the `approval` parameter, and resume that node. Use `Reject` to prevent the change; resuming a Workflow is not in itself approval. After apply and verification, the **workflow outcome** is `Verified`. IaC Stack records that as `status.execution.result: Ready` and `status.execution.reason: Verified` on the stack.

```bash
kubectl -n argo-workflows get workflow "$WF" -o jsonpath='{.status.outputs.parameters}'
kubectl -n iacstack-quickstart get configmap compose-my-manual -o jsonpath='{.data.message}'
```

Watch reconciliation with `kubectl -n platform-system get iacstack compose-my-manual -w` and check when it completes. The ConfigMap should contain `Hello from my approved workflow`. To add another workflow, keep the template and registry in separate files, and reuse the pattern with the right identity and permissions. See also [using your own runner]({{< relref "/docs/tutorials/custom-runner" >}}).


## Alternative: keep your scripts in Git

The example above uses a ConfigMap for readability. Choose where workflow code lives: a **ConfigMap** for small scripts, a **shared volume** to carry files between Pods, the **runner image** when you want to package and version everything together, or **Git in the first step** when the scripts live in a team-owned repository. For the last case, I'd start with Git: each execution reads `main` at the start, records the commit it found, and keeps one copy for Plan and Apply.

The following is an **implementation variant**, not a step in the lab above. Adapt it to your template. In `prepare`, configure the URL and the `main` branch **in platform-owned configuration**, not in IaCStack `inputs`. Use a trusted repository with a protected branch and required review. Use a runner with Git and network access to the repository. The partial fetch avoids downloading the full history; archiving fetches the files under the scripts directory. The example uses a public repository and needs no credentials.

**Do not point your real workflow at IaC Stack's public `main`.** The URL below is illustrative and that repository can change without notice. Copy the scripts to **your organization's repository** and configure your WorkflowTemplate to use that URL and its protected, reviewed `main`. Pinning one execution protects that attempt; it does not stop a future attempt from picking up upstream changes.

```sh
# Run in the initial Argo template, with "workspace" mounted at /workspace.
set -euo pipefail
umask 077
SCRIPTS_URL=https://github.com/iacstack/iac-stack-controller.git # Example; replace with your repository.
SCRIPTS_REF=refs/heads/main
checkout="$(mktemp -d)"
trap 'rm -rf -- "$checkout"' EXIT

git -C "$checkout" init -q
git -C "$checkout" remote add origin "$SCRIPTS_URL"
git -C "$checkout" config remote.origin.promisor true
git -C "$checkout" config remote.origin.partialclonefilter blob:none
git -C "$checkout" fetch --depth=1 --filter=blob:none origin "$SCRIPTS_REF"
SCRIPTS_SHA="$(git -C "$checkout" rev-parse --verify 'FETCH_HEAD^{commit}')"
printf '%s\n' "$SCRIPTS_SHA" > /tmp/scripts-source-revision
git -C "$checkout" archive --format=tar \
  "$SCRIPTS_SHA:examples/composable-pipeline/scripts" > /workspace/workflow-scripts.tar
sha256sum /workspace/workflow-scripts.tar | cut -d' ' -f1 > /tmp/scripts-sha256
```

Declare `scripts-sha256` as a `prepare` output (`valueFrom.path: /tmp/scripts-sha256`) and pass `{{steps.prepare.outputs.parameters.scripts-sha256}}` to Plan and Apply. Also publish `scripts-source-revision` (`/tmp/scripts-source-revision`) so reviewers can see the selected commit. Both mount the same `workspace`; don't make it accessible to other attempts. Keep the private PVC alive while the workflow is suspended (`OnWorkflowCompletion` cleans up afterward). Before **each** step that runs scripts, verify the original digest, extract to a Pod-local directory, and run the intended entrypoint:

```sh
set -euo pipefail
# SCRIPT_DIGEST is an input mapped from the Prepare step's output.
[[ "$SCRIPT_DIGEST" =~ ^[0-9a-f]{64}$ ]]
printf '%s  %s\n' "$SCRIPT_DIGEST" /workspace/workflow-scripts.tar | sha256sum -c -
scripts="$(mktemp -d)"
tar -xf /workspace/workflow-scripts.tar -C "$scripts"
bash "$scripts/plan.sh" # In Apply, use apply.sh instead.
```

Take `SCRIPT_DIGEST` from the Argo output, not from a second file on the same volume. If verification fails or the snapshot disappears during review, stop. Apply never resolves `main` again. A change on `main` is picked up only by **a new execution**; the commit does not trigger the stack by itself. This SHA versions **the workflow scripts**. `resolved-source` still reports **the IaC module and state binding** resolved for the stack's intent; don't substitute the scripts SHA. The authorization contract and saved plan stay unchanged.
