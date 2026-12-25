---
title: Clean up the manual EKS lab
description: Verify destruction before removing the state volume and revoke temporary access.
weight: 13
---

Use the original operator session and the recorded lab identifiers. `Retain` leaves the group in AWS if you only delete the stack.

- **Manual creation succeeded.** [Request destruction and review the new plan]({{< relref "/docs/eks-labs" >}}#cleanup).
- **Creation rejected.** [Verify rejection and absence of resources]({{< relref "/docs/eks-labs/manual-reject" >}}#verify-rejection).
- **Destroy rejected, failed or uncertain.** Stop. Preserve state and permissions until you verify the actual group and execution.

## After a successful destroy {#verify-destroy}

[Confirm destruction and remove state]({{< relref "/docs/eks-labs" >}}#verify-destroy) only for the recorded stack UID and zero AWS matches.

## Revoke access {#revoke}

[Revoke the temporary association, policy and role]({{< relref "/docs/eks-labs" >}}#revoke) and remove the lab releases. Check retained storage for ongoing charges.
