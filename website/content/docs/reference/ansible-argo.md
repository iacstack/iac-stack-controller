---
title: "Ansible on Argo · Candidate"
description: "Review a playbook and verify its postconditions."
weight: 42
---

**Candidate · PR #177 · f606b7e · contract 0.8.5.** This is an isolated reference for trusted projects. No published image or cluster qualification. The web lab used a different runner.

## 1. Prepare a project

Start in `references/workflows/ansible/argo` in the separate review checkout. Use a reviewed HTTPS Git project with a full commit SHA. The example checks a local input. Replace both files for a real target. Make the last health task unique and fail on any unhealthy host.

{{< quickstart-extra "inventory.yml" >}}
```yaml
all:
  hosts:
    localhost:
      ansible_connection: local
      ansible_python_interpreter: "{{ ansible_playbook_python }}"
```
{{< /quickstart-extra >}}

{{< quickstart-extra "playbook.yml" >}}
```yaml
---
- name: Verify the declared title locally
  hosts: localhost
  gather_facts: false
  tasks:
    - name: Check the typed input
      ansible.builtin.assert:
        that:
          - deployment.title is defined
          - deployment.title is string
          - deployment.title | length > 0
        quiet: true
```
{{< /quickstart-extra >}}

Allow one exact source in `platform.json`. Replace the dummy revision in both files. For dynamic targets require stable target keys in `bindingInputs`, validate tenant and types at admission and use these keys in the inventory. The empty list is for fixed localhost only. Review executable dependencies before enrollment.

{{< quickstart-extra "platform.json" >}}
```json
{
  "approvedSources": [
    {
      "sourceRef": {
        "repository": "https://github.com/iacstack/iac-stack-controller.git",
        "path": "references/workflows/ansible/argo/examples/local-project",
        "version": "1111111111111111111111111111111111111111"
      },
      "requiredInputs": [
        "title"
      ],
      "optionalInputs": [],
      "bindingInputs": [],
      "healthTask": "Check the typed input",
      "checkMode": true
    }
  ]
}
```
{{< /quickstart-extra >}}

## 2. Match the image to the volume

Supply the verified 0.8.5 CLI binary as `image/iacstack`. Export its binary SHA-256 as CLI_SHA256 and two available positive IDs as RUN_UID and RUN_GID. The image creates a named user and group. With your own image, retain its resolvable non-root user. Match the Pod security context and PVC group to the image.

```bash
docker build --build-arg RUN_UID --build-arg RUN_GID --build-arg CLI_SHA256 -t ansible-reference:local image
docker run --rm ansible-reference:local sh -ec 'id -un && id -gn && test -w "$HOME"'
```

Core, Ansible Runner, Python, pip, Git and CLI are generic. Pin roles and collections in `requirements.yml` and SDKs in `requirements.txt`. Provide transport binaries in the approved environment. Prepare checks HOME and /work, pins the checkout, installs dependencies and freezes inputs under `deployment` on a private RWO PVC per attempt.

## 3. Register the reference

The operator prepares a private Argo artifact repository, StorageClass, ServiceAccount and native profile with reviewDigest, authorization and ControllerClaimV1. In Kustomize replace the placeholder with the reviewed image digest and set fsGroup as needed. Check the rendered template against the profile before registration. Use the same authorized namespace throughout.

