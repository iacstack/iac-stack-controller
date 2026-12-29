---
title: Run on demand or monitor drift
description: Choose a trigger and check the evidence before allowing a change.
weight: 5
---

Choose `OnDemand` for an individual operation. Use `Continuous` for a resource that should keep matching its declaration. Both engines follow the same stack API.

## Run on demand

An eligible `OnDemand` stack stays `Idle` until you submit a request. Start with the [local Day 2 example]({{< relref "/docs/tutorials/ondemand-day2" >}}) or [send one request from Kind]({{< relref "/docs/tutorials/reconciliation-triggers" >}}#run-once). `run` submits the request. `request` reads the receipt. The workflow may still require approval.

## Monitor and repair drift

A `Continuous` stack can provision on creation. Choose an [interval or cron schedule]({{< relref "/docs/tutorials/reconciliation-triggers" >}}). Use [read-only checks]({{< relref "/docs/tutorials/read-only-drift" >}}) for detection or [remediation windows]({{< relref "/docs/tutorials/reconciliation-triggers" >}}#windows) to limit when periodic repairs can start. Keep a single writer for the target. After a timeout inspect the receipt and actual state before retrying.

[Try drift in Kind]({{< relref "/docs/getting-started/quickstart" >}}#verified) · [Verify a Tekton repair in EKS]({{< relref "/docs/eks-labs/s3" >}}?engine=tekton#verified) · [Approval and permissions]({{< relref "/docs/operations/approval" >}})
