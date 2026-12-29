# OnDemand local Day-2 recipe

This reference requires the v0.8.5 Controller/CLI and Argo watching `day2-operations`. No AWS, Terraform state, Policy Gate or new product service is involved. An enrolled ConfigMap represents a local agent: install changes `data.agent` to installed; verify only reads it.

## Optional setup

Use dedicated `day2-operations` and `day2-targets` namespaces. The runner must include Bash, jq, sha256sum, kubectl and the matching v0.8.5 iacstack CLI. The ordinary Terraform/OpenTofu runners do not include kubectl. Bring your team's image with those tools; select it explicitly and preserve dependency notices/source obligations. This custom image is separate from the ordinary published runners.

```bash
set -euo pipefail
RUNNER_IMAGE=YOUR_TRUSTED_DAY2_RUNNER_IMAGE
[[ "$RUNNER_IMAGE" =~ ^[A-Za-z0-9][A-Za-z0-9._/@:-]+$ ]]
docker run --rm --entrypoint bash "$RUNNER_IMAGE" -euc \
  'command -v jq kubectl sha256sum >/dev/null; iacstack kubectl run --help >/dev/null'
kubectl apply -f setup.yaml
sed "s|REPLACE_WITH_RUNNER_IMAGE|$RUNNER_IMAGE|g" workflow.yaml > workflow-installed.yaml
kubectl apply -f workflow-installed.yaml
```

For an isolated Kind run, load that exact local tagged image into the run's dedicated cluster first; no Never pull-policy is required. The reference YAML uses the normal IfNotPresent default. Setup initializes the two target states; do not reapply it to reset an active experiment.

## Register and use

Add the entry in `controller-values.yaml` to your installation's full workflows list and apply your usual Helm configuration. That file is a snippet, not a replacement for global values or other aliases. Preserve two replicas and watchAllNamespaces=true defaults. A namespace-restricted install must explicitly watch the stack namespace and use suitable workflow RBAC.

```bash
kubectl apply -f stack.yaml # Idle; no workflow is started by creation or editing.
kubectl iacstack run local-day2 --name install-a -n day2-operations \
  --input instance_id=local-a --input operation=install
kubectl iacstack request install-a -n day2-operations -o json
kubectl iacstack requests -n day2-operations --stack local-day2
kubectl -n day2-targets get configmap local-a -o jsonpath='{.data.agent}{"\n"}'
```

Wait for the request phase Succeeded before checking installed. The submission response is not acceptance, approval or successful execution. Reuse the same request name only for the same immutable payload and preconditions; do not create a second name after an ambiguous outcome without investigating the first. A new verify request without overrides uses base inputs (local-a/verify), never the previous target's overrides.

## Boundaries and cleanup

The workflow validates the fixed domain, enrollment and target UID, saves its non-sensitive action context, requests authorization for that context's digest, claims the matching attempt, and patches with UID/resourceVersion tests. Verify-uninstalled, invalid input, missing enrollment and stale context fail before mutation. Read-only/no-op success publishes NoChanges; an actual verified install publishes Verified. Request status does not establish whole-stack convergence.

This learning example has no human approval step. A request is not business approval; teams that need it must add their governed review before authorization. The trusted runner reads local-day2 and creates IaCStackClaims in day2-operations. Argo checks out the external scripts as a Git input at a fixed commit. Allow access to the project repository. No requester role is installed: maintainers submit requests, and delegated target authorization requires an explicit boundary. See `docs/run-request-api.md` and the secure-workflows guide.

Remove only these example namespaces after all attempts have finished, or use the dedicated lab cluster's normal teardown. Deleting the stack alone retains the ConfigMaps. Keep any request evidence needed by your retention policy.

Project-owned example: [Apache-2.0](LICENSE), with [scope notice](NOTICE). External tools retain their own terms.
