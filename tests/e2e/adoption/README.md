# Focused adoption checks in disposable Kind

## Run the native Argo and OpenTofu slice

From the checkout root on Ubuntu amd64 with Docker, Kind, kubectl, Helm and Python 3 with PyYAML, run

```bash
bash tests/e2e/adoption/qualify.sh
```

The script starts from an empty, private kubeconfig. It creates a new single-node Kind cluster, installs the suite's pinned Argo chart without Argo Server, and installs the candidate chart with native template lookup and no aliases. It builds the existing controller and OpenTofu runner Dockerfile targets for this lab and extracts the kubectl plugin from the runner. It also builds the small observer below. All three images stay local. The lab requires network access to download public dependencies, including the pinned module and policy revision and the OpenTofu provider. It requires no cloud credentials.

The seven output rows identify assertions and cleanup. A failed case stops subsequent assertions. Treat missing rows as incomplete and require a zero exit status and successful cleanup. The script suppresses subprocess output, including reviews and logs. Its exit trap removes only its own cluster, kubeconfig and temporary image tags and checks both the Kind inventory and Docker node labels.

| Case | What must hold |
| --- | --- |
| `bootstrap` | The selected native WorkflowTemplate and checker use the lab identities. |
| `review` | OPA requires approval for the custom message. The CLI reads the exact inline review. Changing the interval and retries and restarting the controller preserve the same gate. A mismatched plan fails. Neither checker identity may claim or modify the target. |
| `approve` | The CLI decision, review digest, execution and single technical claim match. The PVC binds and the target has the intended value. |
| `readonly` | Two scheduled checks return distinct confirmed receipts before and after an external edit. No remediation occurs. The test restores the annotation explicitly for the next case. |
| `event` | A named RunRequest survives a controller restart, reports NoChanges and remains the same request on resubmission. A further scheduler edit leaves exactly two executions. |
| `reject` | A stale plan cannot approve an update. Rejection preserves the target. Retained selectors work for the original stack and refuse historical logs after recreation with a new UID. |
| `cleanup` | The disposable lab is gone. Retain is intentional for the identity test, and the entire local target and PVC disappear with the cluster. |

This focused slice does not establish release package acceptance, a fresh-user installation, provider drift coverage, or parity with Tekton. The observation probe compares only the two properties described below.

These fixtures supplement the existing suite. Use a new private Kind context with the candidate CRDs, chart and runner images. Never target an existing user context. Commands below start at the repository root. The mixed failure case and the observation case are independent.

## Native lookup and failure diagnostics

Install Argo and Tekton Pipelines as in the existing Kind parity harness. Create the platform-system, argo-workflows and tekton-lab namespaces. Use the runner account and results RBAC from the Kind PVC lab in argo-workflows. Create the unprivileged failure-runner ServiceAccount in tekton-lab. Install the controller with the complete [mixed values](mixed.yaml) and candidate image. The two profiles use distinct execution namespaces. No template name is registered in Helm.

```bash
kubectl create -f tests/e2e/adoption/failure.yaml
kubectl iacstack status fail-plan -n platform-system
kubectl iacstack status fail-plan -n tekton-lab
kubectl iacstack history fail-plan -n platform-system
kubectl iacstack history fail-plan -n tekton-lab
kubectl iacstack logs fail-plan -n platform-system --step plan
kubectl iacstack logs fail-plan -n tekton-lab --step plan
```

Wait for confirmed terminal failure on both stacks. Expect one retained attempt per stack, a failed plan with exit code 23, a non-success status and an intentional-plan-error log. No apply task may run. This exercises real engine failures, without contacting a provider.

## Scheduled observation after the local OPA lab

Start after the approved edit to hello-stack in the [OPA fixture](../../../website/static/examples/kind-lab/opa-pvc.yaml). Confirm the message is "Reviewed in Kind" and token mounting is disabled. Keep the normal workflow quiescent. This probe compares two properties of this specific resource. It does not run a Terraform plan or test provider drift.

Build the [probe](check/Dockerfile) locally for development, load it into this Kind cluster and use the exact image reference with its manifest digest from the node runtime. Set CHECK_IMAGE to that reference. The Pod uses imagePullPolicy Never. The single-object observer exposes only a boolean on the private lab network. The check container rejects a mounted API token. The Argo executor needs a separate token Secret for the results-only account. Kubernetes fills its contents. Never export it or reuse this isolated fixture as a production credential setup.

```bash
sed "s|CHECK_IMAGE|$CHECK_IMAGE|" tests/e2e/adoption/check/observer.yaml | kubectl create -f -
kubectl wait -n iacstack-quickstart pod/observation --for=condition=Ready --timeout=90s
kubectl get sa check-readonly -n argo-workflows -o jsonpath='{.metadata.uid}'
```

Add the following check profile under the platform-system entry in the lab's complete nativeWorkflows values. Substitute the image and actual UID. Upgrade the lab release with the same chart, image and complete values. This establishes checker credentials once for the entire profile.

```yaml
check:
  image: <repository>@sha256:<manifest-digest>
  serviceAccountName: check-readonly
  serviceAccountUID: <account-uid>
  executorServiceAccountName: check-results
```

Record the initial execution sequence, claim names and workflow identity. Confirm the executor can only create and patch workflowtaskresults and that the probe container has no API credentials.

```bash
kubectl get iacstackclaims -n platform-system -o name
kubectl iacstack status hello-stack -n platform-system
kubectl patch iacstack hello-stack -n platform-system --type merge -p '{"spec":{"reconciliation":{"driftCheckMode":"ReadOnly","driftCheckInterval":"1m"}}}'
kubectl wait iacstack/hello-stack -n platform-system --for=jsonpath='{.status.check.reason}'=NoChanges --timeout=155s
kubectl annotate sa hello-stack -n iacstack-quickstart message="External observation" --overwrite
kubectl wait iacstack/hello-stack -n platform-system --for=jsonpath='{.status.check.reason}'=ChangesDetected --timeout=155s
kubectl get iacstackcheckrequests -n platform-system
kubectl get iacstackclaims -n platform-system -o name
kubectl iacstack status hello-stack -n platform-system
kubectl get sa hello-stack -n iacstack-quickstart -o jsonpath='{.metadata.annotations.message}'
kubectl patch iacstack hello-stack -n platform-system --type merge -p '{"spec":{"reconciliation":{"driftCheckMode":null,"driftCheckInterval":null}}}'
```

Require two distinct confirmed receipts, driftPending true after the second observation and no change in the reviewed workflow UID, sequence, claims or external edit. Check history must not appear as an apply attempt. Stop the timer before removing the check profile or its credentials. Delete only this isolated Kind cluster and its private kubeconfig after collecting sanitized evidence.
