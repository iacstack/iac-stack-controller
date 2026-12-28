---
title: Tekton · platform setup
description: Prepare one manual approval Quickstart.
weight: 18
---

**v0.8.5** Start with the quickstart for your cluster. Each guide includes the steps below. Prepare the kit once if your platform does not already provide one.

[Kind / PVC]({{< relref "/docs/getting-started/tekton-kind" >}}) · [Kubernetes / StorageClass]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) · [EKS / S3]({{< relref "/docs/getting-started/tekton-eks" >}})

## What the platform provides {#tekton-before}

Use an isolated cluster. A Tekton-only cluster needs no Argo components. Keep the stack in `platform-system`. The execution namespace is `tekton-pvc` or `tekton-s3`. Install one native profile per stack namespace.

## Prerequisites {#tekton-prereqs}

Use the [v0.8.5 plugin]({{< relref "/docs/getting-started/install-cli" >}}) and a Linux/amd64 runner with Git, Python 3, kubectl, `iacstack` and OpenTofu 1.13.11 (PVC) or Terraform 1.17.2 (S3). The published base images lack Python and kubectl. Allow non-root writes and POSIX locks on the PVCs. The lab uses group `10001`. Check volume placement and restrict who can create Pods or read plan Secrets.

## Prepare a kit and runner once {#tekton-kit}

For a new kit, in a **separate terminal** start in an empty directory with Git, jq and just the tool for your lab (OpenTofu for PVC, Terraform for S3). Use a new empty HTTPS Git repository approved for the kit. The Pods must be able to fetch it without an interactive login or a redirect. Never embed credentials in the URL. The generator supplies the backend.

```bash
set -euo pipefail
read -rp 'Kit Git URL (HTTPS): ' KIT_URL
git clone --depth 1 --branch v0.8.5 https://github.com/iacstack/iac-stack-controller.git controller
SRC="$PWD/controller"
LAB="$SRC/website/static/examples/tekton-lab"
git clone "$KIT_URL" kit
cd kit
read -rp 'State backend (pvc/s3): ' BACKEND
case "$BACKEND" in
  pvc) MODULE=hello TOOL=tofu ;;
  s3)  MODULE=sg TOOL=terraform ;;
  *) exit 1 ;;
esac
mkdir workflow "$MODULE"
cp "$SRC/examples/orchestration/v1/governed.py" .
cp "$SRC/examples/orchestration/v1/workflow/"{runner.py,policy.py} workflow/
jq -n --arg url "$KIT_URL" --arg module "$MODULE" \
  '{quickstart:{repository:$url,modules:[$module],environment:"lab"}}' > workflow/platform.json
if [[ "$BACKEND" == pvc ]]; then
  sed '/backend "local"/d' "$LAB/../kind-lab/pvc-module/main.tf" > hello/main.tf
else
  sed '/backend "s3"/d;s/iacstack-lab-sg/iacstack-lab-manual-sg/g' \
    "$LAB/../eks-lab/terraform/security-group/main.tf" > sg/main.tf
fi
"$TOOL" -chdir="$MODULE" init -backend=false -input=false
git add governed.py workflow/{runner.py,policy.py,platform.json} "$MODULE"/{main.tf,.terraform.lock.hcl}
git diff --cached
cd ..
```

Review only the staged files in `kit`. Publish them through your platform's Git process. Exclude state, plans, credentials and `.terraform`. Use the full published commit for both scripts and module. The `quickstart` key in `workflow/platform.json` maps the intent to `hello` (PVC) or `sg` (S3).

For a lab runner, select `e2e-runner-opentofu` or `e2e-runner-terraform` in the [release Dockerfile](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/Dockerfile). Build from `controller` using the platform’s image process. These targets are outside the published distribution. Confirm nodes can pull the approved digest. Return to the quickstart with the repository URL, commit and image reference.

## Install Tekton Pipelines {#tekton-install}

Use this only on a fresh lab cluster. For an existing compatible installation, skip directly to the CRD checks.

```sh
set -e
curl -fsSL https://github.com/tektoncd/pipeline/releases/download/v1.18.0/release.yaml -o tekton-release-v1.18.0.yaml
printf '%s\n' '029c8400e42d0fcd4fc669140d382af1f1d8ae86202b710d6197ae22bd48be5f  tekton-release-v1.18.0.yaml' | sha256sum -c -
kubectl apply -f tekton-release-v1.18.0.yaml
kubectl -n tekton-pipelines wait --for=condition=Available deployment/tekton-pipelines-controller deployment/tekton-pipelines-webhook --timeout=5m
```

