---
title: EKS quickstart labs
description: Prepare an isolated EKS cluster and run three Terraform scenarios against AWS.
weight: 15
aliases: ["/docs/getting-started/eks/"]
---

You will create a security group with Terraform and follow the run in Argo. An **IaCStack** is the request you submit to Kubernetes. The **controller** reads the request, selects its workflow and tracks the attempt. **Argo** runs the steps. The **runner** is the pod where Terraform plans and applies the AWS change.

[1. Apply a security group directly]({{< relref "/docs/eks-labs/direct-apply" >}}) · [2. Apply with approval]({{< relref "/docs/eks-labs/manual-approval" >}}) · [3. Govern with OPA]({{< relref "/docs/eks-labs/opa-governance" >}})

Each scenario needs only the setup on this page. Run them in order to compare the flows, or jump to the one you want to try. The runner and controller versions stay the same; each stack picks a different recipe.

> If you previously ran the lab with the `governed-aws-sg` alias, clean up those stacks with the previous manifests before replacing the aliases. These steps assume a fresh lab.

## 1. Prepare the AWS sandbox

Use an **existing, isolated EKS cluster** with Linux/amd64 nodes in an AWS sandbox account in `us-east-1`. The examples create real AWS resources and can incur charges. If you do not have a cluster yet, follow the [AWS EKS cluster creation guide](https://docs.aws.amazon.com/eks/latest/userguide/create-cluster.html) before returning to the lab. Do not use a production cluster.

The controller, CRD, and execution contract are the same as on Kubernetes. Only the workflow and runner need AWS access. Make sure the Kubernetes API, AWS endpoints used by the lab, Git, and image and provider registries are reachable. Use Bash, Git, AWS CLI v2, kubectl, Helm 3+, and jq in an authorized session.

**S3.** Prepare a private [general purpose bucket](https://docs.aws.amazon.com/AmazonS3/latest/userguide/create-bucket-overview.html) dedicated to the lab in the same region. Keep Block Public Access enabled, turn on versioning, and use encryption at rest. The supplied policies do not include KMS grants; if the sandbox requires SSE-KMS, scope both the key and bucket permissions. The `states/` prefix stores a state and lock file per stack. Keep locking enabled and do not let artifact expiration rules remove live state. The `artifacts/` prefix holds private workspaces, plans, and reports for each attempt. Keep them available while an approval is pending.

**Identity.** Prepare [EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html), including the [agent](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-agent-setup.html) where needed. After rendering the files, use the policies below, reviewed by your sandbox administrator. Use three separate IAM roles and [associate each one with the indicated ServiceAccount](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html) in the `argo-workflows` namespace. The example trust policy in `pod-trust.json` uses `LAB_CLUSTER_NAME` and `LAB_SERVICE_ACCOUNT`; replace them with the actual cluster and ServiceAccount for each role. Keep the session tags used by the example's conditions enabled.

| Identity | Lab policy | Access |
| --- | --- | --- |
| `iacstack-aws-sg` | `rendered/sg-permissions.json` | Runner for both security group labs. Accesses the EC2 resources and SG state and artifact prefixes. |
| `iacstack-opa-aws` | `rendered/opa-permissions.json` | Runner for the OPA lab. Accesses the S3/VPC resources and its state and artifact prefixes. |
| ServiceAccount of the `argo-workflows-server` deployment | `rendered/reader-permissions.json` | Reads the HTML reports. It does not need access to state or the runner workspace. |

Human reviewers use Argo review RBAC, not a runner's AWS identity. The manifests grant each runner Kubernetes permissions to publish results and claim execution for its named stacks. The controller does not need any of these IAM roles. The policies are scoped examples; validate them in your sandbox before applying changes.

## 2. Verify the context and render the files

Use the same shell for the next steps. Replace the two example values with the names of your prepared cluster and bucket. Use the AWS sandbox session and select this EKS Kubernetes context. Verify the account and VPC ID before proceeding.

```bash
export AWS_REGION=us-east-1
CLUSTER=your-existing-sandbox-cluster
BUCKET=your-existing-private-lab-bucket
aws eks update-kubeconfig --name "$CLUSTER" --region "$AWS_REGION"
kubectl config current-context
kubectl get nodes
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
VPC=$(aws eks describe-cluster --name "$CLUSTER" --region "$AWS_REGION" \
  --query cluster.resourcesVpcConfig.vpcId --output text)
printf 'Account: %s\nVPC: %s\nBucket: %s\n' "$ACCOUNT" "$VPC" "$BUCKET"
```

The default revision pins the manifests used with version `0.1.0-alpha.2`. To try a PR before merge, set `LAB_EXAMPLES_REF` to its branch. Start in an empty directory and stop if checkout fails.

```bash
git clone --no-checkout https://github.com/iacstack/iac-stack-controller.git
LAB_EXAMPLES_REF=${LAB_EXAMPLES_REF:-1729f6a599716be7c7cdb3b60d032745f420677d}
git -C iacstack-controller fetch origin "$LAB_EXAMPLES_REF" &&
  git -C iacstack-controller checkout --detach FETCH_HEAD &&
  cp -R iacstack-controller/website/static/examples/eks-lab ./eks-lab &&
  cd eks-lab
mkdir -p rendered
for f in *.yaml *-permissions.json; do
  sed -e "s/LAB_ACCOUNT_ID/$ACCOUNT/g" -e "s/LAB_STATE_BUCKET/$BUCKET/g" \
      -e "s/LAB_VPC_ID/$VPC/g" "$f" > "rendered/$f"
done
```

## 3. Prepare Argo Workflows

Reuse a compatible Argo installation that watches `argo-workflows`. If Argo is not installed yet, install the lab version in the sandbox:

```bash
helm upgrade --install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.18 \
  --namespace argo-workflows --create-namespace --wait --timeout 5m
```

Check the Argo CRDs, install the lab ServiceAccounts and review RBAC, and look up the actual server ServiceAccount:

```bash
kubectl wait --for=condition=Established \
  crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io \
  crd/workflowtaskresults.argoproj.io --timeout=120s
kubectl apply -f rendered/shared.yaml -f rendered/reviewer-rbac.yaml
kubectl -n argo-workflows create role iacstack-quickstart-results \
  --verb=create,patch --resource=workflowtaskresults.argoproj.io \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n argo-workflows get deployment argo-workflows-server \
  -o jsonpath='{.spec.template.spec.serviceAccountName}{"\n"}'
```

Both runners use the `iacstack-quickstart-results` Role to publish task results in Argo.

Complete the three Pod Identity associations from step 1 now. Verify the listed namespace and ServiceAccounts before continuing:

```bash
aws eks list-pod-identity-associations --cluster-name "$CLUSTER" --region "$AWS_REGION" \
  --query 'associations[].[namespace,serviceAccount,associationId]' --output table
```

Allow the associations to propagate before recreating the server pods in step 5. If a ServiceAccount already has an association, confirm the current role and policy with your administrator before using it.

## 4. Install the controller and lab workflows

The rendered values register the three EKS recipes, namespace, and ServiceAccounts. Use them for a dedicated installation: the lab alias list replaces any existing list. The EKS examples explicitly select their alias in `spec.workflowRef.name`; you do not need to run the ConfigMap quickstart.

```bash
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.1.0-alpha.2 --namespace platform-system --create-namespace \
  --values rendered/controller-values.yaml --wait --timeout 4m
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io --timeout=120s
kubectl apply --dry-run=server -f rendered/sg-workflow.yaml -f rendered/opa-workflow.yaml
kubectl apply -f rendered/sg-workflow.yaml -f rendered/opa-workflow.yaml
kubectl -n argo-workflows get workflowtemplate \
  iacstack-direct-aws-sg iacstack-manual-aws-sg iacstack-governed-opa-aws
```

Administrators with impersonation privileges can confirm that each runner can claim through the stack status subresource. Also check that the runners can publish task results in Argo. Each command should return `yes`:

```bash
kubectl auth can-i patch iacstacks.iacstack.io/direct-apply-security-group --subresource=status \
  --as=system:serviceaccount:argo-workflows:iacstack-aws-sg -n platform-system
kubectl auth can-i patch iacstacks.iacstack.io/opa-s3-private --subresource=status \
  --as=system:serviceaccount:argo-workflows:iacstack-opa-aws -n platform-system
for runner in iacstack-aws-sg iacstack-opa-aws; do
  kubectl -n argo-workflows auth can-i create workflowtaskresults.argoproj.io \
    --as="system:serviceaccount:argo-workflows:$runner"
done
```

## 5. Open the Argo UI

For a dedicated installation with chart `2.0.18`, apply the lab values for `client` authentication and TLS. Restart the deployment to ensure that the server uses the configured Pod Identity association. On a compatible existing installation, preserve its authorized authentication configuration and see [Open Argo Workflows]({{< relref "/docs/operations/argo-ui" >}}).

```bash
helm upgrade argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm \
  --version 2.0.18 -n argo-workflows --reuse-values -f rendered/argo-values.yaml \
  --set server.secure=true --set 'server.authModes[0]=client' --wait
kubectl -n argo-workflows rollout restart deployment/argo-workflows-server
kubectl -n argo-workflows rollout status deployment/argo-workflows-server --timeout=180s
kubectl -n argo-workflows create token iacstack-reviewer --duration=1h
kubectl -n argo-workflows port-forward svc/argo-workflows-server 2746:2746
```

Open [https://localhost:2746](https://localhost:2746), sign in with the short-lived token, and select `argo-workflows`. The token identifies the lab reviewer ServiceAccount; keep it local. Leave the port forward running in another terminal and choose a scenario:

[1. Direct apply]({{< relref "/docs/eks-labs/direct-apply" >}}) · [2. Manual approval]({{< relref "/docs/eks-labs/manual-approval" >}}) · [3. OPA governance]({{< relref "/docs/eks-labs/opa-governance" >}}) · [Lab teardown]({{< relref "/docs/eks-labs/cleanup" >}})

## How to read the lab files

Open `website/static/examples/eks-lab/` in the repository. Follow one security group request through these files in the order the pieces connect.

| Open | Find | What it tells you |
|---|---|---|
| [direct-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/direct-stack.yaml) | `spec.workflowRef.name` | The stack asks for the `direct-aws-sg` alias and passes `vpc_id` to the module. For the approval lab, `manual-stack.yaml` selects `manual-aws-sg` instead. |
| [controller-values.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/controller-values.yaml) | `workflows[].templateRef.name` | The alias registration points to iacstack-direct-aws-sg in argo-workflows and selects its executor service account. |
| [sg-workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/sg-workflow.yaml) | `entrypoint: pipeline` | The file registers two independent WorkflowTemplates, one direct and one manual. Its internal template named pipeline lists the steps and their conditions. Each step is implemented in the same file under spec.templates. |
| [shared.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/shared.yaml) | `report.jq` | This filter renders Plan Review in all three scenarios and decision HTML only in the OPA scenario. |

When you submit an IaCStack, the controller creates a **Workflow** for that attempt. Open that object in Argo. To understand why a node ran or was skipped, look up its name in the **WorkflowTemplate** under the pipeline template’s steps. To find the current attempt from the stack, read `status.execution.workflow`.
