# EKS Manual-first quickstart — consumer recipe under development

Status: **Engineering handoff and proposed consumer journey. Not a runnable released quickstart.** The v0.6.0 field exercise reached Validate/Plan/Waiting without HTML, script/root ConfigMaps or local preparation, but the gate was native Argo. The broader field session subsequently provisioned the resource with a legacy approval workaround. Managed approval, distributed CLI installation, minimum IAM and clean-client execution remain unqualified.

Keep this recipe as the acceptance target. After implementing and qualifying the assets, promote equivalent instructions into the English and Portuguese website EKS guide. Do not substitute a nonexistent release URL, a source build, a broad IAM fallback or a legacy Argo approval step.

## 0. Check the context and install the operator CLI

The user starts with an existing authorized EKS Auto Mode sandbox, Bash, AWS CLI, kubectl, Helm, curl and jq. No Git checkout or Go toolchain. The platform supplies the supported operator CLI installation command, checksum and version, using the exact accepted release. Verify `kubectl iacstack --help`. This is blocked on consumer distribution; do not promise Krew or a binary not published.

Read-only preflight for an AWS-generated EKS kubeconfig with an ARN cluster entry. Use the desired AWS profile in the same shell before running this block. If the entry is not an ARN, select/recreate the canonical AWS kubeconfig entry via the authorized access procedure instead of guessing account or region.

```bash
export AWS_PAGER=""
EKS_ARN=$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')
if [[ "$EKS_ARN" =~ ^arn:[^:]+:eks:([^:]+):([0-9]{12}):cluster/(.+)$ ]]; then
  export AWS_REGION="${BASH_REMATCH[1]}"
  export K8S_ACCOUNT_ID="${BASH_REMATCH[2]}"
  export EKS_CLUSTER="${BASH_REMATCH[3]}"
else
  printf 'Select the canonical EKS cluster context before proceeding.\n' >&2
  exit 1
fi
export AWS_ACCOUNT_ID="$(aws sts get-caller-identity --region "$AWS_REGION" --query Account --output text)"
test "$AWS_ACCOUNT_ID" = "$K8S_ACCOUNT_ID" || {
  printf 'AWS identity does not match the EKS account. Stop.\n' >&2
  exit 1
}
CLUSTER_JSON="$(aws eks describe-cluster --name "$EKS_CLUSTER" --region "$AWS_REGION" --output json)" || exit 1
test "$(jq -r '.cluster.arn' <<< "$CLUSTER_JSON")" = "$EKS_ARN" || exit 1
test "$(jq -r '.cluster.endpoint' <<< "$CLUSTER_JSON")" = "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" || exit 1
export LAB_VPC_ID="$(jq -er '.cluster.resourcesVpcConfig.vpcId | strings | select(length > 0)' <<< "$CLUSTER_JSON")" || exit 1
printf 'Cluster: %s | Region: %s | VPC: %s | Account: %s\n' "$EKS_CLUSTER" "$AWS_REGION" "$LAB_VPC_ID" "$AWS_ACCOUNT_ID"
```

Expected: a verified matching account, endpoint, region and VPC. No AWS resource was created. The same-account rule is deliberate for this lab, not a global restriction on cross-account architectures.

## 1. Create private state and artifact storage

Run only on the verified disposable sandbox. Choose a globally unique bucket name; protect public access, encrypt, use scoped prefixes and version state as required by the release contract. Example command sequence for the lab-owned bucket; record its name and owner for cleanup.

```bash
export IACSTACK_BUCKET="iacstack-lab-$AWS_ACCOUNT_ID-$(date +%s)"
aws s3 mb "s3://$IACSTACK_BUCKET" --region "$AWS_REGION" &&
  aws s3api put-public-access-block --bucket "$IACSTACK_BUCKET" --region "$AWS_REGION" \
    --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true &&
  aws s3api put-bucket-versioning --bucket "$IACSTACK_BUCKET" --region "$AWS_REGION" \
    --versioning-configuration Status=Enabled
```

Engineering must check the final backend uses native `use_lockfile=true` with the actual Terraform version and validate bucket encryption and retention. The state and artifacts may share a private bucket with separate scoped prefixes; they are different contracts. Never delete state merely to release a lock.

## 2. Install or reuse Argo

On a new sandbox, install the matching version; if Argo is already installed, verify its version and namespace instead of overwriting existing values.

```bash
helm upgrade --install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  --namespace argo-workflows --create-namespace --wait --timeout 5m
```

Expected: Argo is ready and all required Workflow/WorkflowTemplate/task result CRDs are established.

## 3. Configure the runner identity

**Blocked on the qualified bootstrap assets.** Provide the lab ServiceAccount `iacstack-aws-sg`, scoped workflow task result and claim RBAC, artifact repository ConfigMap and IAM trust/permissions. A dedicated artifact ConfigMap is acceptable; do not reintroduce script/root/report ConfigMaps. Use the exact claim protocol of the published integration, plus reading permissions for review artifacts. The runner uses its own Pod Identity; reviewer identities have separate read and decision RBAC. The Argo artifact reader needs its own authorized storage access if used.

The published minimum IAM policy must be tested with the final Pod Identity:
- S3 state read/write and prefix-scoped list.
- Native lockfile read/write/delete at the .tflock key; lock acquisition, contention and release.
- Argo artifact upload and authorized retrieval; delete only when required by retention/GC.
- Actual EC2 permissions used by the pinned security group module and provider for plan, tagging, changes and destroy. Scope resources/conditions where supported.
- Negative tests for access outside authorized scope; optional SSE-KMS permissions only for the required key.

