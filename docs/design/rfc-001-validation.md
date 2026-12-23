# RFC-001 qualification record — 2026-12-22

> **Closure note (2026-12-22):** This record preserves the qualification and publication status at the time of testing. The maintainer subsequently closed RFC-001 with the validated public learning workflow; publication of the separate reinforced profile is not required. Its security guarantees and evidence remain scoped to the Labs qualification, as documented in the [RFC](rfc-001-iac-policy-gate-integration.md#16-registro-de-qualificação--2026-12-22).

This is the technical record, separate from the bilingual learning guide. It distinguishes the reinforced laboratory profile from the portable learning example. No cloud/AWS qualification or new product release is claimed.

## Reinforced local profile

Controller v0.4.0 / Gate v1.1.0, Terraform 1.17.2 and OpenTofu 1.13.11: **28/28 normative cases, 30/30 receipt bindings and 6/6 additional live immutable-evidence negatives PASS**. An independent reviewer checked source identity, effective installed configuration, the final review/terminal pairs, authorization/approval, real effects and cleanup. The reviewer audited preserved evidence after teardown rather than replaying the full matrix.

Executed 53-file source-map SHA-256: `f0fff76187d79f585d86dcdc75055e7ae3ee8e83bef23f9ad7bcf16b1bf1414b`. The original `a72907fe792d19fa107913036cb5c991a993647e19982a389c394e1baf03b09a` remains rejected for mutable evidence. An interrupted execution with missing terminal artifacts was rejected by collection; no records were mixed into the accepted clean run.

See the [RFC matrix and evidence decisions](rfc-001-iac-policy-gate-integration.md#16-registro-de-qualificação--2026-12-22). Detailed automation, private snapshots and sanitized reinforced receipts remain in the maintainer's laboratory record. The official reinforced-template availability/publication criterion remains pending; the learning package below does not fulfill it. No raw plan, state, kubeconfig, credential, backend Secret or raw log is published.

## Portable learning package

The exact ZIP served by Hugo was downloaded, its 25 file hashes checked, and both runner images built from that extracted directory. The documented `kind-example.sh up` entry point installed the public template/RBAC/alias; the documented `down` entry point removed each owned cluster. Tests exercised real Kubernetes ConfigMaps, CLI status and Argo steps, without public test hooks.

- Source revision: [`d0e4157e51a74a120e8a77da1945613f74d8ddf9`](https://github.com/iacstack/iac-stack-controller/commit/d0e4157e51a74a120e8a77da1945613f74d8ddf9).
- Download ZIP SHA-256: `862abaaa8be199532bb5dee1f1c5fb6d2ac8b6a5367cdef4a24eb5bc8e795530`.
- Sanitized result SHA-256: `26eaf10d4d7d7e76fd43ec71170b1e8854f3b912ecae2afdbd6972a8112687fb`.
- [Sanitized machine-readable evidence](evidence/rfc-001-learning.json): matrix, attempt identities, outcomes, snapshot hashes, runtime versions/image IDs, source manifest and cleanup counts.

| Learning path | Terraform | OpenTofu |
| --- | --- | --- |
| Allow/create | PASS | PASS |
| NoChanges | PASS | PASS |
| RequireApproval + Approve | PASS | PASS |
| RequireApproval + Reject | PASS | PASS |
| Resume without Approve | PASS | PASS |
| Deny | PASS | PASS |
| Gate technical error | PASS | PASS |
| Recover to NoChanges | PASS | PASS |

The technical-error case uses a **private test overlay** with invalid policy syntax and the unchanged published Gate binary. That overlay is not part of the downloadable workflow or its policy example. Earlier consumer trials with an unresolved native Argo supplied output were discarded; the accepted source uses an explicit `read-review-decision` step and was rerun cleanly on both engines. The native review parser also passed independent tests in memory; those are not counted as live cases.

The learning token binds saved plan binary/JSON, source, intent, engine and target. It does not provide the reinforced immutable policy/review/terminal or managed-approval guarantees. Platform/Workflow writers and runner code are trusted. A missing/invalid decision, error, Deny or rejection never reached apply in the tested paths. The 30-minute timeout was not waited out end to end; a timer probe checked the fallback mechanism, and live resume-without-output was exercised in each full learning run.

## Reproduce the reader path

Use Linux/WSL amd64 with Docker, Kind, kubectl, Helm, curl, Python and Git available in PATH. The [English](../../website/content/docs/tutorials/policy-gate.md) / [Portuguese](../../website/content/docs/tutorials/policy-gate.pt-br.md) guide walks through Allow, review, reject, Deny, status and cleanup; the same complete YAML/scripts/module are in the ZIP.

```bash
REVISION=d0e4157e51a74a120e8a77da1945613f74d8ddf9
curl -fL "https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REVISION/website/static/examples/policy-gate/source.zip" -o source.zip
printf '862abaaa8be199532bb5dee1f1c5fb6d2ac8b6a5367cdef4a24eb5bc8e795530  source.zip\n' | sha256sum -c -
unzip source.zip
ENGINE=terraform # repeat with opentofu in a fresh run
IMAGE=iacstack-policy-example:${ENGINE}-${REVISION:0:12}
RUN=policy-gate-$(date -u +%Y%m%d%H%M%S)
bash build-runner.sh "$ENGINE" "$IMAGE" "$REVISION"
bash kind-example.sh up "$RUN" "$ENGINE" "$IMAGE" "$REVISION"
source "${TMPDIR:-/tmp}/iacstack-policy-examples-$(id -u)/$RUN/use.sh"
kubectl apply -f "$IACSTACK_EXAMPLE_DIR/stack.yaml"
# Follow the review/deny steps in the guide, then:
bash kind-example.sh down "$RUN"
```

Verify the result digest with Python by removing `resultSHA256` from the JSON and hashing `json.dumps(record, sort_keys=True, separators=(',', ':')).encode()` with SHA-256. This identifies the sanitized record; it is not a signature or an external audit service.

## Verified baseline and cleanup

Gate archive SHA-256 `2e99ba5138802fd2121e3351c2eb8392cb960ea08d6c5a22691873df3533e5ce`; extracted binary verified in both final images: `468fd9d4db27f5691b63885c426c394ef2b7a93125c8da3087a906d39816ea8a`. Controller image digest `0681a4b5de186c75e57fe9b5c8d030e6477d6f1a41fc2d39b7a1e7e0ac5265d7`. Published runner bases are pinned by digest in `build-runner.sh`; Argo chart 2.0.20 and Controller chart 0.4.0 archive hashes are enforced by `kind-example.sh`.

Observed engine versions are Terraform 1.17.2 and OpenTofu 1.13.11. Host tools: Docker 29.9.3, Kind 0.31.0, kubectl/node 1.35.0 and Helm 3.19.0. Runtime and evidence are local Kind only. Neither this result nor offline rules claim AWS/EKS, IAM/WORM cloud or universal restart recovery.

Final reinforced and learning clusters are absent. Each owned node's mounted volumes were identified before deletion; zero owned containers/volumes and zero new networks remained. Concurrent clusters were preserved while present. The existing shared Kind network and local image/build/download caches are explicitly retained; no global prune was used. Source and sanitized evidence remain, while in-cluster plan/state/PVC data were destroyed with their owned nodes.

The documentation PR supplies a build preview artifact and local bilingual review. It does not merge, deploy the production site, alter product binaries/CRDs/charts, issue a release/tag, or close unmet RFC delivery criteria.
