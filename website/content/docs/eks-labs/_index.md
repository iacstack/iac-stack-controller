---
title: EKS quickstart labs
weight: 15
---

You will create a security group with Terraform and follow the run in Argo. An **IaCStack** is the request you submit to Kubernetes. The **controller** reads the request, selects its workflow and tracks the attempt. **Argo** runs the steps. The **runner** is the pod where Terraform plans and applies the AWS change.

[1. Apply a security group directly]({{< relref "/docs/eks-labs/direct-apply" >}}) · [2. Apply with approval]({{< relref "/docs/eks-labs/manual-approval" >}}) · [3. Govern with OPA]({{< relref "/docs/eks-labs/opa-governance" >}})

Each scenario needs only the setup on this page. Run them in order to compare the flows, or jump to the one you want to try. The runner and controller versions stay the same; each stack picks a different recipe.

## How to read the lab files

Open `website/static/examples/eks-lab/` in the repository. Follow one security group request through these files in the order the pieces connect.

| Open | Find | What it tells you |
|---|---|---|
| [direct-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/direct-stack.yaml) | `spec.workflowRef.name` | The stack asks for the `direct-aws-sg` alias and passes `vpc_id` to the module. For the approval lab, `manual-stack.yaml` selects `manual-aws-sg` instead. |
| [controller-values.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/controller-values.yaml) | `workflows[].templateRef.name` | The alias registration points to iacstack-direct-aws-sg in argo-workflows and selects its executor service account. |
| [sg-workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/sg-workflow.yaml) | `entrypoint: pipeline` | The file registers two independent WorkflowTemplates, one direct and one manual. Its internal template named pipeline lists the steps and their conditions. Each step is implemented in the same file under spec.templates. |
| [shared.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/shared.yaml) | `report.jq` | This filter renders Plan Review in all three scenarios and decision HTML only in the OPA scenario. |

When you submit an IaCStack, the controller creates a **Workflow** for that attempt. Open that object in Argo. To understand why a node ran or was skipped, look up its name in the **WorkflowTemplate** under the pipeline template’s steps. To find the current attempt from the stack, read `status.execution.workflow`.

> If you previously ran the lab with the `governed-aws-sg` alias, clean up those stacks with the previous manifests before replacing the aliases. These steps assume a fresh lab.

## 1. Prepare a lab cluster

Use a sandbox account in us-east-1, an authorized AWS session, AWS CLI v2, kubectl, Helm, Git, jq and Bash. The examples create real resources and EKS incurs charges. To create a disposable cluster from scratch with eksctl, use:

```bash
export AWS_REGION=us-east-1 CLUSTER=iacstack-lab
aws sts get-caller-identity
# Optional: create a new sandbox cluster
eksctl create cluster --name "$CLUSTER" --region "$AWS_REGION" --managed --nodes 1 --node-type m5.large
aws eks update-kubeconfig --name "$CLUSTER" --region "$AWS_REGION"
kubectl get nodes
```

For an existing cluster set CLUSTER to its name. Keep that EKS context for all three exercises.

On a dedicated EKS cluster with Linux/amd64 nodes follow [Amazon EKS integration]({{< relref "/docs/getting-started/eks" >}}) and complete [Install with Helm]({{< relref "/docs/getting-started/helm" >}}) through the first completed workflow. This installs the CRDs, controller, Argo, namespace and result Role.

## 2. Prepare state and render the files

Copy the examples to a working directory. Choose a private lab bucket with versioning, encryption and public access blocking. The bucket uses states/ for state and locking and artifacts/ for private workspaces and HTML. Create it if needed.

The default ref pins the manifests to the revision used in this guide with controller and runner version `0.1.0-alpha.2`. To try a PR before merge, set `LAB_EXAMPLES_REF` to its branch. Start in a fresh directory and stop if checkout fails.

```bash
git clone --no-checkout https://github.com/iacstack/iac-stack-controller.git
LAB_EXAMPLES_REF=${LAB_EXAMPLES_REF:-1729f6a599716be7c7cdb3b60d032745f420677d}
git -C iac-stack-controller fetch origin "$LAB_EXAMPLES_REF" &&
  git -C iac-stack-controller checkout --detach FETCH_HEAD
cp -R iac-stack-controller/website/static/examples/eks-lab ./eks-lab
cd eks-lab
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
VPC=$(aws eks describe-cluster --name "$CLUSTER" --query cluster.resourcesVpcConfig.vpcId --output text)
BUCKET="iacstack-lab-state-$ACCOUNT-us-east-1"
# New bucket only
aws s3api create-bucket --bucket "$BUCKET" --region us-east-1
aws s3api put-bucket-versioning --bucket "$BUCKET" --versioning-configuration Status=Enabled
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api get-bucket-encryption --bucket "$BUCKET"
mkdir -p rendered
for f in *.yaml *-permissions.json; do
  sed -e "s/LAB_ACCOUNT_ID/$ACCOUNT/g" -e "s/LAB_STATE_BUCKET/$BUCKET/g" \
      -e "s/LAB_VPC_ID/$VPC/g" "$f" > "rendered/$f"
done
```

