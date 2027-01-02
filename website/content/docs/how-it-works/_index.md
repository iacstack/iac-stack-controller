---
title: How it works
description: Set up the controller and workflow, then follow an IaCStack from intent to result.
weight: 22
toc_hide: true
hide_summary: true
---

A team requests two NGINX replicas. The `web-stack` resource describes the request. The controller starts a run on one engine, Argo Workflows or Tekton Pipelines. The runner executes Terraform. After the workflow verifies the change, the controller records the result on the Stack.

{{< execution-flow >}}

**For a [Composition]({{< relref "/docs/getting-started/composition-kind" >}})**, each child follows this flow. If only NGINX changes outside the workflow, v0.9.2 lets you locate drift on that child. The parent may show `WaitingForApproval` while a reviewer examines the plan. Check the child’s `DRIFT` column even while it waits.

## Follow the Quickstart {#manual}

Start with [Kind or Kubernetes]({{< relref "/docs/getting-started/quickstart" >}}). Install one engine. The platform registers the `terraform-manual` alias with an approved definition, namespace and runner identity. A Stack can also name a definition directly when an [authorized profile]({{< relref "/docs/getting-started/helm" >}}) permits it. An alias with the same name takes precedence.

| Engine | Install and register | Run and review |
| --- | --- | --- |
| Argo Workflows | Argo + WorkflowTemplate | Workflow · review before resuming the suspended step |
| Tekton Pipelines | Tekton + Pipeline + approval gate | PipelineRun · review the bound Secret while the CustomRun waits |

An Argo `WorkflowTemplate` or Tekton `Pipeline` defines the reusable steps. Each Stack attempt runs those steps in a new `Workflow` on Argo or `PipelineRun` on Tekton.

1. **Intent.** The team submits `web-stack` with `iacstack.io/v1beta1`. A GitOps agent can sync the same YAML after a merge. A [RunRequest]({{< relref "/docs/reference/run-requests" >}}) asks for a single operation with permitted overrides.
2. **Plan.** The runner fetches the pinned module and compares two desired NGINX replicas with the target. A workflow with [OPA]({{< relref "/docs/tutorials/policy-gate" >}}) can evaluate the saved plan before a decision.

```bash
kubectl get iacstack web-stack -n iacstack-quickstart
kubectl get iacstack web-stack -n iacstack-quickstart -o wide
kubectl iacstack plan web-stack -n iacstack-quickstart
```

3. **Decision.** Use [the review steps]({{< relref "/docs/getting-started/quickstart#review" >}}) to match the workflow UID and Plan ID. If the attempt changes, review again. Apply also requires technical authorization and a claim.
4. **Evidence.** After creation, check `Verified`, `Confirmed` and two ready replicas. A later plan may report `NoChanges`.

```bash
kubectl get iacstack web-stack -n iacstack-quickstart \
  -o jsonpath='{.status.execution.reason} {.status.execution.closure}{"\n"}'
kubectl get deployment iacstack-demo -n iacstack-quickstart
```

## After the first run

The [Kind drift exercise]({{< relref "/docs/getting-started/quickstart#verified" >}}) scales NGINX to five replicas without changing the module. Two minutes after the previous run finishes, the controller schedules a check. The workflow proposes returning to two replicas. Inspect the new plan before approving. After the repair, check both the Stack and the actual replica count.

## From VPC to NGINX with Argo Workflows

{{< reconciliation-demo >}}

This illustration uses a catalog offering called `bundle`. The team submits an `IaCStackComposition` named `site` in the `web-demo` namespace. The `message` parameter sets the page heading. The video shortens the digest. For a real request, generate the YAML with the version and full digest from your catalog.

| Time | What happens |
| --- | --- |
| 0:06 | The team requests version `1.0.0` with `message: Portal`. The controller creates three Stacks. Each gets its own Argo workflow. |
| 0:14 | `dependsOn` specifies which Stack must be ready. `inputRefs` specifies which current outputs the next Stack receives as inputs. |
| 0:19 | Terraform creates the VPC. The `web-vpc` Stack publishes `vpc_id`, `subnet_id` and the `security_group_ids` list for `web-ec2`. |
| 0:25 | Terraform uses the network to launch an EC2 instance. The `web-ec2` Stack publishes `instance_id` and the `host_vars` object. |
| 0:31 | The `web-nginx` Stack uses these values to run Ansible over SSM. The playbook installs NGINX and publishes the page with the heading “Portal”. |
| 0:37 | Someone changes the heading to “Maintenance” on EC2. The site still returns HTTP 200. Comparing the response with the expected HTML reveals drift. |
| 0:44 | The operator requests a new run of `web-nginx`. The reviewer approves the fix. Once the write is authorized, Ansible restores the page. |
| 0:52 | The HTML matches the request again. All three Stacks are ready. Only `web-nginx` ran twice. |

The [web server lab]({{< relref "/docs/labs/web-server" >}}) shows the three individual Stacks and the operator-initiated repair. The offering in the video requires platform setup. To try a Composition locally, the [Kind quickstart]({{< relref "/docs/getting-started/composition-kind" >}}) uses a different offering with HTTP Echo and NGINX.

## Legacy example · Direct

This earlier example uses Argo, the static `direct` alias and a ConfigMap. Keep it separate from the NGINX lab.

