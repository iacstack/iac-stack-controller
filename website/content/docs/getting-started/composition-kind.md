---
title: Quickstart Kind · Composition
linkTitle: Quickstart Kind · Composition
description: Create two Stacks with one request and correct NGINX drift without running HTTP Echo again.
weight: 9
---

A team needs two services. The platform offers `web-pair` in a catalog. The team requests `demo` once and the Controller creates two Stacks. `echo` installs HTTP Echo. `web` waits for `echo` to become ready and installs two NGINX replicas. Each Stack has its own plan and approval.

You will build the catalog from scratch, submit the request and then review the plans. Finally, change only NGINX and prove that HTTP Echo did not run again.

Installation uses the OCI chart and the optional CRD from that same package. The checkout supplies the sample catalog, permissions, values and workflow. The runner downloads the generic scripts and modules at their pinned revisions.

Optional extensions: [publish an endpoint](#endpoint) or [pass it to a health check](#inputrefs).

## 1. Prepare a disposable Kind cluster {#plugin-download}

**How to read the example:** `web-pair` is the reusable offer. `demo` is one team’s request. `echo` and `web` are the two parts of that request. You submit one YAML file but review two creation plans.

Use Linux AMD64, Bash, local Docker, Kind v0.30.0, kubectl, Helm 3, Git, OpenSSL and sha256sum. You need internet access to fetch files, images and dependencies, but no cloud account.

Open a terminal in an empty directory. [Install the v0.9.2 plugin]({{< relref "/docs/getting-started/install-cli#cli-091" >}}). Stay **in the same terminal** to keep the plugin on your PATH. Run the blocks in order and stop on any error.

Confirm `kubectl-iacstack v0.9.2`. Fetch the exact revision of the [example](https://github.com/iacstack/iac-stack-controller/tree/bdba0a76782c215ec2fcbce78886fa31299c9332/examples/quickstart-composition).

```bash
kubectl iacstack version
mkdir composition-lab
cd composition-lab
git init -q
git fetch --depth 1 https://github.com/iacstack/iac-stack-controller.git bdba0a76782c215ec2fcbce78886fa31299c9332
git checkout --detach FETCH_HEAD
```

Isolate the kubeconfig and give the cluster a unique name. `IACSTACK_INSTALLATION_NAMESPACE` tells the plugin where to read the catalog and Controller capabilities.

```bash
export KUBECONFIG="$PWD/kind.yaml"
export IACSTACK_INSTALLATION_NAMESPACE=iacstack-system
LAB="pair-$(openssl rand -hex 4)"
kind create cluster --name "$LAB" --wait 2m
kubectl config current-context
kubectl get storageclass
```

Check for a `kind-pair-…` context and a default StorageClass. Use only sample data. The runner can read Stacks and create claims across the cluster. Argo Workflow readers can see plan text.

## 2. Install Argo and register the workflow {#step-2}

Argo Workflows runs the Terraform tasks. The Controller you install in step 4 decides when each Stack can proceed. Here you only register the sequence of tasks. Neither service in the offer will be created yet.

The [Kind workflow](https://github.com/iacstack/iac-stack-controller/blob/bdba0a76782c215ec2fcbce78886fa31299c9332/website/static/examples/v0.9.2/terraform-nginx/workflow.yaml) uses the official 0.9.2 runner to download and verify Terraform 1.17.3. The PVC keeps state separate for each Stack.

```bash
helm install argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm \
  -n argo --create-namespace --wait
cd examples/quickstart-composition
kubectl create -f ../../website/static/examples/terraform-nginx/resources.yaml
cp ../../website/static/examples/v0.9.2/terraform-nginx/workflow.yaml workflow.yaml
kubectl iacstack contract validate workflow.yaml
kubectl create -f workflow.yaml
```

## 3. Prepare the offer {#step-3}

Read the template and compare its SHA-256 with `digest` in `catalog.json` and `values.yaml`. All three must match. The index describes what the team can request. The Helm values pin the package, namespace and allowed workflow.

```bash
cat catalog/web-pair/1.0.0/template.yaml
sha256sum catalog/web-pair/1.0.0/template.yaml
cat catalog.json values.yaml requester.yaml
```

Find `dependsOn` under `web` in the template. This makes NGINX wait for Echo. The `driftCheckInterval: 2m` setting applies only to NGINX.

{{< quickstart-extra "View the complete web-pair template" >}}

```yaml
apiVersion: catalog.iacstack.io/v1
name: web-pair
version: 1.0.0
parameters: {}
stacks:
  - id: echo
    spec:
      sourceRef:
        repository: https://github.com/iacstack/iac-stack-controller.git
        version: e3cbceca50215bbf98cae864b545e41b080d6eb9
        path: examples/terraform-http-echo
      workflowRef:
        name: terraform-manual
      lifecycle:
        deletionPolicy: Retain
  - id: web
    spec:
      dependsOn:
        - name: echo
      sourceRef:
        repository: https://github.com/iacstack/iac-stack-controller.git
        version: e3cbceca50215bbf98cae864b545e41b080d6eb9
        path: examples/terraform-nginx
      workflowRef:
        name: terraform-manual
      reconciliation:
        driftCheckInterval: 2m
      lifecycle:
        deletionPolicy: Retain
```

{{< /quickstart-extra >}}

Copy the offer to the single Kind node. The Controller mounts that directory read-only. Create the public index, the `requester` ServiceAccount and the optional CRD. RBAC allows Composition creation. Admission policy restricts this account to the configured offer and namespace.

```bash
docker exec "$LAB-control-plane" mkdir -p /var/local/web-offers
docker cp catalog "$LAB-control-plane:/var/local/web-offers/"
kubectl create namespace iacstack-system
kubectl create configmap web-catalog -n iacstack-system --from-file=catalog.json
kubectl create -f requester.yaml
VERSION=v0.9.2
helm pull oci://ghcr.io/iacstack/charts/iacstack-controller --version "${VERSION#v}" --untar
kubectl create -f iacstack-controller/optional/iacstackcomposition.yaml
kubectl wait --for=condition=Established crd/iacstackcompositions.iacstack.io
```

## 4. Install the Controller with Composition {#step-4}

The first file registers the Argo integration. The second turns on `composition.enabled` and limits observation to `iacstack-quickstart`. Wait for the Controller to advertise its capabilities and look for `web-pair` version `1.0.0` with `echo` and `web`.

```bash
helm install iacstack ./iacstack-controller \
  -n iacstack-system --wait \
  -f ../../website/static/examples/v0.9.2/terraform-nginx/values.yaml -f values.yaml
kubectl wait -n iacstack-system configmap/iacstack-capabilities \
  --for=jsonpath='{.data.capabilities\.json}' --timeout=2m
kubectl iacstack catalog list --catalog web-catalog -n iacstack-quickstart
```

## 5. Request both services {#step-5}

Generate and read the request YAML. Check `templateRef`, version and digest. Preview shows that `web` depends on `echo`. It checks the public schema without creating resources or running Terraform.

```bash
kubectl iacstack composition generate demo --template web-pair --version 1.0.0 \
  --catalog web-catalog -n iacstack-quickstart > request.yaml
cat request.yaml
kubectl iacstack composition preview -f request.yaml --catalog web-catalog -n iacstack-quickstart
```

The CLI generates this `request.yaml`. The `web-pair` offer has its own version (`1.0.0`) and takes no parameters. The CLI emits the Composition as `iacstack.io/v1beta1`.

```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStackComposition
metadata:
  name: demo
  namespace: iacstack-quickstart
spec:
  parameters: {}
  suspend: false
  templateRef:
    digest: sha256:b46e16ba3fea85f202c54b4e172189b69304f73bca40253241450479fcaf48a5
    name: web-pair
    version: 1.0.0
```

As the Kind administrator, submit **one** request as `requester`. The `--as` flag affects only the first command. The remaining commands use your administrator identity. Wait for `WaitingForApproval` and look for `echo` in `nextAction.childID`.

```bash
kubectl create --as=system:serviceaccount:iacstack-quickstart:requester -f request.yaml
kubectl wait -n iacstack-quickstart iacstackcomposition/demo \
  --for=jsonpath='{.status.phase}'=WaitingForApproval --timeout=10m
kubectl iacstack composition describe demo -n iacstack-quickstart
```

The Controller generates unique names. Save both names from Composition status.

```bash
ECHO=$(kubectl get iacstackcomposition demo -n iacstack-quickstart -o jsonpath='{.status.children[?(@.id=="echo")].name}')
WEB=$(kubectl get iacstackcomposition demo -n iacstack-quickstart -o jsonpath='{.status.children[?(@.id=="web")].name}')
kubectl get iacstacks -n iacstack-quickstart
```

## 6. Review and approve each plan {#review}

For each approval, record the workflow UID and Plan ID. Read the entire plan. Replace `PLAN_ID` with the ID you just reviewed. Review again if the attempt changes. Stop on any discrepancy. After your vote the workflow still needs write authorization. If you see `Approved` alongside `Awaiting authorization`, wait. Do not approve the same plan again.

### HTTP Echo first

```bash
kubectl wait -n iacstack-quickstart "iacstack/$ECHO" \
  --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"Workflow UID: "}{.status.execution.approval.workflowUID}{"\nPlan ID: "}{.status.execution.approval.planID}{"\n"}'
kubectl iacstack plan "$ECHO" -n iacstack-quickstart
```

Approve only the `iacstack-echo` Deployment and Service with `2 to add, 0 to change, 0 to destroy`.

```bash
kubectl iacstack approve "$ECHO" -n iacstack-quickstart --plan-id PLAN_ID
```

### Then NGINX

Wait for the second Stack’s plan. It proceeds only after HTTP Echo is ready.

```bash
kubectl wait -n iacstack-quickstart "iacstack/$WEB" \
  --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"Workflow UID: "}{.status.execution.approval.workflowUID}{"\nPlan ID: "}{.status.execution.approval.planID}{"\n"}'
kubectl iacstack plan "$WEB" -n iacstack-quickstart
```

Check for two replicas of `iacstack-demo`, the Service and the `iacstack-page` ConfigMap. Approve only `3 to add, 0 to change, 0 to destroy` with the `web` plan ID.

```bash
kubectl iacstack approve "$WEB" -n iacstack-quickstart --plan-id PLAN_ID
```

Confirm `Ready` with `counts.Ready` equal to `2`. Expect `1/1` for Echo and `2/2` for NGINX. Record the `echo` Stack UID, sequence and workflow UID for comparison.

```bash
kubectl wait -n iacstack-quickstart iacstackcomposition/demo \
  --for=jsonpath='{.status.phase}'=Ready --timeout=10m
kubectl get deployments -n iacstack-quickstart
kubectl iacstack composition describe demo -n iacstack-quickstart
kubectl get iacstack "$ECHO" -n iacstack-quickstart \
  -o jsonpath='{.metadata.uid} {.status.execution.sequence} {.status.execution.workflowUID}{"\n"}' > echo.before
cat echo.before
```

## 7. Introduce and correct drift {#verified}

Terraform declares two replicas. Changing the Deployment directly in Kubernetes creates a difference between the requested configuration and the running service. That difference is **drift**.

Scale NGINX to five replicas outside Terraform. Only `web` has a periodic check, two minutes after the previous execution finishes. Wait for the next plan.

```bash
kubectl scale deployment/iacstack-demo -n iacstack-quickstart --replicas=5
kubectl rollout status deployment/iacstack-demo -n iacstack-quickstart --timeout=2m
kubectl wait -n iacstack-quickstart "iacstack/$WEB" \
  --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m
kubectl get iacstack "$WEB" -n iacstack-quickstart
kubectl iacstack composition describe demo -n iacstack-quickstart
```

Example `kubectl get iacstack` output with an abbreviated name.

```text
NAME                  STATUS             APPROVAL  DRIFT     NEXT ACTION   AGE
iacsc-web-…           Awaiting approval  Pending   Detected  Review plan   5m
```

Look for `Detected` in the child’s `DRIFT` column. The Composition prioritizes the pending decision and shows `WaitingForApproval` with `web` as the next review. Check the new attempt.

```bash
kubectl wait -n iacstack-quickstart "iacstack/$WEB" \
  --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"Workflow UID: "}{.status.execution.approval.workflowUID}{"\nPlan ID: "}{.status.execution.approval.planID}{"\n"}'
kubectl iacstack plan "$WEB" -n iacstack-quickstart
```

Start watching in the background to capture the brief `DriftDetected` phase during repair.

```bash
kubectl get iacstackcomposition demo -n iacstack-quickstart -w \
  -o custom-columns='PHASE:.status.phase,READY:.status.counts.Ready,DRIFT:.status.counts.DriftDetected' > phases.log &
WATCH_PID=$!
```

Approve with the **new** Plan ID only if the plan reduces replicas `"5" -> "2"` and shows `0 to add, 1 to change, 0 to destroy`.

```bash
kubectl iacstack approve "$WEB" -n iacstack-quickstart --plan-id PLAN_ID
```

Wait for the Composition to return to `Ready`. Check the history, Stack status and actual replica count. Compare the Echo execution.

```bash
kubectl wait -n iacstack-quickstart iacstackcomposition/demo \
  --for=jsonpath='{.status.phase}'=Ready --timeout=10m
kill "$WATCH_PID"
cat phases.log
kubectl get iacstack "$WEB" -n iacstack-quickstart
kubectl get deployments -n iacstack-quickstart
kubectl get iacstack "$ECHO" -n iacstack-quickstart \
  -o jsonpath='{.metadata.uid} {.status.execution.sequence} {.status.execution.workflowUID}{"\n"}' > echo.after
diff -u echo.before echo.after
```

In `phases.log`, look for `DriftDetected` with one ready Stack and one drifted Stack, then `Ready` with two ready. `web` returns to `In sync` and NGINX to `2/2`. **No output from `diff`** confirms that the sibling kept its identity and execution.

**If a wait times out:** do not resubmit the request or repeat a vote. Check the [Stack status and next action]({{< relref "/docs/reference/operator-cli#operational-status" >}}). If the Composition phase is `Partial`, wait for a fresh observation. For `Failed` or `Blocked`, inspect the affected child before continuing.

## 8. Remove the lab {#cleanup}

Keep any records you need. With `Retain`, deleting the request leaves resources in place. In this lab the services and state live inside Kind. Remove only the cluster from step 1.

```bash
test "$(kubectl config current-context)" = "kind-$LAB" && kind delete cluster --name "$LAB"
kind get clusters
```

Confirm the lab name is gone and close the terminal to discard the session variables.

## Optional · Follow a value through NGINX {#endpoint}

After cleanup, repeat steps 1–6 in a new directory with curl and cmp. The two variants create the same Kubernetes names. In step 2, after copying `workflow.yaml` and **before** validation, select the [extended example](https://github.com/iacstack/iac-stack-controller/tree/bdba0a76782c215ec2fcbce78886fa31299c9332/examples/quickstart-composition/extra).

```bash
cp extra/workflow.yaml extra/catalog.json extra/values.yaml .
cp -R extra/catalog/web-pair/1.1.0 catalog/web-pair/
```

Use offer **1.1.0** instead of 1.0.0 from step 3 onward. Check its digest against the two new files. In the template, `bindings` maps the string `greeting` to the web Stack’s `spec.inputs.page`. In step 5 replace only the generation command.

```bash
printf '%s\n' '{"greeting":"Ola"}' > parameters.json
kubectl iacstack composition generate demo --template web-pair --version 1.1.0 \
  --parameters-file parameters.json --catalog web-catalog -n iacstack-quickstart > request.yaml
```

Check `parameters.greeting: Ola` in the request and review both plans as before. The [module](https://github.com/iacstack/iac-stack-controller/blob/bdba0a76782c215ec2fcbce78886fa31299c9332/examples/quickstart-composition/page/main.tf) writes `var.page` (`Ola`) to `index.html`. Its Terraform output `endpoint` uses the Service name. The web Stack selects only this public value with `spec.outputs: [endpoint]`. The extended workflow pipes `terraform output -json` into the execution result with `--collect-outputs`. After step 6, check the child.

```bash
kubectl get iacstack "$WEB" -n iacstack-quickstart \
  -o jsonpath='{.spec.inputs.page} {.status.outputPublication.state} {.status.outputs.endpoint}{"\n"}'
bash extra/check.sh "$WEB"
```

Expect `Ola Fresh http://iacstack-demo.iacstack-quickstart.svc:80/` and then `HTTP 200 Ola`. Public means readable in Stack status. The Service stays internal. The [script](https://github.com/iacstack/iac-stack-controller/blob/bdba0a76782c215ec2fcbce78886fa31299c9332/examples/quickstart-composition/extra/check.sh) requires a fresh matching endpoint, forwards the Service to localhost:18080 and compares the exact response body. Finish with step 8.

`dependsOn` orders the Stacks. A consumer can use `inputRefs` to read a producer’s declared output. [Output Contracts V2]({{< relref "/docs/platform-090/impact" >}}) tracks impact. Here the script reads the child directly. The parent does not relay the endpoint.

## Optional · Pass the endpoint to another Stack {#inputrefs}

In the previous exercise your terminal reads status. Here a third Stack, `probe`, checks NGINX from the Apply pod. Use a fresh Kind cluster and a new directory. Repeat steps 1–5 with the following two changes.

**Step 2** · After copying `workflow.yaml`, before validating it, select the extended workflow and the [1.2.0 offer](https://github.com/iacstack/iac-stack-controller/blob/bdba0a76782c215ec2fcbce78886fa31299c9332/examples/quickstart-composition/health/catalog/web-pair/1.2.0/template.yaml). Use `1.2.0` from step 3 onward and verify the new digest in both files.

```bash
cp extra/workflow.yaml health/catalog.json health/values.yaml .
cp -R health/catalog/web-pair/1.2.0 catalog/web-pair/
```

**Step 5** · Replace the generation command. Preview should show `echo → web → probe`. Submit as the same requester.

```bash
printf '%s\n' '{"greeting":"Ola"}' > parameters.json
kubectl iacstack composition generate demo --template web-pair --version 1.2.0 \
  --parameters-file parameters.json --catalog web-catalog -n iacstack-quickstart > request.yaml
```

The offer binds `Ola` to `web.inputs.page` and `probe.inputs.expected`. This fragment from the consumer shows where the URL comes from.

```yaml
dependsOn:
  - name: web
inputRefs:
  endpoint:
    stack: web
    output: endpoint
```

In step 6 approve Echo and NGINX after reviewing each plan. **Before waiting for the parent**, check the third plan. The Controller resolves `web` to the generated name and passes the fresh output to Terraform as `var.endpoint`. Keep the workflow’s controller claim enabled.

```bash
PROBE=$(kubectl get iacstackcomposition demo -n iacstack-quickstart \
  -o jsonpath='{.status.children[?(@.id=="probe")].name}')
kubectl wait -n iacstack-quickstart "iacstack/$PROBE" \
  --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"Workflow UID: "}{.status.execution.approval.workflowUID}{"\nPlan ID: "}{.status.execution.approval.planID}{"\n"}'
kubectl iacstack plan "$PROBE" -n iacstack-quickstart
```

Review the [module](https://github.com/iacstack/iac-stack-controller/blob/bdba0a76782c215ec2fcbce78886fa31299c9332/examples/quickstart-composition/health/probe/main.tf) and [script](https://github.com/iacstack/iac-stack-controller/blob/bdba0a76782c215ec2fcbce78886fa31299c9332/examples/quickstart-composition/health/probe/check.py). Expect only `terraform_data.health`, the internal URL `http://iacstack-demo.iacstack-quickstart.svc:80/` and `Ola`. Use the Plan ID of this exact attempt.

```bash
kubectl iacstack approve "$PROBE" -n iacstack-quickstart --plan-id PLAN_ID
kubectl wait -n iacstack-quickstart iacstackcomposition/demo \
  --for=jsonpath='{.status.phase}'=Ready --timeout=10m
kubectl get iacstack -n iacstack-quickstart
kubectl iacstack logs "$PROBE" -n iacstack-quickstart --step apply --container main
```

Look for three ready children and `HTTP 200 Ola`. A different body or status fails Apply. This check runs on creation or replacement of the Terraform resource. It provides no continuous monitoring. Clean up with step 8.
