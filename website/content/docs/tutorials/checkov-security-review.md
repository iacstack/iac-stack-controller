---
title: Checkov security review
weight: 40
---

1. Run validate and plan, then scan the resulting plan with Checkov.
2. Publish a summary for the approval step and keep the full report as an artifact. Try an informational policy first, then a blocking policy using selected checks or severity where supported.
3. Verify that a blocked plan leaves the target unchanged. In the informational path, review the findings, approve, and obtain controller authorization before apply.
