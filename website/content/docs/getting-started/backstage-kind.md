---
draft: true
title: Kind Quickstart with Backstage
linkTitle: Kind · Backstage
description: "Request NGINX or HTTP Echo from the Backstage catalog and approve a Kind run with Argo Workflows or Tekton Pipelines."
weight: 12
---

**Compatibility under review.** Plugin 0.3.0 and Controller 0.9.2 have not been qualified together.

Run Backstage on Kind with **IaC Stack plugin 0.3.0** and **controller 0.9.2**. In the portal, pick a Golden Path, name your instance and review the generated `IaCStack`. In the terminal, send the intent to the cluster, inspect the plan and approve the run.

Start with **Terraform · NGINX**. You can try the other two examples in the same portal and cluster. Each Golden Path produces an independent stack.

| Golden Path | Instance | What to expect |
| --- | --- | --- |
| Terraform · NGINX | `web` | Two NGINX replicas serving “Managed by Terraform” |
| Ansible · NGINX | `page` | An updated home page on the NGINX instance installed for Ansible |
| Terraform · HTTP Echo | `echo` | An HTTP service that returns “Hello from Kind” |

## 1. Prepare Kind {#step-1}

Use Linux/amd64, Bash, Docker with BuildKit, a recent Kind, kubectl, Helm 3+, Git, Python 3.9+ and [kubectl iacstack 0.9.2]({{< relref "/docs/getting-started/install-cli#cli-091" >}}). Reserve local ports `3000`, `5556` and `7007`. You also need an **empty public GitHub repository** and access to push to it.

Use a disposable cluster and sample data. Runners can read stacks and create claims across namespaces. Anyone with access to Argo Workflows or Tekton review Secrets can read the plan.

```bash
mkdir iacstack-kind-lab
cd iacstack-kind-lab
git init
git remote add origin https://github.com/iacstack/iac-stack-controller.git
git fetch --depth 1 origin {{% quickstart-ref %}}
git checkout --detach FETCH_HEAD
kind create cluster --name iacstack-backstage --wait 2m
kubectl config current-context
```

Confirm `kind-iacstack-backstage`. Run the remaining commands from the root of this clone. Stop if any step fails.

## 2. Choose the engine {#step-2}

{{< engine-tabs >}}

