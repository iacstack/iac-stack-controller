---
title: Prepare the legacy EKS PVC lab
description: Set up the EBS storage, workflow identity and review permissions for the manual quickstart.
weight: 11
---

The [legacy EKS PVC lab]({{< relref "/docs/eks-labs" >}}#setup) includes the whole setup and cleanup. Start in a new account and cluster reserved for the lab. Keep the original operator terminal open.

- [Check your cluster and account]({{< relref "/docs/eks-labs" >}}#identity).
- [Check EBS and install Argo]({{< relref "/docs/eks-labs" >}}#storage).
- [Review the IAM trust and EC2 permissions]({{< relref "/docs/eks-labs" >}}#trust).
- [Associate Pod Identity]({{< relref "/docs/eks-labs" >}}#pod-identity).
- [Install the controller]({{< relref "/docs/eks-labs" >}}#controller).

## Reviewer permissions {#reviewer}

[Check access as the reviewer]({{< relref "/docs/eks-labs" >}}#reviewer) after installation. Use the operator identity to submit the stack.