{{< legacy-direct "Show the earlier OpenTofu workflow without manual approval" >}}

### Before the first run

1. **Have Kubernetes and Argo Workflows running.** Argo must watch the namespace that will receive the Workflows. In the lab it is `argo-workflows`. GitOps delivery is optional; there is no Argo CD or cloud prerequisite for this lab.
2. **Install IaC Stack Controller and register the alias.** Its [Helm chart]({{< relref "/docs/getting-started/helm" >}}) installs the controller, the `IaCStack` CRD and its permissions. In the values, a workflow registration ties an alias to an Argo namespace, template, runner identity, and parameter mapping. Here is the registration from the direct lab:

   ```yaml
   workflows:
     - name: direct
       namespace: argo-workflows
       templateRef:
         name: iacstack-quickstart-direct
       serviceAccountName: iacstack-quickstart
       contract:
         authorization: false
       parameters:
         input:
           intent: intent
         output:
           executionBinding: execution-binding
           executionResult: execution-result
   ```

   The alias `direct` is what the stack selects. The output mapping tells the controller which global Argo parameters contain the resolved source and the functional result. This isolated example has no technical authorization or human approval.
   One installation can register multiple aliases in the same `workflows` list. For example, one stack selects `direct` in `spec.workflowRef.name` and another selects `governed`. Each alias can have its own template, ServiceAccount, and contract. If a stack omits the alias, the controller uses the configured `defaultWorkflow`. See [how to register your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}).

3. **Apply the workflow bundle.** It contains the runner's Kubernetes ServiceAccount and its permissions, the script ConfigMap and the `WorkflowTemplate`. The ServiceAccount lets the pod report task results and access the target and state backend. The template defines an entrypoint, accepts the JSON `intent`, sets the runner image and calls the mounted `validate-plan-apply.sh`. It exposes the files the runner writes as the two mapped outputs. Put your own scripts and tools here, not in the controller.

[See the complete WorkflowTemplate and alias example]({{< relref "/docs/tutorials/create-workflow" >}}) · [Follow the Manual quickstart]({{< relref "/docs/getting-started/quickstart" >}})

### 1. Declare the stack

This legacy Direct manifest creates a ConfigMap with a small OpenTofu module.

```yaml
{{< quickstart-stack >}}
```

- **`sourceRef`** identifies the module and revision. In this lab, the workflow resolves `main` to a specific commit before execution.
- **`workflowRef.name`** selects an alias registered by the operator. Here, `direct` points to the direct-apply WorkflowTemplate.
- **`inputs`** supplies the values the workflow passes to the module. In this case, `message` becomes the ConfigMap content.
- **`lifecycle.deletionPolicy`** determines what happens when deleting the stack. `Retain` preserves the managed resource. `Destroy` requests a teardown execution.

The same manifest can be applied with `kubectl` or delivered through GitOps. [API reference]({{< relref "/docs/reference/iacstack-api" >}})

### 2. From declaration to workflow

1. **The controller sees the stack.** It checks whether the stack is eligible, including the alias, dependencies and suspension. It creates an attempt and submits a Workflow in Argo from the registered template, with the stack's operation, source, inputs and attempt identity in `intent`.
2. **Argo creates the pod.** It runs the configured image and script as the runner's ServiceAccount. In the direct lab, the script uses `iacstack intent read` to validate and read the intent, resolves the module to a commit, and runs OpenTofu validate, plan and apply when there is a change.
3. **The result comes back through Argo.** The runner uses the Go CLI `iacstack` to write the contract files. Argo publishes them as `execution-binding` and `execution-result`; the controller watches the Workflow and updates the stack's status. The CLI is a ready-made way to speak the contract; you can use a different runner or implement the same contract yourself.
4. **Optional gates live in the workflow.** A manual flow saves the plan and waits for a person to accept or reject it. OPA can add a policy decision. If technical authorization is enabled, the workflow requests an authorization for the current attempt and claims it before apply. The reviewer approves the change; the controller authorizes the attempt. A rejected plan never reaches apply.

[Execution contract]({{< relref "/docs/reference/execution-contract" >}}) · [CLI reference]({{< relref "/docs/reference/execution-cli" >}}) · [Argo integration]({{< relref "/docs/how-it-works/argo-workflows" >}})

### 3. Follow the result

Start with the Kubernetes status. The `status.execution.workflow` field identifies the execution in Argo.

```bash
kubectl -n platform-system describe iacstack hello-stack
kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.workflow}'
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=hello-stack
```

A `Ready` result indicates a completed execution for that intent. Its reason distinguishes `Verified`, when the workflow applied and verified a change, from `NoChanges`, when the plan confirmed the existing state. For [managed approval]({{< relref "/docs/operations/approval" >}}), review the plan and record the decision with `kubectl iacstack`. If an attempt fails or is blocked, compare the stack condition with the workflow result and logs.

### 4. Reconcile after the first execution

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

This snippet is part of a stack. The workflow implements the check and reports the result to the controller. The interval schedules the attempt. The workflow policy determines whether detected drift needs review or can be corrected automatically. See [reconciliation triggers]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) and [approval modes]({{< relref "/docs/operations/approval" >}}).

[Architecture and responsibilities]({{< relref "/docs/architecture" >}}) · [Operations]({{< relref "/docs/operations" >}})

{{< /legacy-direct >}}
