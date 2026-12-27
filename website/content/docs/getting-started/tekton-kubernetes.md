---
title: Tekton Quickstart · Kubernetes with PVC
description: Create a ServiceAccount with OpenTofu on an existing cluster using its StorageClass.
weight: 16
---

**v0.8.0 · Tekton Pipelines** Create a ServiceAccount with OpenTofu on an existing cluster using its StorageClass.

## 1–2. Check the environment and prepare the platform

Complete the [shared setup]({{< relref "/docs/getting-started/tekton-setup" >}}) for the `pvc` profile. Start in a private Git repository with a fresh output directory. Set `SC` to the class used by both PVCs. On EKS Auto Mode check the `ebs.csi.eks.amazonaws.com` provisioner.

## 3. Generate, validate and register the Pipeline

```bash
set -euo pipefail
kubectl config current-context
WF=tekton-hello EXEC=tekton-pvc STACK=hello-stack
kubectl iacstack generate workflow --engine tekton --tool opentofu \
  --name "$WF" --preset manual-approval --service-account qs-pvc \
  --backend pvc --storage-class "$SC" \
  --scripts-repository "$KIT_URL" --scripts-path workflow --scripts-revision "$KIT_SHA" \
  --runner-image "$RUNNER_IMAGE" --output "$WF"
kubectl iacstack contract validate "$WF/workflow.yaml"
kubectl iacstack contract test "$WF/workflow.yaml" --case C09
git add -- "$WF"
git diff --cached -- "$WF"
```

Check the image digest, commit, account and backend. C09 runs offline. After review, register only the Pipeline on the cluster.

```bash
git commit -m "Register $WF" -- "$WF"
kubectl -n "$EXEC" apply -f "$WF/workflow.yaml"
kubectl iacstack workflows describe "$WF" --engine tekton -n "$EXEC"
```

## 4. Submit the stack intent

The example uses `Continuous`. Creating the stack starts the plan.

```bash
sed "s/KIT_SHA/$KIT_SHA/g" "$LAB/pvc-stack.yaml" > "$SESSION/stack.yaml"
cat "$SESSION/stack.yaml"
kubectl create -f "$SESSION/stack.yaml"
kubectl iacstack status "$STACK" -n platform-system
kubectl iacstack steps "$STACK" -n platform-system --verbose
```

## 5. Review and approve the plan

Follow the [current plan review]({{< relref "/docs/getting-started/tekton-review" >}}). Expect one create and no other action. After `Ready / Verified / Confirmed`, verify the target.

## 6. Verify the execution and resource

```bash
kubectl -n "$EXEC" get pvc
kubectl -n iacstack-quickstart get sa hello-stack -o json |
  jq '{uid:.metadata.uid,message:.metadata.annotations.message,automount:.automountServiceAccountToken}'
```

Expect two `Bound` PVCs, `Hello from Tekton` and `automount=false`.

## 7. Optional drift, destroy and cleanup

The documented Tekton drift exercise uses [EKS/S3]({{< relref "/docs/getting-started/tekton-drift" >}}). Do not run its AWS commands in this PVC scenario. Continue to destroy here.

Request a new destruction plan, review it and approve only after verifying the target. Finish with [example cleanup]({{< relref "/docs/getting-started/tekton-review" >}}#cleanup).
