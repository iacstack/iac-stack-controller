# Packaged v0.5.0 Kind acceptance

This test-only branch adds an accept operation for test/v050-packaged-kind.
The ordinary package/promote inputs, permissions, concurrency and five publisher
jobs remain unchanged from public main 4ee9429b145830de022d1ac4b13cff56f2afe2e7.
Their existing branch conditions prevent those operations on this acceptance
branch. Selecting accept runs only the four consumer jobs, without rebuilding
or publishing the candidate. The default operation remains package; select
accept explicitly.

This branch-specific addition is reviewed for the v0.5.0 acceptance route.
Do not merge it into the normal main workflow as part of release promotion.

After the reviewed final candidate has passed the full 12-group Kind dispatch
and the package workflow has produced its bundle, dispatch **Release candidate
bundle** from `test/v050-packaged-kind` with:

- `operation=accept`, `version=v0.5.0`;
- `candidate_sha`: the exact frozen source SHA of the successful package run;
- `evidence_run_id`: that successful package run ID;
- `accepted_manifest_sha256`: the independently recorded SHA-256 of its
  `release-candidate-bundle/manifest.json`.

The workflow runs Terraform and OpenTofu, each with `install` and `upgrade`.
It requires the original successful package event/branch/SHA, matching source
tree and accepted manifest, then uses the candidate's existing bundle validator
and paired-source checks. OCI config hashes are checked against local images
and the dedicated Kind node after import. DockerSave config bytes and every rootfs layer are verified explicitly; `docker inspect.Id` is not treated as a config digest. No replacement image build, source
rewrite, registry push, release or cloud operation occurs.

The baseline is the public v0.4.0 Git revision and chart/controller/runner digests
in [v050-published-baseline.json](v050-published-baseline.json), verified by
anonymous registry reads on 2026-12-23. A changed chart tag/layer is rejected;
images use digest references. The source tag's chart metadata is historical;
the downloaded published chart's actual version must be `0.4.0`.
The public tag/fixture SHA and the OCI build revision are recorded separately;
the tag is not presented as the image's build revision.

Upgrade keeps an existing real Kubernetes-backed state, target ConfigMap and
stack. It preserves the published native Argo approval Workflow's UID/spec,
saved Plan ID, suspend node and sequence while updating CRDs with a dry-run and non-forced server-side
apply, then upgrades the exact candidate chart. All four candidate CRDs must be
Established, existing three CRD UIDs must survive, and the new RunRequest CRD UID
is retained through rollback. Helm field ownership is checked for both its
Apply and Update representations. Only the equivalent new API default
`reconciliation.mode: Continuous` is normalized when comparing the legacy spec.
The native gate is explicitly rejected; a terminal Workflow, positive skipped
apply branch and absent target are required. This is not a managed-approval
upgrade test or proof that a v0.5-only definition runs on v0.4.

Both controller stages use the chart defaults of two ready replicas and global
watch, confirmed from the actual mounted ConfigMap. Readiness also requires the expected Deployment image and observed generation, its current owned ReplicaSet/revision, and two distinct Ready Pods owned by that ReplicaSet. Pod images, mounted config, selector and runtime image IDs must match the verified node image. The accepted runner's CLI
is exercised with a namespaced service account that cannot patch the stack,
approve, read Argo Workflows, or list stacks across namespaces.

Rollback occurs only after every Workflow is terminal and the legacy fixture
has a 24-hour drift interval. `helm rollback ... 1` restores the pinned public
v0.4.0 controller/configuration. It does not delete/downgrade CRDs, interrupt an
Apply or undo infrastructure. Stack/target/state UID, state contents and backend
binding must remain stable; a new post-rollback message must then be applied
using the public baseline runner, without recreating the target or state.

Each job uses a random cluster name, its own kubeconfig and an explicitly
labelled Docker network. Cleanup verifies exact node/network ownership and
absence of the recorded Kind node ID and every actual anonymous/named volume from its mounts, using successful Docker listings. A daemon/listing error is not absence. A node that disappeared before a positive ID/mount receipt is UNKNOWN even if current listings are empty; it cannot receive cleanup PASS. It removes only its empty dedicated
network. Unexpected ownership or a remaining volume/network fails the job.
Diagnostic output is limited to execution classifications and resource names;
state is compared by digest, and temporary credentials are removed at teardown.

Offline checks, with no Docker/Kind/AWS calls:

```bash
bash -n .github/ci/accept-packaged-candidate.sh
python3 -m unittest discover -s tests/acceptance -p test_packaged_v050.py -v
```

The 30 offline tests retain the 29 reviewed helper guards and add a regression
that binds the literal original publisher jobs. The original 2c349cc review
failures remain historical and are not relabelled as passes.

The helper's offline checks do not qualify any candidate package. Record the
actual four acceptance job results and teardown receipts before promotion.
All ordinary rights, applicable license, third-party notice/source, security,
public-pull, exact-tree and manual publication gates continue to apply.

## Official same-job producer mode

The protected main release workflow can call the same runtime body with
ACCEPTANCE_INPUT_MODE=producer-in-job. This explicit mode reads LOCAL_BUNDLE
and LOCAL_BUNDLE_PROOF on private job disk. It neither downloads a successful
public producer nor fabricates one. The proof binds the actual active
verified_package job, control-plane SHA/run/attempt, fixed product441 source/tree,
real builder manifest and the complete read-only file inventory. The helper
checks the actual current run through anonymous public API; unknown/denied API
state fails. Build/acceptance environments must contain no GitHub token.

CANDIDATE_DIR identifies the untouched product checkout. LOCAL_BUNDLE and both
proof files are within RUNNER_TEMP; proofs and ACCEPTANCE_RESULT_PATH stay
outside the bundle. ACCEPTED_MANIFEST_SHA256 comes from the real completed
package step, never an accepted manual hash input. Run all four ENGINE/MODE
pairs sequentially against those same bytes. A fresh JSON receipt records
nativeExit, assertionsComplete and cleanupComplete; PASS requires all three
and is written only after owned Kind nodes, actual mounted volumes and network
cleanup. The caller copies receipts into its reviewed evidence only after all
four pass. The external-producer mode remains the default with its original
successful-run/artifact guards.
