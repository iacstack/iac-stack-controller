# Managed approval from the terminal

Managed approval is opt-in in v0.5.0. Native Argo approval remains available and is a separate workflow mode. It adds an operator-facing decision without moving the pipeline, storage, or policy into the controller.

## Choose the evidence transport

The v0.7 candidate's Manual PVC guides use a bounded review embedded in the Argo Workflow. Everyone able to read that Workflow can see the review. Protect the saved plan separately. External Argo artifacts can require a trusted HTTPS endpoint and token. The [Tekton profile](design/rfc-010-tekton-task-roles.md) binds a separate immutable Secret to the plan producer. Give the reader access only to the specific review object. A reader without that permission must stop.

For a marked Pipeline, only RequireApproval can execute the contractual CustomRun. A skipped gate or a positive native condition without the delivered decision cannot release apply. Allow still needs a technical grant and effective claim. A task author can bypass runner controls if allowed to run arbitrary privileged code. Restrict publication and credentials before onboarding consumers.

## Argo external artifact components

1. The workflow renders a reviewable file from the saved plan and declares it as an Argo output artifact. The Argo executor writes it to the installation's artifact repository. The Argo Server needs read access, and the operator does not need backend credentials. Use a private repository and choose retention past the review deadline. The file can contain infrastructure information; do not use a public bucket.
2. The workflow invokes `iacstack approval request --plan-id ID --artifact NAME --ttl 24h`. The ID in the reference recipes is the existing technical authorization token: a digest of the exact saved plan, source revision, binding, intent and engine. The CLI emits the envelope to `/tmp/iacstack-approval-request`; it does not upload the artifact. The workflow must publish that envelope as the configured global output and also pass it unchanged into the intended Suspend node as the `iacstack-approval-request` input. The node has supplied outputs named `approval` and one for each declared required field. Use `Reject` for the native timeout default.
3. The controller records the matching Workflow UID, gate node ID, review artifact node/name, deadline, plan ID and expected fields in stack status. It refuses ambiguous matches. Do not use offloaded or compressed node status for this version of managed approval; the adapter cannot resolve those nodes. Legacy aliases are unchanged. Start with one managed gate per execution.
4. The operator uses their Kubernetes identity to create an immutable `IaCStackApproval`. The controller checks the current execution and atomically reserves one decision in stack status, then updates only the matching Argo node with resource-version checks. Technical authorization still requires the same approved plan and a verified delivery before expiry. Merely resuming the workflow without a matching accepted approval does not grant a claim. Direct/auto decisions and policy denials do not need an approval resource.

## Try it

Use the v0.5.0 controller, runner, CRDs, and host CLI together. This is a configuration reference for an existing cluster with Argo Workflows, not the native approval quickstart. Start with the explicit [manual WorkflowTemplate](../examples/composable-pipeline/manual/workflow.yaml). The OPA and combined labs can use the same optional gate. In the selected workflow:

1. In the manual WorkflowTemplate, set `runner-image` to `ghcr.io/iacstack/iacstack-runner-opentofu:v0.5.0` and `approval-mode` to `managed`. Set `approval-ttl` if you want a shorter timeout for a test. The manifest already maps the request to the precise Suspend node.
2. In the `plan` template, set `PUBLISH_REVIEW` to `"true"`. Declare the saved text file as an output alongside `outputs.parameters`:

   ```yaml
   artifacts:
     - name: plan-review-text
       path: /tmp/plan.txt
       archive: {none: {}}
   ```

3. If a change ticket is required, set `require-chg` to `"true"` and add `{name: chg, default: ""}` to the `approval` template's inputs and `{name: chg, valueFrom: {supplied: {}, default: ""}}` to its outputs. Leave both off when CHG is optional; undeclared decision fields are rejected.
4. Configure the private Argo artifact repository and run `kubectl apply -k examples/composable-pipeline`. The application does not provision storage. Install chart `0.5.0` with the checked-in `examples/composable-pipeline/controller-values.yaml`; its managed-capable aliases map the global request. Apply updates to CRDs separately when upgrading Helm. After the controller and templates are ready, apply `examples/composable-pipeline/manual/stack.yaml` to create the example stack.

The native mode remains the default. Argo's `resume` is not approval for a managed gate.

Give reviewers permission to read relevant stacks and Workflows (Argo Server in client auth mode), and grant only decision-makers `create` on `iacstackapprovals.iacstack.io` in the stack namespace. This implementation scopes decision authority by namespace; use separate namespaces for different approval groups. Submitting a decision needs stack read and approval create permissions; it does not require Workflow access. Do not give approvers write permission on Workflows or stack status, or update/delete permission on decisions. Enable Kubernetes API audit logging on decision creates if actor attribution is required. An approver cannot supply a trusted `approvedBy` field. Record lifecycle is platform-owned; invalid deterministic records can be removed by a platform administrator before a valid decision is accepted.

To use the v0.5.0 operational CLI, build the host binary and install the wrapper from the matching release tag, with the Go version in `go.mod`:

```bash
git clone --depth 1 --branch v0.5.0 https://github.com/iacstack/iac-stack-controller.git iacstack-v0.5.0
cd iacstack-v0.5.0
mkdir -p "$HOME/.local/bin"
go build -o "$HOME/.local/bin/iacstack" ./cmd/iacstack
install -m 0755 examples/composable-pipeline/kubectl-iacstack "$HOME/.local/bin/kubectl-iacstack"
export PATH="$HOME/.local/bin:$PATH"
```

