---
title: Web server lab
linkTitle: Web server
description: "From VPC to verified HTML over SSM."
weight: 31
---

Build a network, one managed instance and a page. Use the same graph in [Backstage]({{< relref "/docs/labs/backstage" >}}). The EKS exercise on 0.8.5 verified this sequence with a dedicated Ansible workflow using ansible-playbook. These sanitized manifests require your own approved roots and profiles. The generic PR #177 runner has no destroy support.

## 1. Platform prerequisites

- Use a dedicated sandbox with EKS, Controller, CRDs and CLI 0.9.1, Argo Workflows 4.1.7, private TLS review access, isolated versioned S3 state keys with locking, private artifacts and separate workload identities. Check account, region, context and costs including compute, storage, public IPv4, NAT if used and traffic. Reserve cleanup time.
- The operator supplies the approved AMI, instance profile, SSM agent and outbound connectivity, scoped runner identity, Session Manager plugin, private transfer bucket and pinned transport dependencies and role. Test SSM readiness after EC2 creation. No inbound HTTP or SSH is needed.
- Reuse approved Argo templates, or install their reviewed bundle and register aliases in the Controller profile with manual approval, reviewDigest, authorization and claim. Require typed output collection for Terraform and an Ansible profile qualified for both apply and removal. The NGINX and S3 Quickstarts do not include these lab profiles.

```bash
set -euo pipefail
NS=web-demo
ARGO_NS=argo-workflows
kubectl config current-context
aws sts get-caller-identity --query Account
kubectl -n "$ARGO_NS" get workflowtemplates
kubectl iacstack workflows list -n "$ARGO_NS" --engine argo
kubectl -n "$NS" get iacstacks
```

Start with an empty namespace and new state keys. The reviewed Terraform 1.17.2 roots used hashicorp/aws 6.75.0, terraform-aws-modules/vpc/aws 6.9.0, security-group/aws 6.0.0 and ec2-instance/aws 6.4.1 under the same publisher. They add platform defaults and expose the outputs below. Direct execution of upstream modules was not tested.

The operator syncs manually. This exercise did not validate Argo CD. Use `web-demo` in every manifest and command. Set ARGO_NS to the actual workflow namespace.

## 2. Save three intentions

Replace example.org, the illustrative SHA, paths and aliases with approved bindings. Keep the filenames. Never place secrets in public outputs. VPC publishes two strings and an array. EC2 consumes them and publishes a string and an object. Ansible consumes both. BUILD_ID is informational metadata.

{{< quickstart-extra "web-vpc.yaml" >}}
```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStack
metadata:
  name: web-vpc
  namespace: web-demo
spec:
  workflowRef:
    name: web-vpc
  sourceRef:
    repository: https://example.org/platform/modules.git
    path: roots/vpc
    version: '1111111111111111111111111111111111111111'
  reconciliation:
    mode: Continuous
  lifecycle:
    deletionPolicy: Retain
  inputs:
    cidr: 10.42.0.0/16
  outputs:
  - vpc_id
  - subnet_id
  - security_group_ids
```
{{< /quickstart-extra >}}

{{< quickstart-extra "web-ec2.yaml" >}}
```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStack
metadata:
  name: web-ec2
  namespace: web-demo
spec:
  workflowRef:
    name: web-ec2
  sourceRef:
    repository: https://example.org/platform/modules.git
    path: roots/ec2
    version: '1111111111111111111111111111111111111111'
  reconciliation:
    mode: Continuous
  lifecycle:
    deletionPolicy: Retain
  inputs:
    instance_type: t3.micro
  dependsOn:
  - name: web-vpc
  inputRefs:
    vpc_id:
      stack: web-vpc
      output: vpc_id
    subnet_id:
      stack: web-vpc
      output: subnet_id
    security_group_ids:
      stack: web-vpc
      output: security_group_ids
  outputs:
  - instance_id
  - host_vars
```
{{< /quickstart-extra >}}

{{< quickstart-extra "web-nginx.yaml" >}}
```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStack
metadata:
  name: web-nginx
  namespace: web-demo
spec:
  workflowRef:
    name: web-nginx
  sourceRef:
    repository: https://example.org/platform/modules.git
    path: roots/nginx
    version: '1111111111111111111111111111111111111111'
  reconciliation:
    mode: Continuous
  lifecycle:
    deletionPolicy: Retain
  inputs:
    listen_port: 80
  dependsOn:
  - name: web-ec2
  inputRefs:
    instance_id:
      stack: web-ec2
      output: instance_id
    host_vars:
      stack: web-ec2
      output: host_vars
  executionData:
  - BUILD_ID
```
{{< /quickstart-extra >}}

## 3. Sync and review each change

```bash
kubectl apply --dry-run=server --validate=strict -n "$NS" -f web-vpc.yaml -f web-ec2.yaml -f web-nginx.yaml
kubectl apply -n "$NS" -f web-vpc.yaml -f web-ec2.yaml -f web-nginx.yaml
kubectl -n "$NS" get iacstacks
STACK=web-vpc
```

