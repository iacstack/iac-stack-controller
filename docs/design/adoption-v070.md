# v0.7 adoption and qualification map

Development scope, pending qualification. Follow the [delivery cycle](../release-cycle.md). Use the [release workflow](../../.github/workflows/release.yml) for the build, acceptance of exact bytes, distribution review and promotion. Never count a local image or a simulated shell session as a published installation.

## What changes

| Scope | Development change | Evidence required before promotion |
| --- | --- | --- |
| DX-01 through DX-06, DX-08 | Three manual quickstarts. Pinned runner checkout, local backend and digest-bound approval. Direct, OPA and optional reports remain separate. | Complete the guides on the actual supported platforms. Test stale plans, missing claim RBAC, rejected decisions, verification and cleanup. |
| DX-07, DX-13 | Standalone plugin in the single package cycle. Existing documentation acceptance reads the same Linux install and Kind command blocks as users. | Private candidate acceptance, native plugin discovery, checksum, notices and upgrade. Public readback after promotion. Krew manifest preparation is included. Submission to the public index requires separate approval. |
| DX-09, DX-14 | [Direct native resolution](../adr/0017-native-workflow-references.md) and CLI discovery. | Exercise cache loss, native revision changes, external admission and migration of static aliases. |
| DX-10 | UID-bound failure details for supported steps and hints for logs. | Validate real native failures and denial of access to logs. Omit uncertain evidence. |
| DX-11, DX-12 | Sandbox preparation, temporary EC2 role and ownership-aware teardown. | Verify the provider identity and VPC, security group, tags, rules and external drift in EKS. Test denial of cross-VPC, untagged and non-lab changes. No access to S3 is needed for the PVC profile. |

## Execution and publication boundaries

For [lifecycle decisions](rfc-009-execution-identity-and-native-inputs.md), distinguish a stale observation from a still-bound earlier attempt after a timer edit. Verify unknown fleet readings until the status and Conditions catch up, and the original approval wait timestamp afterward. A changed revision, deletion or UID cannot inherit that approval.

Apply the [authorized profile rules](../adr/0020-authorized-execution-profiles.md) to publisher and admission tests. The [experimental Tekton roles](rfc-010-tekton-task-roles.md) need a real marked write and a separate literal control. Include a required gate skipped by the graph, non-producer output collisions, true Allow without approval, a plan-only outcome, an ambiguous identity and a final notification failure after claim. Check actual child identities, state, target and claims. Unavailable features remain unverified.

For performance comparisons measure idle and a bounded workload under the same CPU, memory, storage, queue retention and parallelism. Record warmup, sampling, latency, throughput, API pressure, failures and scope of available observations. Do not infer performance gains or add new scheduling indices from a single sample.

## Native JSON acceptance

[ADR 0018](../adr/0018-native-json-inputs.md) extends one existing field. Preserve the string-only baseline. Cover native types, exact enum replacement, canonical equality and bounds in the API, plugin and runner. Exercise the same envelope on Argo and Tekton. Verify that requests and persisted snapshots block an unsafe application rollback. Track source and exact-package evidence separately.

## Reuse existing tests by assertion

* DRIFT-01, 08–11, 14–15. Use the [controller regressions](../../internal/controller/run_request_continuous_test.go), runner claim tests and the [identity ADR](../adr/0016-execution-intent-separation.md). Verify hash continuity, no cancellation, current generation for new requests, and upgrade from a v0.6 attempt. Exercise edits before and after claim.
* DRIFT-02–07, 12–13, 16. Run the [drift exercise](../../website/content/docs/tutorials/manual-drift.md) and existing Direct, OPA, check, calendar, window and recovery cases. Verify the same persistent state after controller and pod restarts. The read-only check needs an explicitly registered compatible profile. Scheduled drift still uses the normal workflow.
* EVENT-01–07, 11–12, 15–17. Use the [event exercise](../../website/content/docs/tutorials/manual-run-request.md), existing RunRequest admission, projection, authorization, governance and concurrency suites. Include current runner compatibility, immutable UID/generation and key-only rejection diagnostics.
* EVENT-08–10, 13–14. Verify preserved prior base after no-op or confirmed pre-claim failure, safe restoration after changed overrides, uncertain outcome without automatic replay, actual spec changes, workflow retention and request lookup after a newer attempt.
* For shared controller changes cover Argo and experimental Tekton, Terraform and OpenTofu in qualification. The three adopter workflows use Argo. Provider testing must use a separately authorized EKS session after Kind. Test the advanced S3 path independently, including lock contention, identity and artifact retrieval. Never switch a live stack between backends as a tutorial exercise.

## Copy and paste acceptance

Start with a fresh terminal, empty work directory, separate kubeconfig and the tools listed in each guide. Verify the exact release ZIP and notices. Execute the rendered English or Portuguese blocks in order. Stop on any substitution, missing prerequisite, unexpected exit or manual workaround. Test approval and rejection in separate sessions. Verify the real target, run UID, saved-plan digest, review digest, technical claim and persistent volume. Require an independent reviewed destroy and verified absence before releasing persistent state on a shared infrastructure platform. Record cluster, images, chart, CLI, guide revision, results, teardown and exclusions privately.

The [consumer acceptance](../../tests/acceptance/consumer.sh) checks the published Linux plugin and the pinned [Kind guide](../../tests/acceptance/manual_kind.py) on protected main. The existing contract tests compare language pairs and reject markup, identity and asset mismatches. No AWS operations run from documentation automatically.

## Design boundaries

Use `steps --verbose` and `logs --raw` to inspect native evidence. `history` and the read-only `--sequence` selector resolve retained attempts by current stack UID and engine scope. Never use a same-name object after replacement. No durable audit store or new catalog CRD is introduced. See [ADR 0017](../adr/0017-native-workflow-references.md). External admission owns organization-specific restrictions on names and inputs.
