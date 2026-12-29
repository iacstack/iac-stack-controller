# Composable pipeline labs (development)

The four authorized profiles use ControllerClaimV1. The runner reads the named stacks and creates IaCStackClaims in the stack namespace. Keep this namespace dedicated to the exercise. The direct profile deliberately demonstrates execution without that handshake.

Start with [direct/workflow.yaml](direct/workflow.yaml), then compare the
[manual](manual/workflow.yaml), [OPA](opa/workflow.yaml),
[Checkov](checkov/workflow.yaml), and [combined](combined/workflow.yaml) examples.
Read `spec.templates` starting at `pipeline`. Each file owns its sequence,
conditions, inputs, outputs, and local templates. The lab tour in the
[documentation preview](../../website/README.md#preview-the-next-alpha-without-opening-a-pr)
shows where to add a step.

- `<lab>/stack.yaml` selects an alias in `controller-values.yaml`.
- `scripts/` has separate Validate, Plan, Apply, OPA, and Checkov entry points.
  `authorize.sh` only requests technical authorization. The WorkflowTemplate
  decides when that step runs. `helpers/` holds execution context, backend, and
  authentication code shared between steps.
- `kustomization.yaml` packages scripts, policy and settings into immutable
  ConfigMaps and applies the checked-in workflows and runner RBAC. It does not
  choose or generate steps. Keep ConfigMap revisions used by in-flight runs.
- `policy/` defines optional Rego profiles. Only the workflow maintainer
  selects them, not IaCStack inputs.
- `settings.env` defaults to OpenTofu and the Kubernetes state backend. For
  Terraform, also set the WorkflowTemplate runner image. For S3, use
  `IACSTACK_BACKEND=s3` and set the bucket, region and prefix before first use.
  Do not switch the backend of an existing stack. The runner uses ambient
  identity or the configured optional role chain.

In a disposable cluster set up with the [Kind quickstart](../../website/content/docs/getting-started/quickstart.md),
install the development CRDs, controller and runner. Use `controller-values.yaml`
for the development chart, then run:

```bash
kubectl apply -k examples/composable-pipeline
kubectl apply -f examples/composable-pipeline/direct/stack.yaml
kubectl -n platform-system get iacstack compose-direct -w
```

The manual example uses a native Argo pause by default. To opt into approval
through Kubernetes, edit the workflow as described in the
[terminal guide](../../docs/managed-approval.md). A private Argo artifact
repository is separate from the state backend and is needed only for published
review artifacts. An optional HTML report is produced by setting
`REPORT_ENABLED` and declaring `plan-review` from `/tmp/plan.html` in the Plan
template outputs.

With Python, PyYAML, kubectl, and optionally the Argo and OPA CLIs installed,
verify the YAML and supporting scripts locally:

```bash
python3 examples/composable-pipeline/tests/verify.py
kubectl kustomize examples/composable-pipeline > /tmp/iacstack-workflows.yaml
argo lint --offline --kinds workflowtemplates /tmp/iacstack-workflows.yaml
opa test --fail-on-empty examples/composable-pipeline/policy
```
