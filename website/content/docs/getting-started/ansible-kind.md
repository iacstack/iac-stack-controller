---
title: Quickstart Kind · Ansible
linkTitle: Quickstart Kind · Ansible
description: "Configure the NGINX home page with Ansible, review the change and repair drift."
weight: 11
---

NGINX is running before Ansible starts. Your job is to publish its home page. Review the predicted change, approve the write to `index.html` and simulate a manual edit. The next check detects the drift and requests another approval.

NGINX and the playbook use the same PVC on a single-node Kind cluster. A second, temporary volume holds the checkout. No SSH, cloud account or Terraform state is required.

## 1. Prepare a dedicated Kind cluster {#plugin-download}

Use Docker, Kind, Bash, curl, Helm 3+, kubectl and the [0.9.2 plugin]({{< relref "/docs/getting-started/install-cli#cli-091" >}}). Use an empty directory, Kubernetes 1.28 or later and the same shell. Stop on any error.

```bash
kind create cluster --name iacstack-ansible --wait 2m
kubectl config current-context
kubectl get storageclass
```

Confirm `kind-iacstack-ansible` and a default StorageClass.

## 2. Choose your engine {#step-2}

{{< engine-tabs >}}

{{< engine-part "argo" >}}

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm \
  -n argo --create-namespace --wait
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
kubectl apply -f https://github.com/tektoncd/pipeline/releases/download/v1.20.0/release.yaml
kubectl -n tekton-pipelines wait --for=condition=Available --timeout=5m \
  deployment/tekton-pipelines-controller deployment/tekton-pipelines-webhook
kubectl create namespace tekton
```

{{< engine-part "end" >}}

## 3. Build the sample runner {#step-3}

Use a test cluster without older CRDs. Helm does not upgrade existing CRDs.

This [Dockerfile](https://github.com/iacstack/iac-stack-controller/blob/be29938a7e8e345ef6ac411cc7cc97bcc11fdf0c/examples/ansible-nginx/Dockerfile.092) combines **Ansible Runner 2.4.3**, **Ansible Core 2.21.7** and the 0.9.2 execution CLI. Use Docker with BuildKit. The image is local. You can also [use your own image and plugins]({{< relref "/docs/tutorials/custom-runner" >}}).

The playbook uses only `ansible.builtin` modules. If the project declares [additional requirements]({{< relref "/docs/reference/ansible-argo" >}}#requirements), the plan step installs them immediately after checkout.

```bash
VERSION=v0.9.2
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/be29938a7e8e345ef6ac411cc7cc97bcc11fdf0c/examples/ansible-nginx/Dockerfile.092 -o Dockerfile.ansible &&
  docker build -t iacstack-ansible-runner:"${VERSION#v}" - < Dockerfile.ansible &&
  kind load docker-image iacstack-ansible-runner:"${VERSION#v}" --name iacstack-ansible
```

## 4. Install the controller and the example {#step-4}

Use only trusted projects and public data. The runner can read stacks and create claims across namespaces. Anyone who can read the Argo Workflow or the immutable Secret used by the Tekton lab can see the review text.

`values.yaml` registers the alias. `resources.yaml` creates RBAC, the volume, Deployment and Service. `workflow.yaml` orchestrates the [pinned scripts](https://github.com/iacstack/iac-stack-controller/tree/fd0e102696a45594bf64928359b0e491782e6b8e/scripts/ansible).

{{< engine-part "argo" >}}

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n iacstack-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/ansible-kind/argo/values.yaml
kubectl apply -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/ansible-kind/argo/resources.yaml \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/ansible-kind/argo/workflow.yaml
kubectl rollout status deployment/ansible-web -n argo --timeout=2m
```

{{< lab-file "v0.9.2/ansible-kind/argo/values.yaml" >}}

{{< lab-file "ansible-kind/argo/resources.yaml" >}}

{{< lab-file "v0.9.2/ansible-kind/argo/workflow.yaml" >}}

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n iacstack-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/ansible-kind/tekton/values.yaml
kubectl apply -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/ansible-kind/tekton/resources.yaml \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/ansible-kind/tekton/workflow.yaml
kubectl rollout status deployment/ansible-web -n tekton --timeout=2m
```

{{< lab-file "v0.9.2/ansible-kind/tekton/values.yaml" >}}

{{< lab-file "ansible-kind/tekton/resources.yaml" >}}

{{< lab-file "v0.9.2/ansible-kind/tekton/workflow.yaml" >}}

{{< engine-part "end" >}}

## 5. Declare the page {#step-5}

The intent points to the [playbook](https://github.com/iacstack/iac-stack-controller/blob/fd0e102696a45594bf64928359b0e491782e6b8e/examples/ansible-nginx/playbook.yml) and supplies the text in `spec.inputs.message`.

```bash
kubectl create -n iacstack-ansible -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/beta/ansible-kind/stack.yaml
```

{{< lab-file "beta/ansible-kind/stack.yaml" >}}

## 6. Review the check and approve {#review}

The `plan` command shows the playbook summary from check mode. The page remains absent until approval.

```bash
kubectl wait -n iacstack-ansible iacstack/page-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan page-stack -n iacstack-ansible
```

On the first run, expect `before: absent`, `changed: true` and the new page with `Hello from Ansible`. Check the path `/site/index.html`. Replace `PLAN_ID` with the ID you just reviewed.

```bash
kubectl iacstack approve page-stack -n iacstack-ansible --plan-id PLAN_ID
```

## 7. Read the page and introduce drift {#verified}

The runner repeats the check before claiming and verifies convergence after writing. Expect `Verified` and `Confirmed`.

```bash
kubectl wait -n iacstack-ansible iacstack/page-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m &&
  kubectl get iacstack page-stack -n iacstack-ansible
kubectl get iacstack page-stack -n iacstack-ansible -o jsonpath='{.status.execution.workflowUID}{" "}{.status.execution.reason}{" "}{.status.execution.closure}{"\n"}'
```

The table shows `NAME  STATUS  APPROVAL  DRIFT  NEXT ACTION  AGE`.

{{< lab-example "Optional · Inspect Ansible Runner events" >}}

Run these before the next drift cycle. The output includes task events such as `runner_on_ok`. Look for `finished` to see each phase's status, return code and duration.

```bash
kubectl iacstack logs page-stack -n iacstack-ansible --step plan --container main
kubectl iacstack logs page-stack -n iacstack-ansible --step apply --container main
```

The plan shows `syntax` and `check`. After approval, look for `recheck`, `apply` and `verify`. Verification should succeed with no further changes. See [what gets logged]({{< relref "/docs/reference/ansible-argo" >}}#events).

{{< lab-example "end" >}}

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

Expect `<h1>Hello from Ansible</h1>`. To simulate drift, edit the file once through the NGINX Pod.

{{< engine-part "argo" >}}

```bash
printf 'drift\n' | kubectl -n argo exec -i deployment/ansible-web -- tee /usr/share/nginx/html/index.html
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
printf 'drift\n' | kubectl -n tekton exec -i deployment/ansible-web -- tee /usr/share/nginx/html/index.html
```

{{< engine-part "end" >}}

The interval is two minutes. [Repeat step 6](#review). Now `before` holds the digest of the edited file. Approve the repair with the new ID, then read the page again.

## 8. Remove the test cluster {#cleanup}

Delete only the disposable Kind cluster created here. The local image remains available for another test.

```bash
test "$(kubectl config current-context)" = kind-iacstack-ansible &&
  kind delete cluster --name iacstack-ansible
```

[Learn how to adapt this workflow]({{< relref "/docs/reference/ansible-argo" >}}).
