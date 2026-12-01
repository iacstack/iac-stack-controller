---
title: Manual approval
weight: 20
---

1. Register `manual-approval` with controller authorization enabled and submit a change.
2. Wait for Argo to pause after plan. Open the plan summary and choose **Approve** or **Reject**.
3. Verify that an approved attempt obtains and claims authorization before applying the reviewed plan. A rejected attempt reports its outcome and preserves the target.

Human approval decides whether the change is acceptable. Controller authorization confirms that the attempt can still apply the current intent.