{{< quickstart-extra "workflow.yaml" >}}
```yaml
apiVersion: argoproj.io/v1alpha1
kind: WorkflowTemplate
metadata:
  name: ansible-reference
spec:
  entrypoint: run
  serviceAccountName: iacstack-runner
  activeDeadlineSeconds: 7200
  securityContext:
    runAsNonRoot: true
  arguments:
    parameters:
    - name: intent
  volumeClaimTemplates:
  - metadata:
      name: work
    spec:
      accessModes:
      - ReadWriteOnce
      resources:
        requests:
          storage: 2Gi
  volumeClaimGC:
    strategy: OnWorkflowSuccess
  volumes:
  - name: reference
    configMap:
      name: ansible-reference-kit
  templates:
  - name: run
    steps:
    - - name: prepare
        template: prepare
    - - name: check
        template: check
    - - name: manual-approval
        template: approval
        arguments:
          parameters:
          - name: iacstack-approval-request
            value: '{{steps.check.outputs.parameters.envelope}}'
    - - name: authorization
        template: authorization
        arguments:
          parameters:
          - name: approval
            value: '{{steps.manual-approval.outputs.parameters.approval}}'
          - name: plan-id
            value: '{{steps.check.outputs.parameters.plan-id}}'
    - - name: apply
        template: apply
        arguments:
          parameters:
          - name: approval
            value: '{{steps.manual-approval.outputs.parameters.approval}}'
          - name: plan-id
            value: '{{steps.check.outputs.parameters.plan-id}}'
        when: '{{steps.manual-approval.outputs.parameters.approval}} == Approve'
  - name: prepare
    outputs:
      parameters:
      - name: execution-binding
        globalName: execution-binding
        valueFrom:
          path: /tmp/resolved-source
    container:
      image: localhost/ansible-reference-runner:configure-me
      imagePullPolicy: IfNotPresent
      command:
      - python
      - /reference/runner.py
      args:
      - prepare
      env:
      - name: INTENT
        value: '{{workflow.parameters.intent}}'
      - name: WORKFLOW
        value: '{{workflow.name}}'
      - name: IACSTACK_WORKFLOW_UID
        value: '{{workflow.uid}}'
      - name: PYTHONDONTWRITEBYTECODE
        value: '1'
      volumeMounts:
      - name: reference
        mountPath: /reference
        readOnly: true
      - name: work
        mountPath: /work
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop:
          - ALL
  - name: check
    container:
      image: localhost/ansible-reference-runner:configure-me
      imagePullPolicy: IfNotPresent
      command:
      - python
      - /reference/runner.py
      args:
      - check
      env:
      - name: INTENT
        value: '{{workflow.parameters.intent}}'
      - name: WORKFLOW
        value: '{{workflow.name}}'
      - name: IACSTACK_WORKFLOW_UID
        value: '{{workflow.uid}}'
      - name: PYTHONDONTWRITEBYTECODE
        value: '1'
      volumeMounts:
      - name: reference
        mountPath: /reference
        readOnly: true
      - name: work
        mountPath: /work
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop:
          - ALL
    outputs:
      parameters:
      - name: envelope
        globalName: approval-request
        valueFrom:
          path: /tmp/iacstack-approval-request
      - name: execution-progress
        globalName: execution-progress
        valueFrom:
          path: /tmp/execution-state
      - name: plan-id
        valueFrom:
          path: /tmp/plan-id
      artifacts:
      - name: plan-review-text
        path: /tmp/review.txt
        archive:
          none: {}
  - name: approval
    suspend:
      duration: 1h
    inputs:
      parameters:
      - name: approval
        default: Reject
        enum:
        - Reject
        - Approve
      - name: iacstack-approval-request
    outputs:
      parameters:
      - name: approval
        valueFrom:
          supplied: {}
          default: Reject
  - name: authorization
    outputs:
      parameters:
      - name: authorization-request
        globalName: authorization-request
        valueFrom:
          path: /tmp/authorization-request
      - name: execution-result
        globalName: execution-result
        valueFrom:
          path: /tmp/execution-result
    container:
      image: localhost/ansible-reference-runner:configure-me
      imagePullPolicy: IfNotPresent
      command:
      - python
      - /reference/runner.py
      args:
      - authorization
      env:
      - name: INTENT
        value: '{{workflow.parameters.intent}}'
      - name: WORKFLOW
        value: '{{workflow.name}}'
      - name: IACSTACK_WORKFLOW_UID
        value: '{{workflow.uid}}'
      - name: PYTHONDONTWRITEBYTECODE
        value: '1'
      - name: APPROVAL
        value: '{{inputs.parameters.approval}}'
      - name: PLAN_ID
        value: '{{inputs.parameters.plan-id}}'
      volumeMounts:
      - name: reference
        mountPath: /reference
        readOnly: true
      - name: work
        mountPath: /work
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop:
          - ALL
    inputs:
      parameters:
      - name: approval
      - name: plan-id
  - name: apply
    outputs:
      parameters:
      - name: execution-result
        globalName: execution-result
        valueFrom:
          path: /tmp/execution-result
    container:
      image: localhost/ansible-reference-runner:configure-me
      imagePullPolicy: IfNotPresent
      command:
      - python
      - /reference/runner.py
      args:
      - apply
      env:
      - name: INTENT
        value: '{{workflow.parameters.intent}}'
      - name: WORKFLOW
        value: '{{workflow.name}}'
      - name: IACSTACK_WORKFLOW_UID
        value: '{{workflow.uid}}'
      - name: PYTHONDONTWRITEBYTECODE
        value: '1'
      - name: APPROVAL
        value: '{{inputs.parameters.approval}}'
      - name: PLAN_ID
        value: '{{inputs.parameters.plan-id}}'
      volumeMounts:
      - name: reference
        mountPath: /reference
        readOnly: true
      - name: work
        mountPath: /work
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop:
          - ALL
    inputs:
      parameters:
      - name: approval
      - name: plan-id
```
{{< /quickstart-extra >}}

