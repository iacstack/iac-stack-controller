---
title: Tekton · platform setup
description: Prepare one manual approval Quickstart.
weight: 18
---

**v0.8.0** The platform prepares one profile at a time. The operator follows one of the three short guides.

[Kind / PVC]({{< relref "/docs/getting-started/tekton-kind" >}}) · [Kubernetes / StorageClass]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) · [EKS / S3]({{< relref "/docs/getting-started/tekton-eks" >}})

## Before starting {#tekton-before}

This is the platform-owner setup, not the three-step operator experience. On a first installation, allow time to prepare the runner image and kit. If a platform already provides a matching runner image, Git kit revision, Controller profile and private session, skip the local preparation and go directly to the matching Quickstart. Do not use an unqualified substitute for the lab runner.

## Prerequisites {#tekton-prereqs}

- Use Bash with `set -euo pipefail`, Git, jq, kubectl, Helm and the [0.8.0 plugin]({{< relref "/docs/getting-started/install-cli" >}}). Set `SRC` to the absolute path of the approved checkout containing these examples.
- Use an isolated cluster with Tekton Pipelines v1, TaskRun and CustomRun. The reference version is Tekton 1.18.0. For Kind run `kind create cluster --name tekton-lab --image kindest/node:v1.35.0` and check the `standard` class. For Kubernetes or EKS use the approved class on your existing cluster.
- Set `RUNNER_IMAGE` to a Linux/amd64 `registry/repo@sha256:…` digest with Python 3, Git, kubectl, iacstack 0.8.0 and OpenTofu 1.13.11 (PVC) or Terraform 1.17.2 (S3). Verify the digest on the node when using `kind load`.
- The unprivileged runner must be able to write to the PVCs and use POSIX locks. Ensure compatible pod and volume placement. The lab used file system group `10001`. Isolate the execution namespace. The runner creates an immutable review. The authorized operator reads that review and creates the approval.
- Set `KIT_URL` to a trusted Git HTTPS URL and `KIT_SHA` to a 40-character lowercase commit accessible to the pods. Keep credentials out of the URL. Set `SC` and choose `PROFILE=pvc` or `PROFILE=s3`.

If the platform supplied a profile, kit and private `SESSION` directory, use the provided variables and jump to your Quickstart. The kit and workflow use separate repositories. Set `LAB` to `$SRC/website/static/examples/tekton-lab`.

## Pin the release files {#tekton-pin}

Start in an empty directory. Pull the chart from GHCR. Copy the **controller** digest from the [release notes](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.0). The chart has a separate digest.

```bash
set -euo pipefail
git clone --depth 1 --branch v0.8.0 https://github.com/iacstack/iac-stack-controller.git controller
SRC="$PWD/controller"
LAB="$SRC/website/static/examples/tekton-lab"
CTRL_REPO=ghcr.io/iacstack/iacstack-controller
helm pull oci://ghcr.io/iacstack/charts/iacstack-controller --version 0.8.0
CHART="$PWD/iacstack-controller-0.8.0.tgz"
read -rp 'Controller digest (sha256:...): ' CTRL_DIGEST
[[ "$CTRL_DIGEST" =~ ^sha256:[a-f0-9]{64}$ ]]
kubectl get crd pipelines.tekton.dev pipelineruns.tekton.dev taskruns.tekton.dev customruns.tekton.dev
kubectl get storageclass
```

The base runners omit Python and kubectl. Use an approved runner with those tools. To reproduce the lab, the platform can build the `e2e-runner-opentofu` and `e2e-runner-terraform` targets from the [release Dockerfile](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/Dockerfile). These lab images are built locally and are outside the published package. Set `RUNNER_IMAGE` to the digest available to cluster nodes for the selected tool. Check access in the execution namespace.

## Kit repository contents {#tekton-kit}

The platform maintains the kit and both roots in a reviewed repository. To prepare a new revision, start in that empty repository with both tools installed. These examples come from the controller checkout. The generator supplies the backend.

```bash
LAB="$SRC/website/static/examples/tekton-lab"
mkdir workflow hello sg
cp "$SRC/examples/orchestration/v1/governed.py" .
cp "$SRC/examples/orchestration/v1/workflow/"{runner.py,policy.py} workflow/
jq -n --arg url "$KIT_URL" \
  '{quickstart:{repository:$url,modules:["hello","sg"],environment:"lab"}}' > workflow/platform.json
sed '/backend "local"/d' "$LAB/../kind-lab/pvc-module/main.tf" > hello/main.tf
sed '/backend "s3"/d;s/iacstack-lab-sg/iacstack-lab-manual-sg/g' \
  "$LAB/../eks-lab/terraform/security-group/main.tf" > sg/main.tf
tofu -chdir=hello init -backend=false -input=false
terraform -chdir=sg init -backend=false -input=false
git add governed.py workflow/{runner.py,policy.py,platform.json} {hello,sg}/{main.tf,.terraform.lock.hcl}
git diff --cached
```

After review, make only these files available through the platform Git process. Pin the same commit in the workflow and the intent. Exclude `.terraform`, plans, state and credentials. `hello` uses the Kubernetes provider 2.38.0. `sg` uses the public [security-group 4.13.0 module](https://github.com/terraform-aws-modules/terraform-aws-security-group/tree/v4.13.0) and hashicorp/aws 5.89.0.

## Install the profile {#tekton-profile}

On a fresh installation set `CHART` to the approved Helm package, `CTRL_REPO` to the controller repository and `CTRL_DIGEST` to its `sha256:…` digest. For an existing installation integrate these values in a reviewed change before submitting the intent. Only one native profile can serve a stack namespace. On the same EKS, finish Kubernetes before switching to S3. Preserve previous values for restoration.

```bash
set -euo pipefail
kubectl config current-context
LAB="$SRC/website/static/examples/tekton-lab"
SESSION=$(mktemp -d)
kubectl get storageclass "$SC"
case "$PROFILE" in
  pvc) kubectl create namespace iacstack-quickstart ;;
  s3) : ;;
  *) exit 1 ;;
esac
kubectl create namespace "tekton-$PROFILE"
helm install iacstack-controller "$CHART" -n platform-system --create-namespace \
  -f "$LAB/$PROFILE-values.yaml" --set image.repository="$CTRL_REPO",image.digest="$CTRL_DIGEST" --wait
sed "s/LAB_STORAGE_CLASS/$SC/g" "$LAB/$PROFILE-prereqs.yaml" > "$SESSION/prereqs.yaml"
kubectl create -f "$SESSION/prereqs.yaml"
```


## EKS/S3 only {#tekton-s3-prereqs}

For S3 supply `AWS_REGION`, `AWS_ACCOUNT_ID`, `VPC_ID` and `BUCKET`. Require a lab VPC, a private encrypted versioned bucket and no other `iacstack-lab-manual-sg` in the VPC. The platform associates a temporary role with `tekton-s3/qs-s3` through EKS Pod Identity. Restrict trust to the cluster, namespace and service account. Scope EC2 management to the lab group in the chosen VPC with `Project=iacstack-lab` and `Purpose=aws-sg-validation`. Use the reviewed templates below. The template region and account must match the session.

In `$LAB` replace the `LAB_*` markers in `trust.json`, `ec2.json` and `state.json` with verified values before using the templates. The runner can revoke default egress without granting rules. State uses `states/tekton-qs/`. Object deletion is limited to lockfiles.
