---
title: Manual approval workflow
weight: 20
---

Start in the isolated cluster from [Install with Helm]({{< relref "/docs/getting-started/helm" >}}). In [Consumer examples]({{< relref "/docs/tutorials/consumer-examples" >}}), complete only the installation section. It downloads the manifests, registers the governed-lab alias and requires a default dynamic StorageClass. Keep the same context and working directory.

## 1. Find the waiting attempt

```bash
kubectl apply -f consumer-manual.yaml
kubectl -n platform-system get iacstack consumer-manual -w
```

When the attempt is waiting for manual approval, stop the watch. Read the current workflow name from the stack. On the first creation the target should still be absent.

```bash
WORKFLOW=$(kubectl -n platform-system get iacstack consumer-manual -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WORKFLOW"
kubectl -n iacstack-quickstart get cm consumer-manual --ignore-not-found
```

## 2. Review and decide

[Open the Argo UI]({{< relref "/docs/operations/argo-ui" >}}). Select that workflow, open **plan → Logs → main**, and confirm the resource address, action and proposed message. Open the running **approval** node, select **Approve** and resume. The release template defaults to Reject and suspends for up to 24 hours. The consumer guide also shows the equivalent CLI command.

## 3. Verify approval, then reject an update

After completion, expect Verified and a ConfigMap with the message Hello from manual. Record its UID and value.

```bash
kubectl -n platform-system get iacstack consumer-manual -o json | jq '.status'
kubectl -n iacstack-quickstart get cm consumer-manual --ignore-not-found \
  -o custom-columns=UID:.metadata.uid,MESSAGE:.data.message
```

Submit an update to reject.

```bash
kubectl -n platform-system patch iacstack consumer-manual --type merge \
  -p '{"spec":{"inputs":{"message":"Review this update"}}}'
kubectl -n platform-system get iacstack consumer-manual -w
```

At the new gate, repeat step 1 to retrieve the new workflow name. Review this update and select **Reject**. Repeat the status and ConfigMap queries above. Expect `Blocked / ApprovalRejected`, a skipped apply, and the original UID and message.

## What the enhanced EKS template adds

The SG attempt was waiting at the yellow approval node. The plan and governance reports were already available.

![SG workflow graph with a waiting gate and review artifacts]({{< site-asset "images/tutorials/manual-sg-graph.png" >}})

In the lab, open **plan-review** and **policy-review** in the workflow artifacts before resuming **manual-approval**. Match their plan fingerprints and read the complete diff in **Plan → Logs → main**. The release exercise above uses the native plan log and a single approval field.

![Argo approval form with decision, change ticket and review comments]({{< site-asset "images/tutorials/manual-sg-gate.png" >}})

The PROD lab profile required a ticket and comment after resume. UAT accepted both empty. In the approved SG run EC2 confirmed creation. In a separate rejected update the target and S3 state version were preserved. The shared reviewer account recorded in Argo identifies the credential used. Individual attribution remains unverified.

[OPA governance]({{< relref "/docs/tutorials/opa-governance" >}}) · [Cleanup and state ownership]({{< relref "/docs/operations/helm-lifecycle" >}})