## 3. Connect the identities

Install the EKS Pod Identity Agent if missing. The two executor service accounts access the resources in their respective exercises. The Argo Server account reads the HTML files and lists the review prefixes. Human reviewers use namespace RBAC. Review the supplied policies with the sandbox administrator. The original SG run temporarily used broader permissions. The scoped SG policy supplied here needs acceptance in your account.

```bash
aws eks list-addons --cluster-name "$CLUSTER"
# If missing:
aws eks create-addon --cluster-name "$CLUSTER" --addon-name eks-pod-identity-agent
aws eks wait addon-active --cluster-name "$CLUSTER" --addon-name eks-pod-identity-agent
kubectl apply -f rendered/shared.yaml -f rendered/reviewer-rbac.yaml
SERVER_SA=$(kubectl -n argo-workflows get deploy argo-workflows-server -o jsonpath='{.spec.template.spec.serviceAccountName}')
for pair in "sg iacstack-aws-sg" "opa iacstack-opa-aws" "reader $SERVER_SA"; do
  read -r purpose sa <<< "$pair"
  role="iacstack-lab-$purpose"
  sed -e "s/LAB_CLUSTER_NAME/$CLUSTER/g" -e "s/LAB_SERVICE_ACCOUNT/$sa/g" pod-trust.json > "rendered/$purpose-trust.json"
  aws iam create-role --role-name "$role" --assume-role-policy-document "file://rendered/$purpose-trust.json" || break
  aws iam put-role-policy --role-name "$role" --policy-name lab --policy-document "file://rendered/$purpose-permissions.json" || break
  aws eks create-pod-identity-association --cluster-name "$CLUSTER" --namespace argo-workflows \
    --service-account "$sa" --role-arn "arn:aws:iam::$ACCOUNT:role/$role" || break
done
aws eks list-pod-identity-associations --cluster-name "$CLUSTER"
kubectl -n argo-workflows rollout restart deployment/argo-workflows-server
kubectl -n argo-workflows rollout status deployment/argo-workflows-server
```

Creation commands assume new dedicated roles. With existing roles or associations, check trust, permissions, namespace and service account for all three before proceeding. Allow time for association propagation before restarting Argo Server.

## 4. Install the workflow recipes

controller-values.yaml maps each alias to a WorkflowTemplate and service account. `sg-workflow.yaml` contains the SG Terraform root and separate direct and manual pipelines. opa-workflow.yaml contains the S3/VPC roots and Rego policy. shared.yaml supplies the S3 repository and HTML generator. These dedicated lab values replace the alias list. Check the templates before creating a stack.

```bash
kubectl apply --dry-run=server -f rendered/sg-workflow.yaml -f rendered/opa-workflow.yaml
kubectl apply -f rendered/sg-workflow.yaml -f rendered/opa-workflow.yaml
helm upgrade iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.1.0-alpha.2 -n platform-system -f rendered/controller-values.yaml --wait
kubectl -n argo-workflows get workflowtemplate \
  iacstack-direct-aws-sg iacstack-manual-aws-sg iacstack-governed-opa-aws
kubectl auth can-i patch iacstacks.iacstack.io/direct-apply-security-group --subresource=status \
  --as=system:serviceaccount:argo-workflows:iacstack-aws-sg -n platform-system
```

## 5. Open the UI

[Open Argo Workflows]({{< relref "/docs/operations/argo-ui" >}}). On the sandbox with Argo chart 2.0.18 use client authentication, TLS and the lab reviewer. The short-lived token identifies the shared service account. Keep it in the local session.

```bash
helm upgrade argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm \
  --version 2.0.18 -n argo-workflows --reuse-values -f rendered/argo-values.yaml \
  --set server.secure=true --set 'server.authModes[0]=client' --wait
kubectl -n argo-workflows create token iacstack-reviewer --duration=1h
kubectl -n argo-workflows port-forward svc/argo-workflows-server 2746:2746
```

Open https://localhost:2746, sign in with the token and select the argo-workflows namespace. Leave the port forward running in another terminal. Continue to [1. Apply a security group directly]({{< relref "/docs/eks-labs/direct-apply" >}}).
