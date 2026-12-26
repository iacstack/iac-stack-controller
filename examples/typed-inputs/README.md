# Native JSON inputs with Terraform and OpenTofu

This development example reads the same [IaCStack](stack.yaml) in two private Kind namespaces. The [Argo WorkflowTemplate](argo.yaml) runs Terraform. The [Tekton Pipeline](tekton.yaml) runs OpenTofu. Both use [one runner](run.py) and the same [local module](main.tf). There are no resources, cloud providers, remote state or cloud credentials. The expected result is `NoChanges`. This is a plan-only example, independent of the scheduled read-only CheckRequest protocol.

## How the variables reach the plan

1. Native registration in [values.yaml](values.yaml) limits placement to the corresponding namespace and ServiceAccount. The reference name is the native definition's name. Neither account receives permission to create a claim. The Argo executor can write its task results.
2. Each definition passes a single JSON envelope in `INTENT`. The runner calls `iacstack intent read` for identity and `iacstack intent get inputs` for the complete object. It passes a file handle to the latter command, with no shell or generated HCL. Extracting individual strings with `intent get inputs.label` would lose their JSON quoting.
3. The allowlist accepts a string `label`, a nonnegative integer `replicas`, a boolean `enabled`, a string-valued map `tags` and an object `settings`. All fields are optional. Omitted inputs and an explicit empty object yield `{}`. The runner refuses an unknown variable or an incorrect field type before opening a plan. The controller and candidate CLI enforce the underlying JSON contract, including the null prohibition.
4. A private temporary directory contains the pinned module, the mode-0600 `variables.tfvars.json` and the saved plan. The runner checks the module's SHA-256 against the requested source revision, then passes `-var-file=variables.tfvars.json` to the selected tool's real `plan` command. The module uses dynamic types to expose accidental conversions. The runner requires exit zero, a passing HCL check, zero resource changes and a typed comparison against `show -json`. It removes the directory on exit.
5. Only a verified plan can report `NoChanges`. The Tekton task `preview` declares `iacstack-contract-role: v1.plan` using its task parameter. This [plan-only profile](../../docs/design/rfc-010-tekton-task-roles.md) has no apply producer. No approval, claim or external write is expected.

Use synthetic values only. Anyone able to read the stack, execution or Pod spec may see its inputs. The runner never prints inputs or tool output. An ephemeral file does not turn the API into a secret store.

## Run in a disposable development lab

Use a dedicated, newly created, single-node Kind cluster named `iacstack-json-070-<suffix>` and its private kubeconfig. Install Argo Workflows in `argo-workflows` and Tekton Pipelines first. Prepare the controller image, kubectl plugin and the two existing Dockerfile targets `e2e-runner-terraform` and `e2e-runner-opentofu` from the same candidate. Both runner targets include Python 3. Use local tags only. An offline run needs these dependencies and the engine images already cached.

From the repository root set `LAB` to that cluster's name, `KUBECONFIG` to its exclusive file, `CONTROLLER_REPO` and `CONTROLLER_TAG` to the local controller image repository and tag, and `TF_RUNNER` and `TOFU_RUNNER` to the two local runner image references. Check the active context and single node before making changes.

```bash
set -eu
test -f "$KUBECONFIG"
[[ "$LAB" =~ ^iacstack-json-070-[a-z0-9-]+$ ]]
test "$(kubectl config current-context)" = "kind-$LAB"
test "$(kubectl get nodes -o name)" = "node/$LAB-control-plane"
kubectl iacstack version
```

Build the local fixture layers. They add only the Python runner and the provider-free module. Load all images into this cluster.

```bash
docker build --network=none --build-arg RUNNER="$TF_RUNNER" -t "typed-terraform:$LAB" examples/typed-inputs
docker build --network=none --build-arg RUNNER="$TOFU_RUNNER" -t "typed-tofu:$LAB" examples/typed-inputs
kind load docker-image "$CONTROLLER_REPO:$CONTROLLER_TAG" "typed-terraform:$LAB" "typed-tofu:$LAB" --name "$LAB"
```

Create the lab namespaces and identities and install the candidate controller once. Skip these commands if the lab owner already completed this setup.

```bash
kubectl create -f examples/typed-inputs/bootstrap.yaml
helm install iacstack-controller charts/iacstack-controller -n platform-system --create-namespace \
  -f examples/typed-inputs/values.yaml --set image.repository="$CONTROLLER_REPO" \
  --set-string image.tag="$CONTROLLER_TAG" --set image.pullPolicy=Never --wait --timeout 5m
```

Run the [smoke](../../tests/e2e/adoption/typed/smoke.py) with Python 3, PyYAML, kubectl and the candidate plugin in PATH. It creates the native definitions and stacks itself. Do not apply the same files separately.

```bash
python3 -B tests/e2e/adoption/typed/smoke.py --cluster "$LAB" --engine argo --image "typed-terraform:$LAB"
python3 -B tests/e2e/adoption/typed/smoke.py --cluster "$LAB" --engine tekton --image "typed-tofu:$LAB"
```

Each engine should produce five assertions. The populated case preserves `"007"`, `0`, `false`, a map and nested collections. The next two use an empty object and omitted inputs. The fourth deliberately supplies `replicas: "0"` and requires a failed plan step with exit 23. The final case submits an OnDemand request with a boolean, a number and a nested replacement via `--input-json`. Repeating the same request must return its original UID. Any other error fails the assertion. A targeted retest may append `--case wrong-type --suffix r2` to one invocation to avoid replacing previous evidence.

Inspect the corresponding execution by namespace. The plan-only cases finish with a confirmed closure. The negative case must have no claim or successful apply.

```bash
kubectl iacstack status typed-values -n typed-argo
kubectl iacstack status typed-wrong-type -n typed-tekton
```

The smoke never deletes an existing object or cluster. The provisioning owner must tear down this dedicated lab in a final cleanup step even when an assertion fails. Verify only that cluster's absence in `kind get clusters`, remove its exclusive kubeconfig and temporary image tags, and leave unrelated Docker and Kubernetes resources untouched.

### Optional queue measurement for maintainers

Use only the isolated, disposable single-node Kind cluster from the Tekton typed smoke. The sampler needs administrator access to API server metrics and node summary data in that lab. Keep other workloads quiet. Supply the actual successful OnDemand stack name, including any suffix.

```bash
python3 tests/e2e/adoption/typed/baseline.py --cluster "$LAB" --source typed-event
```

This creates 12 additional OnDemand stacks and two batches of 12 plan-only requests using the same fixture. The second batch retains the first receipts. It samples idle and each batch every five seconds within equal 60-second windows. It drains existing attempts after each window before checking that all 24 distinct names and UIDs match the PipelineRuns. Use the isolated cluster teardown to remove all resources. Do not run on a shared cluster.

LIST counts and response bytes cover all API clients. Queue delay is the difference between request creation and recorded start, with Kubernetes timestamp precision. Throughput uses the full batch span, including any tail outside the window. CPU and working set are samples of reporting pods only. These observations do not establish capacity, performance regressions or safe mutation under load.