Set `IACSTACK_ARGO_URL` to the trusted HTTPS Argo Server endpoint and `IACSTACK_ARGO_TOKEN` to a short-lived token from your Kubernetes authentication setup.

Take one snapshot of the pending approval. Read its plan ID and use that same snapshot to open the review artifact.

```bash
SNAPSHOT="$(kubectl -n platform-system get iacstack compose-manual -o json)"
REVIEWED_ID="$(jq -er 'select(.status.execution.approval.pending == true) | .status.execution.approval.planID | strings | select(length > 0)' <<< "$SNAPSHOT")"
printf 'Plan ID: %s\n' "$REVIEWED_ID"
```

```bash
ARTIFACT_PATH="$(iacstack approval plan-path <<< "$SNAPSHOT")" &&
  printf 'Authorization: Bearer %s\n' "$IACSTACK_ARGO_TOKEN" |
    curl -fsS --proto '=https' -H @- "${IACSTACK_ARGO_URL%/}$ARTIFACT_PATH"
```

Only after reviewing the returned plan, approve its ID. Restart the review if the plan changed. If the workflow explicitly requires CHG, add `--field chg=CHG00042`. Rejection does not require CHG.

```bash
kubectl iacstack approve compose-manual -n platform-system --plan-id "$REVIEWED_ID"
kubectl -n platform-system get iacstack compose-manual -w
```

A Kubernetes create response confirms the decision was submitted, not that Apply succeeded. Watch the current phase and final condition. For a quick read of the current plan (not a substitute for binding a decision to a reviewed snapshot), use `kubectl iacstack plan compose-manual -n platform-system`.

## Inspect any workflow step

The stack name identifies the execution. Use `-n` or `--namespace` to override the current Kubernetes context's namespace. The plugin does not need the name of a workflow or Pod to begin.

```bash
kubectl get iacstack compose-manual -n platform-system
kubectl iacstack steps compose-manual -n platform-system
kubectl iacstack logs compose-manual -n platform-system --step team-check
kubectl iacstack artifacts compose-manual -n platform-system
kubectl iacstack artifacts compose-manual -n platform-system --step team-check
kubectl iacstack artifacts compose-manual -n platform-system --step team-check --artifact team-report
```

The log command reads Kubernetes Pod logs using the caller's RBAC; grant scoped Pod and Pod-log read access only if required. For longer-lived review, the custom step writes a file and declares a named Argo output. For example, a step called `team-check` can publish an arbitrary text report:

```yaml
outputs:
  artifacts:
    - name: team-report
      path: /tmp/team-report.txt
      archive: {none: {}}
```

Artifact reads require Workflow read access. The Argo Server reads storage using its own identity and returns the authorized, retained artifact to the operator. Operators do not need S3 credentials. A private storage location is not a substitute for deciding which outputs to publish: never declare a sensitive saved Apply input as a review artifact. If multiple attempts share a step name, use its exact `--node` ID from `steps`. Reading any output is separate from handing in a decision; `plan` remains a shortcut for the plan linked to the pending gate.

The test workflow exercises Terraform and OpenTofu on disposable Kind clusters. It checks artifact access after deleting the Plan Pod, Kubernetes RBAC, wrong-plan and expired decisions, approval and rejection, and all five example pipelines.

**Next step:** [Reuse your existing modules and scripts](https://iacstack.io/docs/tutorials/bring-your-own/) without handing ownership of the same state to two pipelines.

## Experimental Tekton transport

The [development adapter](design/rfc-007-tekton-engine.md) represents the human wait with a CustomRun. There is still one IaCStackApproval per gate and plan. The same manager validates and delivers the decision before rechecking eligibility for the independent technical claim. See the [reference profile](../examples/tekton/README.md) for private evidence and required permissions.

## Development preview integrity

A registered alias can require `contract.reviewDigest: true`. During rollout keep legacy aliases separate. A missing preview on a legacy integration has no independent sanitized-byte proof. Never display a verified badge for it. In the opt-in contract a missing or malformed preview blocks review and approval.

The trusted producer sanitizes once, publishes those exact unarchived bytes to an immutable private location, and supplies `iacstack approval request --review-file PATH` together with the normal plan ID, artifact and TTL and the native `IACSTACK_WORKFLOW_UID`. Keep stable line endings and reject truncation. The preview includes `sha256`, `size`, `mediaType: text/plain` and `workflowUID`. Its digest is independent of the binary saved plan and of its authorization token. The gate pins planID, execution, gate node and producing node. The controller revalidates the binding and requires `spec.reviewDigest` on Approve. Rejection can still prevent a write if the report is unavailable.

Use `kubectl iacstack plan` before approval. The CLI checks the bytes again against the same gate snapshot before submitting a decision. This requires native evidence reads and access to that artifact. Argo uses the exact artifact node and a trusted HTTPS server. The legacy Argo recipes do not opt in automatically. Mount the same sanitized file in the request step and set `IACSTACK_REVIEW_FILE` and `IACSTACK_WORKFLOW_UID`. Tekton checks the immutable Secret UID, annotations, plan TaskRun and bytes. Other clients must verify the same binding before rendering or deciding. The controller never reads the private payload. A client that merely echoes a public digest cannot prove a human read the report. Protect decision creation and artifact replacement through RBAC and admission.