```bash
kubectl kustomize . > rendered.yaml
yq eval 'select(.kind == "WorkflowTemplate")' rendered.yaml > template.yaml
iacstack contract validate template.yaml --profile contract-profile.json
iacstack contract test template.yaml --profile contract-profile.json
kubectl apply -n "$NS" -f rendered.yaml
kubectl iacstack workflows list -n "$NS" --engine argo
```

## 4. Request and review one run

Save the edited intention as stack.yaml. Use a fresh request name. OnDemand waits for a request. Retain leaves the target in place.

{{< quickstart-extra "stack.yaml" >}}
```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: ansible-example
spec:
  workflowRef:
    name: ansible-reference
  sourceRef:
    repository: https://github.com/iacstack/iac-stack-controller.git
    path: references/workflows/ansible/argo/examples/local-project
    version: "1111111111111111111111111111111111111111"
  reconciliation:
    mode: OnDemand
  lifecycle:
    deletionPolicy: Retain
  inputs:
    title: Hello from IaC Stack
```
{{< /quickstart-extra >}}

```bash
kubectl apply -n "$NS" -f stack.yaml
STACK=ansible-example
kubectl iacstack run "$STACK" -n "$NS" --name example-01
kubectl iacstack request example-01 -n "$NS"
kubectl iacstack status "$STACK" -n "$NS"
```

Check validates syntax or runs check mode only for qualified projects. Neither predicts an exact Terraform plan or proves NoChanges. At Pending, use the private reviewer connection. Compare the request, workflow UID, revision, target binding, bundle and evidence against the approved inventory and inputs. Stop on any mismatch.

```bash
kubectl iacstack status "$STACK" -n "$NS"
PLAN_ID=$(kubectl -n "$NS" get iacstack "$STACK" -o json |
  jq -er '.status.execution | select(.approvalState=="Pending" and .workflowUID==.approval.workflowUID) | .approval.planID | select(length>0)')
kubectl iacstack plan "$STACK" -n "$NS"
```

Only after reviewing the entire artifact for that ID, confirm the attempt is still current and approve once. Otherwise stop.

```bash
kubectl iacstack approve "$STACK" -n "$NS" --plan-id "$PLAN_ID"
```

## 5. Confirm the result

Rejection or expiry blocks Apply. Approval precedes technical authorization. Apply recomputes the token, claims once and runs Ansible Runner. Check changed/failed, the playbook health task for every host and Verified on the same attempt. Zero changes still requires verification. Investigate failures and retained PVCs before any new request. Never retry an uncertain mutation automatically. This reference has no destroy or scheduled drift.

```bash
kubectl iacstack steps "$STACK" -n "$NS" --verbose
kubectl iacstack request example-01 -n "$NS"
```
[EKS · S3]({{< relref "/docs/eks-labs/s3" >}}) · [Ansible]({{< relref "/docs/reference/ansible-argo" >}}) · [Lab: Web Server]({{< relref "/docs/labs/web-server" >}}) · [Backstage]({{< relref "/docs/labs/backstage" >}})