Continuous starts the chain. DependencyBlocked is expected until the producer is ready with Fresh outputs. With the [private reviewer connection]({{< relref "/docs/eks-labs/s3" >}}#review), repeat this cycle per Pending attempt. Review CIDR, subnet and egress first. For web-ec2 verify the published IDs, one instance, approved AMI, encrypted disk and SSM profile. For web-nginx match the instance and page revision.

```bash
kubectl get iacstack "$STACK" -n "$NS"
PLAN_ID=$(kubectl -n "$NS" get iacstack "$STACK" -o json |
  jq -er '.status.execution | select(.approvalState=="Pending" and .workflowUID==.approval.workflowUID) | .approval.planID | select(length>0)')
kubectl iacstack plan "$STACK" -n "$NS"
```

Only after reviewing the entire artifact for that ID, confirm the attempt is still current and approve once. Otherwise stop.

```bash
test "$PLAN_ID" = "$(kubectl -n "$NS" get iacstack "$STACK" -o jsonpath='{.status.execution.approval.planID}')"
kubectl iacstack approve "$STACK" -n "$NS" --plan-id "$PLAN_ID"
```

```bash
kubectl iacstack steps "$STACK" -n "$NS" --verbose
kubectl -n "$NS" get iacstack "$STACK" -o json | jq '.status | {execution: .execution.reason, outputPublication, outputs}'
```

Require Verified and confirmed execution for that workflow before continuing. Set STACK=web-ec2 and repeat. Before approving STACK=web-nginx, verify SSM shows Online.

```bash
INSTANCE=$(kubectl -n "$NS" get iacstack web-ec2 -o json | jq -er 'select(.status.outputPublication.state=="Fresh") | .status.outputs.instance_id')
aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$INSTANCE" --query 'InstanceInformationList[].PingStatus'
```

## 4. Verify the page

Open a tunnel in one terminal. In a second, compare the body with expected.html rendered from the approved playbook for this stack. Check the title and heading too.

```bash
aws ssm start-session --target "$INSTANCE" --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["80"],"localPortNumber":["18080"]}'
```

```bash
test -s expected.html
curl -fsS -o actual.html -w '%{http_code}\n' http://127.0.0.1:18080/
cmp expected.html actual.html
```

Save the independently rendered reference before the first comparison. Keep the same reference for sequences 1 and 2. Never use the altered response as the baseline.

## 5. Repeat, then repair a controlled change

The operator prepares one IaCStackReconcileRequest named web-nginx with the current stackUID and sequence 0. For an idle, newly seeded slot, verify its UID and sequence, then increment once. Repeat review and check changed=0, failed=0 and identical HTML.

```bash
kubectl -n "$NS" get iacstack web-nginx -o jsonpath='{.metadata.uid}'
kubectl -n "$NS" get iacstackreconcilerequest web-nginx -o yaml
kubectl -n "$NS" patch iacstackreconcilerequest web-nginx --type=json \
  -p='[{"op":"test","path":"/spec/sequence","value":0},{"op":"replace","path":"/spec/sequence","value":1}]'
```

Optional in the sandbox only. Ask the authorized operator to change just the heading through SSM. Repeat curl and cmp. HTTP may still return 200 while cmp fails. Run this expected mismatch in the second terminal and return to the operator shell. Once sequence 1 is complete, request correction explicitly. No automatic HTML detector was exercised.

```bash
kubectl -n "$NS" patch iacstackreconcilerequest web-nginx --type=json \
  -p='[{"op":"test","path":"/spec/sequence","value":1},{"op":"replace","path":"/spec/sequence","value":2}]'
```

Approve the new attempt separately. Check the recap and identical content again. For uncertain delivery, inspect the existing sequence before doing anything else.

## 6. Remove in reverse order

Stop the tunnel and coordinate GitOps to prevent reapplication. Retain preserves resources on deletion. Keep dependencies intact. Run this block first for web-nginx, then change STACK to web-ec2 and finally web-vpc. Stop on any unconfirmed result.

```bash
STACK=web-nginx
kubectl -n "$NS" patch iacstack "$STACK" --type=merge -p '{"spec":{"lifecycle":{"destroy":true}}}' -o json |
  jq -er '[.metadata.uid,.metadata.generation] | @tsv' > "$STACK.destroy.tsv"
kubectl -n "$NS" get iacstack "$STACK" -o json | jq '.status.execution | {intent: .intent.operation,workflowUID,approvalState}'
```

Wait for destroy and Pending. Repeat step 3 for that Plan ID only. Check removal and the matching workflow before proceeding.

In another shell restore `NS=web-demo`, the exact stack name and the same cluster. Transfer only the UID and generation in the matching `.destroy.tsv` receipt through a trusted channel.

```bash
read -r UID_EXPECTED GENERATION < "$STACK.destroy.tsv"
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=12m
kubectl -n "$NS" get iacstack "$STACK" -o json |
  jq -e --arg u "$UID_EXPECTED" --argjson g "$GENERATION" '
    .metadata.uid==$u and .metadata.generation==$g and .status.observedGeneration==$g and
    (.status.execution | .result=="Destroyed" and .reason=="Verified" and .closure=="Confirmed")'
```

After all three confirmations verify instance termination, network removal, empty managed state and no locks. Remove only these lab objects. Preserve audit evidence. The operator reviews residual disks, transfer objects, versioned buckets and ongoing charges.

```bash
kubectl -n "$NS" delete iacstackreconcilerequest web-nginx
kubectl -n "$NS" delete iacstack web-nginx
kubectl -n "$NS" delete iacstack web-ec2
kubectl -n "$NS" delete iacstack web-vpc
```
[EKS]({{< relref "/docs/eks-labs/s3" >}}) · [Ansible]({{< relref "/docs/reference/ansible-argo" >}}) · [Web server lab]({{< relref "/docs/labs/web-server" >}}) · [Backstage]({{< relref "/docs/labs/backstage" >}})