## Check the engine and pin the inputs {#tekton-pin}

Keep the same shell. Use the three platform values. The HTTPS repository contains the `workflow` scripts and approved module. Use a 40-character commit and an image ending in `@sha256:…`.

```bash
read -rp 'Kit Git URL (HTTPS): ' KIT_URL
read -rp 'Kit commit: ' KIT_SHA
read -rp 'Runner image (repo@sha256:...): ' RUNNER_IMAGE
[[ "$KIT_URL" =~ ^https://[a-zA-Z0-9.-]+/[a-zA-Z0-9._/-]+$ ]]
[[ "$KIT_SHA" =~ ^[a-f0-9]{40}$ ]]
[[ "$RUNNER_IMAGE" =~ @sha256:[a-f0-9]{64}$ ]]
SESSION=$(mktemp -d)
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/tekton-lab
curl -fsSL "$LAB/$PROFILE-stack.yaml" -o "$SESSION/intent.yaml"
```

## Install the controller profile {#tekton-profile}

For a fresh lab only. Confirm the namespaces belong exclusively to this test. The [release digest](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.5) pins the controller. Check the runner account, permissions and StorageClass before creating resources.

```bash
read -rp 'Controller v0.8.5 digest (sha256:...): ' CTRL_DIGEST
[[ "$CTRL_DIGEST" =~ ^sha256:[a-f0-9]{64}$ ]]
curl -fsSL "$LAB/$PROFILE-values.yaml" -o "$SESSION/values.yaml"
curl -fsSL "$LAB/$PROFILE-prereqs.yaml" | sed "s/LAB_STORAGE_CLASS/$SC/g" > "$SESSION/prereqs.yaml"
cat "$SESSION/values.yaml" "$SESSION/prereqs.yaml"
```

Proceed only in an empty lab. Wait for Helm to report `deployed`.

```bash
test "$(kubectl config current-context)" = "$CTX"
if [[ "$PROFILE" == pvc ]]; then kubectl create namespace iacstack-quickstart; fi
kubectl create namespace "tekton-$PROFILE"
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace \
  -f "$SESSION/values.yaml" --set-string image.digest="$CTRL_DIGEST" --wait --timeout 5m
kubectl create -f "$SESSION/prereqs.yaml"
```

## Give the runner access to the lab VPC and S3 {#tekton-s3-prereqs}

Only an authorized operator with IAM and PassRole may create a temporary role for `tekton-s3/qs-s3`. Review the rendered policies. Restrict trust to this cluster, namespace and account. The EC2 policy targets the lab VPC and tagged groups. S3 permits state access under `states/tekton-qs/` and deletion of lockfiles only.

```bash
ARN="arn:aws:eks:$AWS_REGION:$AWS_ACCOUNT_ID:cluster/$EKS_CLUSTER"
for policy in trust ec2 state; do
  curl -fsSL "$LAB/$policy.json" |
    sed -e "s|LAB_CLUSTER_ARN|$ARN|g" -e "s/LAB_CLUSTER_NAME/$EKS_CLUSTER/g" \
        -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_REGION/$AWS_REGION/g" \
        -e "s/LAB_VPC_ID/$VPC_ID/g" -e "s/LAB_STATE_BUCKET/$BUCKET/g" > "$SESSION/$policy.json"
  jq . "$SESSION/$policy.json"
done
```

Use `trust.json` for the role trust policy and `ec2.json` and `state.json` as its only permissions. Have the platform associate that role via EKS Pod Identity with session tags enabled. Check the association before submitting the stack. Expect one matching role.

```bash
ROLE_NAME="tekton-qs-$(date +%s)"
ROLE_ARN=$(aws iam create-role --role-name "$ROLE_NAME" --assume-role-policy-document "file://$SESSION/trust.json" --query Role.Arn --output text)
aws iam put-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2 --policy-document "file://$SESSION/ec2.json"
aws iam put-role-policy --role-name "$ROLE_NAME" --policy-name lab-state --policy-document "file://$SESSION/state.json"
ASSOC_ID=$(aws eks create-pod-identity-association --cluster-name "$EKS_CLUSTER" \
  --namespace tekton-s3 --service-account qs-s3 --role-arn "$ROLE_ARN" --query association.associationId --output text)
aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID" \
  --query 'association.[namespace,serviceAccount,roleArn,disableSessionTags]'
```
