---
title: Get started
description: Install the controller and reconcile your first stack in a sandbox.
weight: 10
---

Try a stack in a disposable Kind cluster or reuse an Argo Workflows installation in a development cluster.

1. Install or verify Argo Workflows and its CRDs.
2. Install IaC Stack Controller in the cluster.
3. Register a compatible workflow and its dedicated ServiceAccount.
4. Declare an `IaCStack` and check the resulting workflow and managed resource.
5. Change an input and observe a new reconciliation.

The release tutorial uses a ConfigMap and a Kubernetes state backend. The Helm release and standalone tutorial manifests are being prepared. The existing [development quickstart](https://github.com/iacstack/iac-stack-controller/blob/import-standalone-controller/docs/development-quickstart.md) builds the images and runs the Kind harness from source.

[Direct apply tutorial]({{< relref "/docs/tutorials/direct-apply" >}})
