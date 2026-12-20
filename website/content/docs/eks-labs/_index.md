---
title: EKS quickstart labs
linkTitle: EKS labs
description: Prepare an isolated EKS cluster and run three Terraform scenarios against AWS.
weight: 12
aliases: ["/docs/getting-started/eks/"]
toc_hide: true
hide_summary: true
---

[All hands-on labs]({{< relref "/docs/labs" >}})

## What you will try

Use an existing EKS cluster to try Terraform on AWS. Start with a direct security group apply, then see what approval and OPA add. Each scenario can run on its own.

For your first run, start with direct apply and [clean up the resource]({{< relref "/docs/eks-labs/cleanup" >}}) when you finish.

[1. Direct apply]({{< relref "/docs/eks-labs/direct-apply" >}}) · [2. Manual approval]({{< relref "/docs/eks-labs/manual-approval" >}}) · [3. OPA governance]({{< relref "/docs/eks-labs/opa-governance" >}})

## 1. Check the prerequisites

- **A running sandbox EKS cluster** with Linux/amd64 nodes. [Create a cluster with AWS](https://docs.aws.amazon.com/eks/latest/userguide/create-cluster.html).
- **A private S3 bucket** for lab state and artifacts. [Create a bucket](https://docs.aws.amazon.com/AmazonS3/latest/userguide/create-bucket-overview.html) · [How Terraform uses S3 for state and locking](https://developer.hashicorp.com/terraform/language/backend/s3).
- **EKS Pod Identity** available in the cluster. You associate IAM roles with pods in step 3. [Set up Pod Identity with AWS](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html).

Use Git, Bash, curl, the AWS CLI, kubectl, Helm, and jq. These labs create real resources that can incur charges. Use a sandbox account and keep the state until [cleanup]({{< relref "/docs/eks-labs/cleanup" >}}) is complete.

## 2. Download and prepare the examples

Select your AWS-generated EKS context in kubectl and use the AWS sandbox session. From an empty directory, download the examples and enter the existing cluster and bucket names:

```bash
{{< lab-assets "eks-lab" >}}
cd eks-lab
bash prepare.sh YOUR_CLUSTER_NAME YOUR_BUCKET_NAME || exit 1
```

The script verifies the context with AWS and creates `rendered/`. Review the context, account, VPC, and bucket it prints before continuing. Run lab commands from the `eks-lab` directory.

## 3. Prepare Argo and pod access

If Argo Workflows already watches `argo-workflows`, skip its installation:

```bash
helm upgrade --install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  --namespace argo-workflows --create-namespace --wait --timeout 5m
```

Install the example ServiceAccounts and Kubernetes permissions. [Argo RBAC](https://argo-workflows.readthedocs.io/en/release-3.7/workflow-rbac/) lets Pods publish results; the separate IAM role below grants AWS access:

```bash
kubectl wait --for=condition=Established \
  crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io \
  crd/workflowtaskresults.argoproj.io --timeout=120s
kubectl apply -f rendered/shared.yaml -f rendered/reviewer-rbac.yaml
kubectl -n argo-workflows create role iacstack-quickstart-results \
  --verb=create,patch --resource=workflowtaskresults.argoproj.io \
  --dry-run=client -o yaml | kubectl apply -f -
```

Create the IAM roles in the sandbox account, then use [EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html) to associate each role with the ServiceAccount listed below, in `argo-workflows`. Use the rendered policies as examples and fill in the trust relationship shown in [`pod-trust.json`]({{< site-asset "examples/eks-lab/pod-trust.json" >}}).

The alias in [`controller-values.yaml`]({{< site-asset "examples/eks-lab/controller-values.yaml" >}}) maps the stack request to a WorkflowTemplate (`templateRef.name`) and a ServiceAccount (`serviceAccountName`). Argo uses that account for the runner pod, which gets the IAM role's permissions. The controller does not use those permissions. See [which component does what]({{< relref "/docs/architecture" >}}).

| Lab | ServiceAccount | Example policy |
| --- | --- | --- |
| Direct and manual | `iacstack-aws-sg` | `sg-permissions.json` |
| OPA | `iacstack-opa-aws` | `opa-permissions.json` |
| To read HTML in manual and OPA | The Argo Server ServiceAccount | `reader-permissions.json` |

For the HTML reader, check the server ServiceAccount name with `kubectl -n argo-workflows get deployment argo-workflows-server -o jsonpath="{.spec.template.spec.serviceAccountName}"`.

## 4. Install the controller and lab workflows

Use a dedicated installation: these values register the lab aliases and replace the existing list. For other clusters or upgrades, see [Helm installation]({{< relref "/docs/getting-started/helm" >}}) and [chart lifecycle]({{< relref "/docs/operations/helm-lifecycle" >}}).

```bash
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.1.1 --namespace platform-system --create-namespace \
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
  --version 2.0.20 -n argo-workflows --reuse-values -f rendered/argo-values.yaml \
  --set server.secure=true --set 'server.authModes[0]=client' --wait
kubectl -n argo-workflows create token iacstack-reviewer --duration=1h
kubectl -n argo-workflows port-forward svc/argo-workflows-server 2746:2746
```

Open [https://localhost:2746](https://localhost:2746) with the short-lived token and select `argo-workflows`. For manual or OPA, if you just associated the report reader role with a running server, restart the Argo Server deployment before opening the reports.

[1. Direct apply]({{< relref "/docs/eks-labs/direct-apply" >}}) · [2. Manual approval]({{< relref "/docs/eks-labs/manual-approval" >}}) · [3. OPA governance]({{< relref "/docs/eks-labs/opa-governance" >}})

## Where to edit {#how-to-read-the-lab-files}

- **Request and inputs:** [`direct-stack.yaml`]({{< site-asset "examples/eks-lab/direct-stack.yaml" >}}), under `spec.inputs` and `spec.workflowRef.name`. Find the fields in the [API reference]({{< relref "/docs/reference/iacstack-api" >}}).
- **Alias, identity, and outputs:** [`controller-values.yaml`]({{< site-asset "examples/eks-lab/controller-values.yaml" >}}). Preserve the [execution contract]({{< relref "/docs/reference/execution-contract" >}}) when editing outputs.
- **Workflow and steps:** [`workflows/direct.yaml`]({{< site-asset "examples/eks-lab/workflows/direct.yaml" >}}) defines the sequence; [`workflows/steps/direct.yaml`]({{< site-asset "examples/eks-lab/workflows/steps/direct.yaml" >}}) selects the runner image and calls the [plan script]({{< site-asset "examples/eks-lab/scripts/security-group/plan.sh" >}}). See the [Argo WorkflowTemplate guide](https://argo-workflows.readthedocs.io/en/latest/workflow-templates/) to write your own.

The manual lab adds a pause and an [HTML review]({{< site-asset "examples/eks-lab/reports/plan-review.html" >}}). In the OPA lab, the [Rego policy]({{< site-asset "examples/eks-lab/policies/policy.rego" >}}) decides how to proceed. See [How it works]({{< relref "/docs/how-it-works" >}}) for how these pieces fit together.

[Customize Argo]({{< relref "/docs/argo-customization" >}}) · [Troubleshoot a run]({{< relref "/docs/operations/troubleshooting" >}}) · [Clean up the lab]({{< relref "/docs/eks-labs/cleanup" >}})
