# Managed approval from the terminal (development)

This is opt-in for the next alpha. It is not a feature of the current published chart. It adds an operator-facing decision without moving the pipeline, storage, or policy into the controller.

## Components

1. The workflow renders a reviewable file from the saved plan and declares it as an Argo output artifact. The Argo executor writes it to the installation's artifact repository. The Argo Server needs read access, and the operator does not need backend credentials. Use a private repository and choose retention past the review deadline. The file can contain infrastructure information; do not use a public bucket.
2. The workflow invokes `iacstack approval request --plan-id ID --artifact NAME --ttl 24h`. The ID in the reference recipes is the existing technical authorization token: a digest of the exact saved plan, source revision, binding, intent and engine. The CLI emits the envelope to `/tmp/iacstack-approval-request`; it does not upload the artifact. The workflow must publish that envelope as the configured global output and also pass it unchanged into the intended Suspend node as the `iacstack-approval-request` input. The node has supplied outputs named `approval` and one for each declared required field. Use `Reject` for the native timeout default.
3. The controller records the matching Workflow UID, gate node ID, review artifact node/name, deadline, plan ID and expected fields in stack status. It refuses ambiguous matches. Do not use offloaded or compressed node status for this version of managed approval; the adapter cannot resolve those nodes. Legacy aliases are unchanged. Start with one managed gate per execution.
4. The operator uses their Kubernetes identity to create an immutable `IaCStackApproval`. The controller checks the current execution and atomically reserves one decision in stack status, then updates only the matching Argo node with resource-version checks. Technical authorization still requires the same approved plan and a verified delivery before expiry. Merely resuming the workflow without a matching accepted approval does not grant a claim. Direct/auto decisions and policy denials do not need an approval resource.

## Try it

Use the controller, runner, and CRDs from the same development revision. Start with the explicit [manual WorkflowTemplate](../examples/composable-pipeline/manual/workflow.yaml). The OPA and combined labs can use the same optional gate. In the selected workflow:

1. Set the workflow argument `approval-mode` to `managed`. Set `approval-ttl` if you want a shorter timeout for a test. The manifest already maps the request to the precise Suspend node.
2. In the `plan` template, set `PUBLISH_REVIEW` to `"true"`. Declare the saved text file as an output alongside `outputs.parameters`:

   ```yaml
   artifacts:
     - name: plan-review-text
       path: /tmp/plan.txt
       archive: {none: {}}
   ```

3. If a change ticket is required, set `require-chg` to `"true"` and add `{name: chg, default: ""}` to the `approval` template's inputs and `{name: chg, valueFrom: {supplied: {}, default: ""}}` to its outputs. Leave both off when CHG is optional; undeclared decision fields are rejected.
4. Configure the private Argo artifact repository and run `kubectl apply -k examples/composable-pipeline`. The application does not provision storage. Use the checked-in `controller-values.yaml`; its managed-capable aliases map the global request. Apply updated CRDs separately when upgrading Helm.

The native mode remains the default. Argo's `resume` is not approval for a managed gate.

Give reviewers permission to read relevant stacks and Workflows (Argo Server in client auth mode), and grant only decision-makers `create` on `iacstackapprovals.iacstack.io` in the stack namespace. This implementation scopes decision authority by namespace; use separate namespaces for different approval groups. Submitting a decision needs stack read and approval create permissions; it does not require Workflow access. Do not give approvers write permission on Workflows or stack status, or update/delete permission on decisions. Enable Kubernetes API audit logging on decision creates if actor attribution is required. An approver cannot supply a trusted `approvedBy` field. Record lifecycle is platform-owned; invalid deterministic records can be removed by a platform administrator before a valid decision is accepted.

Read the stack status once and review its Plan ID. This command returns the artifact route, not the file or any credential:

```bash
kubectl -n platform-system get iacstack compose-manual -o json |
  iacstack approval plan-path
```

Use a trusted HTTPS Argo Server URL and a short-lived token from your Kubernetes authentication setup. For a single command, install the example executable `kubectl-iacstack` alongside the CLI, and set `IACSTACK_ARGO_URL` and `IACSTACK_ARGO_TOKEN` for the read command.

```bash
kubectl iacstack plan compose-manual -n platform-system
kubectl iacstack approve compose-manual -n platform-system --plan-id "$REVIEWED_ID" --field chg=CHG00042
kubectl -n platform-system get iacstack compose-manual -w
```

If the workflow does not require CHG, omit `--field`. A rejection does not require a CHG. Watch the stack for the current phase and final condition. A Kubernetes create response confirms the decision record was submitted, not that the Apply succeeded.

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
