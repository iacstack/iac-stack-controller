---
title: Prepare a destination and plan the return to 0.8.7
linkTitle: Installation and recovery
weight: 1
description: Select the smallest profile, test authorization and keep a safe path back to direct stacks.
---

Start with a backed-up 0.8.7 installation or a clean test namespace. Keep the existing engine, state backend, locks, workload identities and workflow registrations under their owners' control. The controller coordinates work. The registered workflow plans, applies and verifies it.

## Inspect before changing the cluster

From the reviewed checkout, use Helm and Python 3. These two commands render the default chart and print the rollback tool's usage. They do not install software or roll back a release.

```sh
helm template candidate charts/iacstack-controller -n platform --include-crds > rendered.yaml
python3 scripts/downgrade-controller.py --help
```

Expect seven CRDs with `v1alpha1` storage and both `v1alpha1` and `v1beta1` served. The source chart carries older version metadata. Use a verified controller image from the intended revision and inspect the effective image and watch scope. Do not deploy this default render as the candidate.

| Profile | Operator preparation | Discovery |
|---|---|---|
| Direct | Both flags off. Keep existing aliases and explicit integrations. | No optional record required |
| Composition | `composition.enabled=true`, optional alpha CRD, catalog and working admission controls | `composition=v1alpha1`, `catalog=v1` |
| Output Contracts V2 | `outputContracts.enabled=true` and isolated, approved checker images pinned by digest in `outputContracts.checkerImages` | `outputContracts=v2` |
| Both | Meet both sets of prerequisites in the same reviewed revision. | All three fields enabled |

1. Inventory the existing API objects, release and state. Review the [seven CRDs](https://github.com/iacstack/iac-stack-controller/tree/81e31b07149e99becf37a5012faa8b7c2860ff6c/config/crd) and update them explicitly before the controller upgrade. Helm upgrades leave installed CRDs untouched. Start with both features disabled. Check the existing stack UIDs, state keys and effects before opting in.
2. For either extension, use leader election and a unique `configRevision` for the approved configuration. Recheck the [discovery record]({{< relref "/docs/platform-090" >}}) against that revision. For V2 protect the `impact-` request prefix, immutable Check requests and status writes, including when Composition is off.
3. Composition requires Kubernetes 1.30+ with ValidatingAdmissionPolicy. Install the [optional CRD](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/charts/iacstack-controller/optional/iacstackcomposition.yaml) separately. Resolve existing `iacsc-` names and `iacstack.io/composition-` marks before admission. Restrict child creation to the manager in opted-in namespaces.
4. Pin each catalog source to a full Git commit and each template to the SHA-256 of the exact bytes. Keep previous versions accessible. Also pin workload sources. The [sample values](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/contract/conformance/platform-v1/install.yaml) illustrate the fields only. Provide actual volumes, mounts, integrations, checker digests and authorized identities. Protect the named catalog ConfigMap for each audience. Keep its revision synchronized with the manager.
5. Verify policy status, Fail/Deny binding and both allowed and forbidden requests before enabling writers. Require Kubernetes RBAC and separate grants for create, update, upgrade, delete and destroy. A version change needs both offerings authorized. Separate review and operations from submission. Stop new submissions if protection fails.

## Retention and removal

A composition has 1–16 children and at most 64 local dependency edges. It stages suspended children before release. Ordinary parent DELETE retains them suspended and can leave infrastructure costs. Avoid deleting children to clear a blocked parent.

A separate irreversible teardown of a live Ready parent requires `spec.teardown.mode=Destroy`, its exact `parentUID` and current `renderDigest`, an authorized offering with `allowDestroy` and only Continuous children with Destroy policy. Review dependencies and approvals. Destruction proceeds one at a time in reverse order. At `TeardownBlocked` inspect external dependents first. After removing a blocker under change control, allow the periodic five-minute reconciliation to run. Check the last native UID, sequence, closure and actual effect before intervening. Never force a finalizer or replay a completed step.

## Return to 0.8.7

Freeze **all** writers, including GitOps and portal submissions. Drain requests, checks, claims and pending deliveries. Resolve every uncertain outcome. Inventory both API versions across namespaces. Keep the updated CRDs. A live parent, marked child, incompatible finalizer, V2 filter or state, experimental history or incomplete inventory can prevent rollback.

Only under exclusive control, stop the manager and verify zero replicas. Use the [guarded procedure](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/docs/platform-090-en.md#migration-and-supported-downgrade) with an independently verified 0.8.7 chart and compatible values. The guard checks twice and can actually invoke Helm. It cannot lock out another writer. On refusal, resolve forward on a compatible version. On lost response, inspect the live Helm revision first. Verify UIDs, backend lineage and unchanged effects before resuming. Never delete CRDs to force the transition.
