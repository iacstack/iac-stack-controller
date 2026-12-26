---
title: Run on demand or monitor drift
description: Choose a trigger and check the evidence before allowing a change.
weight: 5
---

Development preview, 2026-12-25. Use the source tree and matching CLI. These commands inspect local files. They require no cluster.

```sh
go build -mod=readonly -o ./iacstack ./cmd/iacstack
./iacstack contract validate examples/typed-inputs/argo.yaml --output json
./iacstack contract test examples/typed-inputs/tekton.yaml --case C09 --output json
```

## Run on demand

Choose this for a bounded task such as verifying a service. Open `examples/day2-ondemand/stack.yaml`. Select the enrolled target and the verify operation. Keep OnDemand and Retain. Registration leaves the stack Idle. A separate request names the target and pins the generation. Inspect the request and execution UIDs before interpreting the result. An event may request a check. It cannot approve a change.

## Monitor and repair drift

Choose Continuous when another stack needs durable readiness. First sync can change infrastructure even with ReadOnly scheduled checks. ReadOnly detects a difference. Reconcile can propose a repair when eligible. Require a current review where policy calls for one, then verify technical authorization, claim and the postcondition. If observation stops, treat the duration as unknown. A failed notification needs its own recovery.

Compare `examples/composable-pipeline/direct`, `manual` and `combined`. Keep a single writer for each physical target. Freeze the previous pipeline before handover. After a timeout, inspect receipts and actual state before allowing another attempt. See `examples/orchestration/v1/migration.md`.

For a first evaluation, record which system owns the state, what can run at registration, who approves and which receipt proves success. See [approval and permissions]({{< relref "/docs/operations/approval" >}}).
