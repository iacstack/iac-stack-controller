# Development quickstart

This guide uses the controller and workflow fixtures built from the current checkout. For a manual Helm installation and the direct workflow, follow [Get started](getting-started.md). The examples use a disposable cluster and Kubernetes ConfigMaps as the managed infrastructure.

## Try a stack in Kind

Install Docker with Buildx, Kind, kubectl, Helm, Python 3, and PyYAML. From the root of the repository, run:

```bash
python3 -m pip install PyYAML
python3 tests/e2e/run.py --engine tofu --scenario quickstart
```

The `quickstart` scenario installs the packaged chart, reconciles an input change after upgrade, rolls back, and checks that uninstall preserves the stack and its target. Run it with either engine. The harness creates an isolated Kind cluster, installs Argo Workflows and the controller, registers the quickstart workflow, and verifies ConfigMap creation and reconciliation. It removes the cluster and locally built test images after the run. Use `--engine terraform` for Terraform, or `--keep-cluster` to inspect the resulting resources. When keeping the cluster, use the printed kubeconfig, cluster name, and cleanup instructions from the [Kind suite guide](../tests/e2e/README.md).

## Validate the Kustomize baseline with an existing Argo installation

The base installation targets `platform-system` for stack resources and `argo-workflows` for execution. Verify your current Kubernetes context and these namespaces. The controller image must be accessible to the cluster, for example by loading the local image into your development Kind cluster. The base Kustomize image is `iacstack-controller:local`.

```bash
kubectl config current-context
kubectl get namespace argo-workflows
kubectl get crd workflows.argoproj.io workflowtemplates.argoproj.io
docker build -t iacstack-controller:local .
kind load docker-image iacstack-controller:local --name YOUR_DEVELOPMENT_CLUSTER
kubectl create namespace platform-system --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f config/crd/iacstack.yaml -f config/crd/approval.yaml -f config/crd/reconcile-request.yaml
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io \
  crd/iacstackapprovals.iacstack.io crd/iacstackreconcilerequests.iacstack.io --timeout=120s
kubectl apply -k config/controller
kubectl rollout status -n platform-system deployment/iacstack-controller --timeout=120s
```

For another cluster type, push your built image to a registry accessible to that cluster and set it in a Kustomize overlay. Use the same overlay to configure namespace and RoleBinding changes together. See [operations](operations.md) for configuration and upgrade behavior.

## Register a workflow

1. Install a compatible `WorkflowTemplate` and configure a dedicated workflow ServiceAccount with the permissions for the chosen target and state.
2. Register the template and ServiceAccount in [controller-config.yaml](../config/controller/controller-config.yaml) and apply the resulting controller configuration.
3. Create an `IaCStack` with `sourceRef` and the configured `spec.workflowRef.name`. The workflow must resolve and bind the source and report the execution result.
4. Check `kubectl -n platform-system get iacstack` and inspect the referenced Workflow in Argo.

The [execution contract](iacstack-execution-contract.md) defines the inputs, outputs, and authorization handshake. The [CLI guide](iacstack-execution-cli.md) shows how to publish them. The [governed test fixture](../tests/e2e/fixtures/governed/workflowtemplate.yaml) shows a complete staged workflow with plan, OPA, approval, authorization, apply, and verification. The [independent test workflow](../tests/e2e/run.py) shows an alternate integration with fewer stages. Their service and storage fixtures are provisioned by the Kind harness.

See [implementation architecture](implementation-architecture.md) and [testing](../tests/README.md) for the source checkout.
