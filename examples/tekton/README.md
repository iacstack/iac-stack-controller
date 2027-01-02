# Tekton reference and Argo window probe

Development branch only. Read the [trust and upgrade notes](../../docs/design/rfc-005-007-development.md) before installation. The examples assume an isolated Kubernetes cluster, two fresh namespaces named `production` and `iacstack-execution`, and a manager and CLI built from this branch. Use a disposable kubeconfig. The name `production` is a sample policy selector. Do not target a shared environment.

## Which profile does this example use?

The [literal Pipeline](pipeline.yaml) uses fixed task names. In v0.8.5 a trusted Pipeline author can instead mark [contract producers](../../docs/design/rfc-010-tekton-task-roles.md). See a [plan-only example](../typed-inputs/tekton.yaml). Do not combine an incomplete set of markers with legacy role inference. The controller never interprets the graph as approval. Protect task authors and external dependencies, and require a successful claim before a write.

The instructions below exercise the disposable development fixture only. For the consumer path, use the [standalone plugin](../../website/content/docs/getting-started/install-cli.md) and [Tekton quickstart](https://iacstack.io/docs/getting-started/quickstart/?engine=tekton) for v0.9.2.

## Platform setup

1. Install Tekton Pipelines separately. The small smoke used v1.18.0. Use the [CustomRun protocol](https://tekton.dev/docs/pipelines/customruns/), [custom tasks](https://tekton.dev/docs/pipelines/pipelines/#known-custom-tasks), [PipelineRun](https://tekton.dev/docs/pipelines/pipelineruns/), [TaskRun](https://tekton.dev/docs/pipelines/taskruns/) and [Task results](https://tekton.dev/docs/pipelines/tasks/) supported by your installation. No global [result settings](https://tekton.dev/docs/pipelines/additional-configs/) are required.
2. Build `./cmd` and `./cmd/iacstack` for the target Linux architecture. Install the CLI as `iacstack` beside the [kubectl wrapper](../composable-pipeline/kubectl-iacstack) on the operator PATH. Load a local controller image with a non-root entrypoint into the test cluster. For the Day-2 runner use Python 3.12, kubectl and iacstack on PATH and copy [execute.py](execute.py) to `/runner/execute.py`. Load that image as `iacstack-rfc005-007-runner:dev` for the sample. Use immutable image digests for reviewed registrations outside this disposable smoke.
3. Apply the branch CRDs and [runner permissions](rbac.yaml). Reserve the executor namespace for trusted workloads. Prevent creation of arbitrary workload identities, token Secrets or unreviewed executor resources through admission. Give operational callers only read access to the specific child objects and logs they need. Plan viewing and approval through this CLI also require read access to the exact review Secret. Never grant access to state or all namespace Secrets as a shortcut.
4. Apply the reviewed [pipeline](pipeline.yaml) in the executor namespace. Pin the admitted spec. For these examples its compact sorted JSON matches Go encoding/json. For definitions containing HTML-sensitive characters, use the Go encoding exactly. Do not hash metadata, status or the YAML text. An unmodified all-zero example digest fails closed.
5. Supply the controller image explicitly. The chart's published default version does not contain this development code. Use [values.yaml](values.yaml) for Tekton-only. [mixed.yaml](mixed.yaml) requires Argo Workflows as well. The default chart still selects Argo only.

```sh
kubectl apply -f config/crd/
kubectl apply -f examples/tekton/rbac.yaml
kubectl -n iacstack-execution apply -f examples/tekton/pipeline.yaml
digest=$(kubectl -n iacstack-execution get pipeline governed -o json |
  jq -cSj .spec | sha256sum | cut -d' ' -f1)
sed "s/0000000000000000000000000000000000000000000000000000000000000000/$digest/g" \
  examples/tekton/values.yaml > /tmp/isolated-tekton-values.yaml
helm template ctl charts/iacstack-controller -n production \
  -f /tmp/isolated-tekton-values.yaml --set controller.watchAllNamespaces=false \
  --set image.repository=iacstack-rfc005-007-controller --set image.tag=dev |
  kubectl apply -f -
```

## Day-2 operation

The example writes and verifies a local receipt. It accepts an allowlisted message only. The private plan is human-readable and the runner independently verifies its digest before the write. The policy setting belongs to the platform Pipeline. `Allow` skips approval, `RequireApproval` creates the CustomRun and `Deny` prevents apply. These static examples illustrate the wire decisions. A real governance integration obtains them from a trusted policy step. Never forward an operator-supplied decision.

```sh
kubectl apply -f examples/tekton/day2.yaml
kubectl iacstack run receipt --name trial --input message=reviewed -n production -o json
kubectl iacstack status receipt -n production -o json
kubectl iacstack steps receipt -n production
kubectl iacstack logs receipt --step plan -n production
kubectl iacstack artifacts receipt -n production
kubectl iacstack plan receipt -n production
kubectl -n production get iacstack receipt -o jsonpath='{.status.execution.approval.planID}'
```

Inspect the plan and matching ID. After a deliberate review use `kubectl iacstack approve receipt -n production --plan-id "$REVIEWED_ID"` or `reject` with the same ID. Verify `kubectl iacstack request trial -n production -o json`. A second delivery of the same request name is idempotent. A post-claim failure requires investigation.

For the pre-claim retry example, deny claim creation to this isolated runner before approval. Confirm the original RunRequest is Failed and no claim was committed. Restore its role, inspect `retryEligible` and submit `kubectl iacstack retry receipt -n production --execution-uid "$FAILED_UID" -o json`. Inspect the new plan and use its new ID. Read the separate retry status with `kubectl get iacstackretryrequests -n production`. The original terminal record stays Failed even after a successful retry.

## Transport and limits

The plan Task emits `decision`, `plan-id` and one compact `signal` of at most 2700 bytes, including workflow, intent hash, PipelineRun UID, reference, binding and applicable approval and artifact fields. These share Tekton's native termination-message budget including escaping and engine overhead. Test the actual encoded result size when changing runners. The apply Task emits the standard `result` envelope. The custom task uses a typed unnamed reference and a plan-id parameter. Its terminal results bind decision, plan-id and delivery time. Kubernetes RBAC and trusted native controllers protect these records. Client-facing commands have no status-write path. No native retries or finally tasks are permitted in this profile.

`review-<workflow>` is an immutable private Secret. The CLI checks its UID, digest, plan ID and PipelineRun UID before showing the bytes. Do not place arbitrary URLs or raw state in Task results. The controller does not proxy Secrets. Restrict alternative approval clients to identities authorized and able to inspect evidence. Retain native objects, claims, reviews and decisions until completion and audit. Set quotas and clean up closed attempts through your platform retention policy.

## Terraform and OpenTofu

[terraform.yaml](terraform.yaml) is the PVC-backed profile. It needs a default storage class and a platform runner image containing Bash, Git, jq, sha256sum, Python, kubectl, iacstack, the selected IaC binary and the [composable scripts](../composable-pipeline/scripts) at `/runner/scripts`. Use `terraform` or replace **both** PROFILE values with `tofu`. Register the new Pipeline by its own name and digest. Supply the quickstart module at a pinned Git commit and a `compose-` stack with a message. The existing backend helper requires the separate `iacstack-quickstart` backend namespace and its scoped state and lock permissions. The Day-2 role does not grant those rights.

Keep the workspace private. The runner rechecks the source commit, backend binding and binary digest with the native execution UID. Plan and apply use the same workspace path. Allow for PVC retention and a possible Tekton affinity assistant during approval. The original prototype passed server admission. The subsequent development checks ran real Terraform and OpenTofu against the Kubernetes backend in Kind, verified the target ConfigMaps and checked the retained state Secrets. This evidence covers local create and verify only. Qualify real state, credentials, locking, plan size, no-op, Destroy, source pinning and runner images separately.

## Mixed installation

After installing Argo, use the same digest substitution with [mixed.yaml](mixed.yaml) and install [argo-window.yaml](argo-window.yaml). Apply [drift.yaml](drift.yaml) once and observe `kubectl iacstack status probe -n production -o json`. Initial apply writes a local receipt. Subsequent periodic checks intentionally simulate divergence. The continuous deny demonstrates an inconclusive next opening. For a calculable future opening use a five-field daily allow outside the current UTC minute. Stop the disposable probe after observing the first deferral. Neither reference is a production workload.
