---
title: EKS quickstart labs
linkTitle: EKS labs
description: Prepare an isolated EKS cluster and run three Terraform scenarios against AWS.
weight: 12
aliases: ["/docs/getting-started/eks/"]
---

Use an existing EKS cluster to try Terraform on AWS. Start with a direct security group apply, then see what approval and OPA add. Each scenario can run on its own.

[1. Direct apply]({{< relref "/docs/eks-labs/direct-apply" >}}) · [2. Manual approval]({{< relref "/docs/eks-labs/manual-approval" >}}) · [3. OPA governance]({{< relref "/docs/eks-labs/opa-governance" >}})

## 1. Check the prerequisites

- **A running sandbox EKS cluster** with Linux/amd64 nodes. [Create a cluster with AWS](https://docs.aws.amazon.com/eks/latest/userguide/create-cluster.html).
- **A private S3 bucket** in the cluster region for lab state and artifacts. [Create a bucket with AWS](https://docs.aws.amazon.com/AmazonS3/latest/userguide/create-bucket-overview.html).
- **EKS Pod Identity** available in the cluster. You associate IAM roles with pods in step 3. [Set up Pod Identity with AWS](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html).

Use Bash, curl, the AWS CLI, kubectl, Helm, and jq. These labs create real resources that can incur charges. Use a sandbox account and keep the state until [cleanup]({{< relref "/docs/eks-labs/cleanup" >}}) is complete.

## 2. Select your cluster and download the examples

Replace the cluster and bucket names. The commands use your AWS session region; if it is unset, set `AWS_REGION` to the cluster region. Confirm the account, context, and VPC before continuing. Keep the same terminal for the lab.

```bash
AWS_REGION=${AWS_REGION:-${AWS_DEFAULT_REGION:-$(aws configure get region)}}
: "${AWS_REGION:?Set AWS_REGION to the region of your EKS cluster}"
CLUSTER=your-existing-sandbox-cluster
BUCKET=your-existing-private-lab-bucket

aws eks update-kubeconfig --name "$CLUSTER" --region "$AWS_REGION" || exit 1
kubectl config current-context
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
VPC=$(aws eks describe-cluster --name "$CLUSTER" --region "$AWS_REGION" \
  --query cluster.resourcesVpcConfig.vpcId --output text)
printf 'Account: %s\nRegion: %s\nVPC: %s\nBucket: %s\n' "$ACCOUNT" "$AWS_REGION" "$VPC" "$BUCKET"
```

From a fresh directory, download the examples and render the lab settings:

```bash
{{< lab-assets "eks-lab" >}}
cd eks-lab
bash render.sh "$AWS_REGION" "$ACCOUNT" "$VPC" "$BUCKET" || exit 1
```

## 3. Prepare Argo and pod access

If Argo Workflows already watches `argo-workflows`, skip its installation:

```bash
helm upgrade --install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.18 \
  --namespace argo-workflows --create-namespace --wait --timeout 5m
```

Install the example ServiceAccounts and Kubernetes permissions:

```bash
kubectl wait --for=condition=Established \
  crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io \
  crd/workflowtaskresults.argoproj.io --timeout=120s
kubectl apply -f rendered/shared.yaml -f rendered/reviewer-rbac.yaml
kubectl -n argo-workflows create role iacstack-quickstart-results \
  --verb=create,patch --resource=workflowtaskresults.argoproj.io \
  --dry-run=client -o yaml | kubectl apply -f -
```

In `argo-workflows`, [associate an EKS role](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html) for each identity your scenario needs. Use the example JSON in `rendered/` as a starting point. Fill in the cluster and ServiceAccount names in `pod-trust.json`. The controller needs no AWS role.

| Lab | ServiceAccount | Example policy |
| --- | --- | --- |
| Direct and manual | `iacstack-aws-sg` | `sg-permissions.json` |
| OPA | `iacstack-opa-aws` | `opa-permissions.json` |
| To read HTML in manual and OPA | The Argo Server ServiceAccount | `reader-permissions.json` |

For the HTML reader, check the server ServiceAccount name with `kubectl -n argo-workflows get deployment argo-workflows-server -o jsonpath="{.spec.template.spec.serviceAccountName}"`.

## 4. Install the controller and lab workflows

Use a dedicated installation: these values register the lab aliases and replace any existing alias list.

```bash
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.1.0-alpha.2 --namespace platform-system --create-namespace \
  --values rendered/controller-values.yaml --wait --timeout 4m
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io --timeout=120s
kubectl apply --dry-run=server -k rendered &&
  kubectl apply -k rendered
kubectl -n argo-workflows get workflowtemplate \
  iacstack-direct-aws-sg iacstack-manual-aws-sg iacstack-governed-opa-aws
```

## 5. Open Argo

If you already have access to the Argo UI, reuse it. For a dedicated lab installation, set up token access and TLS:

```bash
helm upgrade argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm \
  --version 2.0.18 -n argo-workflows --reuse-values -f rendered/argo-values.yaml \
  --set server.secure=true --set 'server.authModes[0]=client' --wait
kubectl -n argo-workflows create token iacstack-reviewer --duration=1h
kubectl -n argo-workflows port-forward svc/argo-workflows-server 2746:2746
```

Open [https://localhost:2746](https://localhost:2746) with the short-lived token and select `argo-workflows`. For manual or OPA, if you just associated the report reader role with a running server, restart the Argo Server deployment before opening the reports.

[1. Direct apply]({{< relref "/docs/eks-labs/direct-apply" >}}) · [2. Manual approval]({{< relref "/docs/eks-labs/manual-approval" >}}) · [3. OPA governance]({{< relref "/docs/eks-labs/opa-governance" >}})

## How to read the lab files

Start with [`direct-stack.yaml`]({{< site-asset "examples/eks-lab/direct-stack.yaml" >}}) (the request) and [`workflows/direct.yaml`]({{< site-asset "examples/eks-lab/workflows/direct.yaml" >}}) (Validate → Plan → Apply). The [step YAML]({{< site-asset "examples/eks-lab/workflows/steps/direct.yaml" >}}) calls the [script]({{< site-asset "examples/eks-lab/scripts/security-group/plan.sh" >}}) that Kustomize mounts in the pod as a ConfigMap. Plan uses the native log.

The manual lab adds a pause and [the Plan Review HTML]({{< site-asset "examples/eks-lab/reports/plan-review.html" >}}). The third lab adds [a Rego policy]({{< site-asset "examples/eks-lab/policies/policy.rego" >}}) and a second HTML for the decision. These are example choices, separate from the [controller contract]({{< relref "/docs/reference/execution-contract" >}}).

[Customize Argo]({{< relref "/docs/argo-customization" >}}) · [Troubleshoot a run]({{< relref "/docs/operations/troubleshooting" >}}) · [Clean up the lab]({{< relref "/docs/eks-labs/cleanup" >}})
