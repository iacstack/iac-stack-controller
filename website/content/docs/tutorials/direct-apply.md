---
title: Direct apply
weight: 10
---

1. Register the `direct` workflow for a disposable namespace with controller authorization disabled.
2. Create a stack that points to a small module, such as a ConfigMap. Watch validate, plan, and apply in Argo.
3. Change a stack input. Check the new execution, the stack result, and the updated ConfigMap.

This is the first tutorial. The workflow maintains state between runs and uses the same declared stack for subsequent reconciliations.