The previous manual experiment attached AmazonS3FullAccess and AmazonEC2FullAccess. Those were lab workarounds, **not** a policy to publish or repeat. The final recipe must not use them.

## 4. Install controller and register the Manual alias

Use the exact qualified chart version and a dedicated controller installation. The example alias below is a target contract, not a verified final values file. The existing v0.6.0 chart registration uses the static `workflows` array; preserve all existing aliases on upgrades. Match every parameter mapping to the final template, especially approvalRequest, binding and authorization output. Confirm the actual claim protocol and managed capabilities.

```yaml
defaultWorkflow: manual-aws-sg
workflows:
  - name: manual-aws-sg
    namespace: argo-workflows
    templateRef:
      name: iacstack-manual-aws-sg
    serviceAccountName: iacstack-aws-sg
    contract:
      authorization: true
    parameters:
      input:
        intent: intent
      output:
        executionBinding: execution-binding
        executionProgress: execution-progress
        approvalRequest: approval-request
        authorizationRequest: authorization-request
        executionResult: execution-result
```

The final release must supply the complete versioned values or an inline Helm block and verify the controller and CRDs. Applying the native WorkflowTemplate alone does not register it.

## 5. Install the single WorkflowTemplate

**Blocked: the target `website/static/examples/eks-lab/quickstart-manual.yaml` does not exist in the current PR baseline.** Do not point at v0.6.0 and claim the file exists there. Engineering must consolidate `workflows/manual.yaml` and `workflows/steps/manual.yaml`, include the contract and retain saved-plan integrity across pods. Publish the exact manifest and verify its checksum. The final user downloads, inspects, renders explicit nonsecret lab inputs and applies that one versioned manifest. No `prepare.sh`, local Kustomize or checkout.

Checkout inside the trusted runner uses `git clone --depth 1 --sparse --branch <accepted-release-tag>` and only the required paths, with immutable content verification against the actual resolved revision. Checkout of the workflow support code is distinct from resolution of the stack's requested source. Do not remove checksum verification to get past a hardcoded digest mismatch; fix how the expected content and relative workspace path are derived.

Do not require HTML reports. Publish a private, sanitized review artifact bound to the exact saved plan and gate. A text artifact is sufficient; the binary plan remains protected. Plan/Apply workspace transfer, binding, authorization and technical claim must still work.

## 6. Submit the stack

After all prior prerequisites are qualified and installed, the intended request is one YAML. Render the known VPC value; the selected alias must actually be registered.

```bash
kubectl apply -f - <<EOF_STACK
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: manual-approval-security-group
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/terraform-aws-modules/terraform-aws-security-group.git
    path: examples/complete
    version: v4.13.0
  workflowRef:
    name: manual-aws-sg
  inputs:
    vpc_id: "$LAB_VPC_ID"
  lifecycle:
    deletionPolicy: Retain
EOF_STACK
```

## 7. Follow, review and decide

```bash
STACK=manual-approval-security-group
NS=platform-system
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step Terraform-Plan
kubectl iacstack plan "$STACK" -n "$NS"
```

Expected: Validate succeeds, Plan succeeds, gate waits when there are changes, no Apply yet. Use the actual step name if the final template differs. Verify `managedApproval: true`; `Waiting` alone is insufficient. Confirm the exact reviewed plan ID and required fields from the compatible managed gate; use the [snapshot-bound review contract](../managed-approval.md). The final command design is:

```bash
kubectl iacstack approve "$STACK" -n "$NS" --plan-id "$REVIEWED_ID"
# In a separate run, test rejection instead:
kubectl iacstack reject "$STACK" -n "$NS" --plan-id "$REVIEWED_ID"
```

Supply any template-required decision fields; never copy a placeholder ID or approve changed evidence. Test CLI artifact access from the clean client, including the actual Argo Server authentication or alternative supported transport. No patch to an internal Argo node is allowed in the acceptance path.

## 8. Verify and clean up

Check Apply results, stack readiness/Verified and the exact security group in the recorded VPC. Independently verify resource absence after rejection. Use the release's governed destroy flow, observe closure, verify deletion in AWS, and only then remove the stack, dedicated identity, storage and optional dedicated cluster. Retain and shared resources are explicit. Record exact versions, account/target assertions, workflow references and sanitized command output.

## Bugs and gates to close

| Priority | Issue | Required result |
| --- | --- | --- |
| P0 | Legacy v0.4.0 runner/template | Chart, runner, CRDs, CLI and manifest match the accepted release; RunRequest intent compatibility. |
| P0 | Local prepare/Kustomize/configmaps/HTML | One published WorkflowTemplate; checkout inside runner; review text artifacts and exact plan binding. |
| P0 | Hardcoded digest and /sg-root | Immutable checkout, correctly validated content, portable paths. |
| P0 | Missing claim permissions | Exact runner identity and least-privilege RBAC validated. |
| P0 | Legacy native gate | Managed approve/reject from CLI; wrong or stale ID and missing role fail safely. |
| P0 | CLI requires Go and wrapper | Installed consumer binary works on the clean machine. |
| P0 | Pager/account/region/IAM | Preflight blocks mismatch, tested scoped S3/lock/artifact/EC2 access. |
| P1 | Error summary and alias catalog | Actionable failed-step diagnostics; full values for static aliases and separate opt-in registry proposal. |

Run [documentation acceptance](../documentation-acceptance.md) against the exact published candidate. No local fixes or ad hoc patches are permitted during a clean consumer run. Kind and existing Kubernetes should mirror the consumer journey with environment-specific bootstrap only. Preserve Direct and OPA as separately qualified alternatives.