The [installer](https://github.com/iacstack/iac-stack-controller/blob/{{% quickstart-ref %}}/examples/backstage-kind/install-092.sh) installs the engine and a single controller release. It builds the Ansible runner and applies the RBAC, volumes and workflows from both Quickstarts. Each intent selects `terraform-manual` or `ansible-manual` by name.

{{< engine-part "argo" >}}

```bash
bash examples/backstage-kind/install-092.sh argo
kubectl -n argo get workflowtemplates.argoproj.io
```

The [Argo values.yaml](https://github.com/iacstack/iac-stack-controller/blob/{{% quickstart-ref %}}/examples/backstage-kind/argo/values.yaml) points to both WorkflowTemplates in `argo`.

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
bash examples/backstage-kind/install-092.sh tekton
kubectl -n tekton get pipelines.tekton.dev
```

The [Tekton values.yaml](https://github.com/iacstack/iac-stack-controller/blob/{{% quickstart-ref %}}/examples/backstage-kind/tekton/values-092.yaml) points to both Pipelines in `tekton` and pins the digests of the specs admitted by Tekton Pipelines `v1.20.0`.

{{< engine-part "end" >}}

## 3. Publish the lab catalog {#step-3}

Create an **empty** public GitHub repository named `iacstack-kind-catalog` without a README. Replace `github-owner` with the lowercase owner name. Reserve `../kind-lab` for a new directory. The plugin reads the definitions from GitHub and runners fetch modules without credentials.

```bash
python3 examples/backstage-kind/catalog.py github-owner/iacstack-kind-catalog ../kind-lab
git -C ../kind-lab/catalog log --oneline --stat
```

Review both local commits. The first contains only the Terraform modules and the playbook. The second links three offerings to the three Golden Paths. The `../kind-lab/registry.yaml` file stays outside the catalog repository and pins the commits and digests used by the portal.

```bash
git -C ../kind-lab/catalog push -u origin main
```

## 4. Open Backstage {#step-4}

The [example host](https://github.com/iacstack/iac-stack-controller/tree/{{% quickstart-ref %}}/examples/backstage-kind/portal) verifies both [plugin 0.3.0 packages](https://github.com/iacstack/backstage-plugin-iacstack/releases/tag/v0.3.0), registers the Scaffolder template and uses Dex for local sign-in. The first build can take several minutes.

```bash
bash examples/backstage-kind/portal.sh ../kind-lab
```

Set a password just for this lab. When prompted for a GitHub token, **press Enter** to use the preview without a token. To open a PR from the portal, read the option below before answering.

{{< lab-example "Optional · Submit a GitHub proposal from Backstage" >}}

Use a short-lived token limited to your catalog repository with read and write access to **Contents** and **Pull requests**. Enter it only at the installer prompt. The token stays in a local Secret. The portal can request infrastructure. The operator still approves the plan.

{{< lab-example "end" >}}

Keep the terminal open. Go to [IaC Stack in Backstage](http://localhost:3000/iacstack), click **Sign In** and enter `squad@example.org` and the password you set. The catalog lists three Golden Paths and their three offerings.

## 5. Request NGINX {#step-5}

1. In **Golden Paths**, click **Request** on the **Terraform · NGINX** card.
2. Enter `web` under **Instance name**. Confirm the `kind/iacstack-quickstart` destination and click **Preview files**.
3. Expand `infra/kind/iacstack-quickstart/web-stack.yaml`. Check `web-stack`, `modules/terraform-nginx`, the module commit and `terraform-manual`.

Use `apiVersion: iacstack.io/v1beta1` for the Stack. If the plugin emits alpha, change only this field in your local copy before pasting or in the PR before review. Verify the final YAML before syncing.

The portal generates the manifest without access to the Kubernetes API. In this lab you sync it to Kind manually. Choose **one** of the following options.

**With the preview**, open a second terminal in the clone root, confirm the context and run the second command. Paste only the reviewed YAML, press Enter and then Ctrl+D.

```bash
kubectl config current-context
kubectl create -f -
```

{{< lab-example "With a PR · Sync the manifest after merge" >}}

If you supplied the token in step 4, click **Submit for review** and follow the Scaffolder task. Review the PR in GitHub. After merging into `main`, use these commands instead of pasting the YAML. The merge records the intent in Git. The plan still requires approval.

```bash
git -C ../kind-lab/catalog pull --ff-only
kubectl create -f ../kind-lab/catalog/infra/kind/iacstack-quickstart/web-stack.yaml
```

{{< lab-example "end" >}}

## 6. Review and approve the plan {#step-6}

```bash
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"PLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan web-stack -n iacstack-quickstart
```

Expect `3 to add, 0 to change, 0 to destroy` for the Deployment, Service and page ConfigMap. Verify that the plan specifies two replicas. If it matches your request, replace `PLAN_ID` with the reviewed ID. [Investigate discrepancies before approving]({{< relref "/docs/getting-started/quickstart-review" >}}).

```bash
kubectl iacstack approve web-stack -n iacstack-quickstart --plan-id PLAN_ID
```

## 7. Verify the result {#verified}

```bash
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m &&
  kubectl get iacstack web-stack -n iacstack-quickstart
kubectl get iacstack web-stack -n iacstack-quickstart -o jsonpath='{.status.execution.workflowUID}{" "}{.status.execution.reason}{" "}{.status.execution.closure}{"\n"}'
kubectl get --raw /api/v1/namespaces/iacstack-quickstart/services/iacstack-demo:80/proxy/
```

The table shows `NAME  STATUS  APPROVAL  DRIFT  NEXT ACTION  AGE`.

Look for `Verified`, `In sync` and the HTML for the “Managed by Terraform” page.

{{< lab-example "Try Ansible and HTTP Echo in the same catalog" >}}

Repeat steps 5 through 7 once per card. Replace `web-stack` with the indicated stack name, use the new `PLAN_ID` and replace the last command with the matching service check. All three stacks live in `iacstack-quickstart`.

**Ansible · NGINX** — use `page` to generate `page-stack`. Keep `Hello from Ansible` for `message`. Expect `changed: true` for `/site/index.html` in the plan. After approval, check the response from the service in the engine namespace.

{{< engine-part "argo" >}}

```bash
kubectl get --raw /api/v1/namespaces/argo/services/ansible-web:80/proxy/
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
kubectl get --raw /api/v1/namespaces/tekton/services/ansible-web:80/proxy/
```

{{< engine-part "end" >}}

**Terraform · HTTP Echo** — use `echo` to generate `echo-stack`. Expect two creates and the response `Hello from Kind`.

```bash
kubectl get --raw /api/v1/namespaces/iacstack-quickstart/services/iacstack-echo:80/proxy/
```

{{< lab-example "end" >}}

## Cleanup {#cleanup}

Stop port forwarding with Ctrl+C. To try the other engine, recreate the cluster and resume from step 2, reusing the catalog from step 3.

```bash
kind delete cluster --name iacstack-backstage
```

Deleting the cluster removes the volumes and local Backstage data. Revoke the token if you used one. Remove the GitHub sandbox and local directories when finished.
