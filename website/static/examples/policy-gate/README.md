# IaC Policy Gate: WorkflowTemplate → alias → IaCStack

Start with the integration guide: https://iacstack.io/docs/tutorials/policy-gate/ or https://iacstack.io/pt-br/docs/tutorials/policy-gate/.

1. Read `workflow-terraform.yaml` or `workflow-opentofu.yaml`; their execution flow is identical.
2. Register the matching item from `controller-values.yaml` alongside your existing aliases. Use `executionBinding`, `executionProgress`, `authorizationRequest`, `executionResult`; keep `intent` as the input.
3. Apply `stack-terraform.yaml` or `stack-opentofu.yaml`. Allow creates an owned ConfigMap, an update asks for explicit native Argo approval, and an empty owner returns Deny. Error, invalid decision, Deny or rejection never reaches apply. NoChanges has no apply.

The complete YAML uses named small scripts and applies one saved plan after authorization/claim. `wait-for-review.sh` is a Bash convenience that waits for the current attempt's suspended node. No renderer or Python is needed to use this bundle. CLI v0.4.0 writes fixed output filenames; the YAML maps those files to the configured Argo names independently.

Runner/Kind/RBAC preparation and cleanup are optional setup: https://iacstack.io/docs/tutorials/policy-gate-setup/ or https://iacstack.io/pt-br/docs/tutorials/policy-gate-setup/. The builder consumes published v0.4.0 runners and a verified Gate v1.1.0 binary without publishing an image. Use a fresh owned run, exclusive kubeconfig and Linux/amd64. No AWS is used. Preserve source, state and credentials outside the website/Git.

The module Git revision and the example/image revision are separate identities. This is a learning example with native Argo approval, not the reinforced RFC-001 evidence or production security profile. Continue with the workflow security guide when adapting it for a team.
