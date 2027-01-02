---
title: Request a database or web environment
linkTitle: Composition
archiveVersion: v0.9.0
weight: 2
description: Preview a catalog request and follow its children without creating a second writer.
---

**Starting from scratch?** Follow the [Composition Quickstart on Kind]({{< relref "/docs/getting-started/composition-kind" >}}) with v0.9.2. This v0.9.0 guide assumes a configured catalog.

[Check discovery first]({{< relref "/docs/platform-090" >}}). Ask the platform team for a test offering, a single delivery channel and access to that destination. Use an empty private working directory, Python 3 and the same shell as the discovery step. Run one command at a time. Stop on any error.

## 1. Preview the database

The [example index](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/contract/conformance/platform-v1/catalog.json) describes `relational-database` version `1.0.0` with one logical child, `database`. It requires `size` and `dataClassification`. The string `sensitive` is a classification. Keep secrets out of parameters, outputs and receipts. The source in this example is fictitious. Use a preconfigured lab with the corresponding catalog or substitute your reviewed offering throughout.

```sh
kubectl iacstack catalog list --catalog payments-public -n payments
kubectl iacstack catalog describe relational-database --version 1.0.0 --catalog payments-public -n payments
printf '%s\n' '{"size":"medium","dataClassification":"sensitive"}' > params.json
kubectl iacstack composition generate payments-db --template relational-database --version 1.0.0 --catalog payments-public --parameters-file params.json -n payments -o yaml > request.yaml
kubectl iacstack composition validate -f request.yaml --catalog payments-public -n payments
kubectl iacstack composition preview -f request.yaml --catalog payments-public -n payments -o json
kubectl create --dry-run=server --validate=strict -n payments -f request.yaml
```

Check the approved version, digest and destination in `request.yaml`. The preview reports `validationScope=PublicSchema`, `specDigest`, configuration revision and logical IDs. With the exact [sample request](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/contract/conformance/platform-v1/request.json) the spec digest starts with `sha256:d74e57ea`. Compare **all** digits against the [expected preview](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/contract/conformance/platform-v1/preview.json). The dry run exercises admission without saving. Neither step creates an execution plan.

## 2. Deliver once

**GitOps destination.** Submit the reviewed YAML through the designated repository. Only the synchronizer writes. Check its authenticated revision and the admitted object. Save the verified creation receipt or use the recorded parent UID. Skip the direct command.

**Direct destination only.** This next command can start real work and incur costs. Use it once, only on an explicitly approved test destination with the intended catalog and an unused name. Receiving an index entry gives no submission or approval rights.

```sh
kubectl create --validate=strict -n payments -f request.yaml -o json > receipt.json
```

On success, match the namespace, name, admitted spec, generation and UID in the receipt to the trusted cluster and delivery record. A Kubernetes object alone cannot identify the submitter. With a complete verified receipt, run the following checks. Stop if the UID is empty or differs.

```sh
PARENT_UID=$(python3 -c 'import json; print(json.load(open("receipt.json"))["metadata"]["uid"])')
kubectl iacstack composition describe payments-db --uid "$PARENT_UID" -n payments -o json
```

**Lost response or 409.** Do not run CREATE again. Ignore any incomplete receipt. Read the original target only.

```sh
kubectl -n payments get iacstackcomposition payments-db -o json
```

Require authenticated evidence binding the submission to that UID and spec. A name match is insufficient. If the object is missing, replaced or cannot be attributed, keep the request pending with the operator. Never switch to GitOps, direct stacks or a different endpoint to recover the write.

## 3. Read the next action

Read `phase`, `reason` and `nextAction.actor/code/childID` together. Match `items[]` in the CLI to `status.children[]` on the parent.

| Observation | Next action |
|---|---|
| `Reserved`, `Progressing` or `Partial` | Let the controller stage and read back the full set. Inspect quota, policy and missing or stale rows. Do not patch a child. |
| `WaitingForRequest` | The operator checks the OnDemand child and submits an authorized [RunRequest]({{< relref "/docs/reference/run-requests" >}}) if needed. |
| `WaitingForApproval` | The reviewer verifies the child UID and reads the [current plan]({{< relref "/docs/operations/approval" >}}). A changed plan requires a fresh decision. |
| 403 or `Blocked` | Stop. Ask the operator to verify identity, namespace, grant, dependency and admission. A rejected approval never authorizes a retry. |
| `Unknown`, unavailable detail or uncertain effect | Preserve the receipt and check the native execution and target with their owner. Resolve uncertainty before any new operation. |

For `Ready` require a current true condition, matching parent generation and observed generation, expected template commit and digest, and all required children. For each authorized GET compare the child UID, parent UID annotation, logical ID, generation and observed generation. Reread the parent. A partial view or changed generation cannot prove convergence.

## A web environment follows the same path

A platform can publish a single package with `web-vpc` → `web-ec2` → `web-nginx`. Preview all three IDs and the two dependencies before submission. The compute child receives `vpc_id`, `subnet_id` and a **list** of `security_group_ids`. NGINX receives `instance_id` and an **object** for `host_vars`. Wait for fresh public values from each producer. Never write invented values to bypass a missing publication. The Kind exercise used controlled sources and an HTTP check. The [0.8.5 example](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/website/content/docs/labs/web-server.md) explains the individual stacks and involves AWS costs if run against AWS.

In the isolated [web fixture](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/e2e/variants/client.py) catalog, the `bundle` offering accepts `message`. Use the lab names only when the operator confirms the three web IDs and revision. The preview should show both dependencies. Stop if the generic six-child bundle appears. For GitOps review the file in the repository and confirm the revision delivered by the synchronizer. For a separate direct destination follow step 2 with this example’s file and name. Compare specs while keeping the distinct UIDs of the two destinations.

```sh
printf '%s\n' '{"message":"served-by-kind"}' > web-params.json
kubectl iacstack catalog describe bundle --version 1.0.0 --catalog lab-public -n payments
kubectl iacstack composition generate web-demo --template bundle --version 1.0.0 --catalog lab-public --parameters-file web-params.json -n payments -o yaml > web.yaml
kubectl iacstack composition preview -f web.yaml --catalog lab-public -n payments -o json
```

Deleting the parent retains suspended children and can leave resources billing. Read the [lifecycle rules]({{< relref "/docs/platform-090/installation" >}}) before cleanup.
