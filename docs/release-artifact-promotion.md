# Package and promote a release without rebuilding

**Current operator entry point.** Follow the [Controller delivery cycle](release-cycle.md) for PR routing, source qualification, the private Actions build, artifact acceptance, G2, promotion and documentation. Earlier release-specific commands below describe their original versions.

This is the package-once path for new release candidates. See the
[qualification playbook](release-qualification.md), [CI and test strategy](ci-validation.md),
[Kind scenarios](../tests/e2e/README.md) and
[alpha.3 qualification evidence](https://github.com/iacstack/iac-stack-controller/blob/42377da033311388e5151a3691511bd3365e9445/tests/alpha3-validation.md).
The first official release, [v0.1.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.1.0), used the legacy rebuild workflow, not this exact-artifact promotion path.

## 1. Build the candidate once

1. Transfer the reviewed candidate to `test/release-homologation` and freeze it. Add its version,
   changelog and compatibility notes **before** freezing. Record the candidate SHA. Run the
   full [Kind regression](../.github/workflows/iacstack-kind-e2e.yml) manually on that revision
   and complete cumulative EKS qualification using the protected lab, except for the
   [explicit v0.5.0 Kind-only scope](../RELEASE_PROCESS.md#scoped-v050-kind-only-qualification).
   For that version record EKS NOT_RUN/deferred; keep the full Kind profile and all existing
   core/security/distribution gates. Confirm cleanup.
2. Run [Release candidate bundle](../.github/workflows/release-candidate.yml) on
   `test/release-homologation` with operation `package`, version, and the **full Kind run ID**.
   The workflow verifies the exact SHA and all 12 Kind jobs, runs the existing core
   and security gates, then builds the three OCI images with SBOM and provenance
   and packages the Helm chart. It uploads one `release-candidate-bundle`: OCI layouts,
   the chart archive, the paired Corresponding Source archive and source OCI layout, and `manifest.json` with digests and source identifiers.
3. It does not push to GHCR, create a tag or publish a release. **This is a public GitHub
   repository; treat downloadable Actions artifacts as public.** They contain only the planned
   distributable packages and manifest, not lab evidence with logs, tokens, plans or state.
   The bundle expires in seven days. Record its run ID and manifest SHA-256 from the job summary. The public upload requires the artifact-specific distribution review to pass; local/private packaging remains available while that review is blocked.

For the single fixed v0.5.0 [source-correspondence profile](release-qualification.md#one-fixed-source-correspondence-route-for-v050), use the official main `qualify` operation instead. It records the real historical Kind run and candidate core CI separately, builds once on private job disk and runs four fresh install/upgrade acceptances against that same bundle before any non-source public upload. A review of the actual artifacts is supplied from the separately protected main review record; it does not modify or relabel the frozen product tree. Source publication/anonymous verification and full distribution approval remain required. The ordinary `package`/`verify-kind`/external-producer path above is unchanged. No failed or absent producer is represented as a successful public package run.

## 2. Test the artifact, not a rebuild

Download the bundle on a Linux/amd64 environment with Git, GitHub CLI, jq, ORAS 1.2.3,
Docker, Kind, Helm, and kubectl. Use a checkout of the candidate only for the test commands
and fixtures, not to compile the software. Start from an empty Kind cluster. Example, from
the candidate checkout, with the package run ID entered by the maintainer:

```bash
RUN=12345 # replace with the approved package run ID
export BUNDLE="$(mktemp -d)"
gh run download "$RUN" -R iacstack/iac-stack-controller -n release-candidate-bundle -D "$BUNDLE"
export VERSION="$(jq -er .version "$BUNDLE/manifest.json")"
SOURCE_SHA="$(jq -er .source_sha "$BUNDLE/manifest.json")"
test "$(git rev-parse HEAD)" = "$SOURCE_SHA" || exit 1
sha256sum "$BUNDLE/manifest.json"
# Check it matches the package summary before continuing.
bash .github/ci/release-bundle.sh load-local
```

The helper verifies the OCI manifests and chart archive, imports the built images
through a loopback-only temporary registry and tags them for Kind. It does not rebuild
or contact GHCR. Pin the chart and runner to those artifacts:

```bash
CLUSTER=iacstack-release-acceptance
export KUBECONFIG="$BUNDLE/acceptance.kubeconfig"
kind create cluster --name "$CLUSTER" --kubeconfig "$KUBECONFIG" --wait 180s
kind load docker-image --name "$CLUSTER" "iacstack-controller:$VERSION" \
  "iacstack-runner-opentofu:$VERSION" "iacstack-runner-terraform:$VERSION"

helm upgrade --install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
kubectl wait --for=condition=Established crd/workflows.argoproj.io \
  crd/workflowtemplates.argoproj.io --timeout=120s

EXAMPLE=website/static/examples/quickstart
helm install iacstack-controller "$BUNDLE/iacstack-controller-${VERSION#v}.tgz" \
  -n platform-system --create-namespace -f "$EXAMPLE/controller-config.yaml" \
  --set image.repository=iacstack-controller --set-string image.tag="$VERSION" \
  --set image.pullPolicy=Never --wait --timeout 5m
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io \
  crd/iacstackapprovals.iacstack.io crd/iacstackreconcilerequests.iacstack.io --timeout=120s
kubectl kustomize "$EXAMPLE" > "$BUNDLE/quickstart.yaml" &&
  sed "s|iacstack-runner-opentofu:local|iacstack-runner-opentofu:$VERSION|" \
    "$BUNDLE/quickstart.yaml" | kubectl apply -f -
sed "s|version: main$|version: $SOURCE_SHA|" "$EXAMPLE/stack.yaml" | kubectl apply -f -
kubectl -n platform-system wait --for=condition=Ready iacstack/hello-stack --timeout=5m
kubectl -n iacstack-quickstart get configmap hello-stack -o jsonpath='{.data.message}{"\n"}'
```

Check both motors: for Terraform, use the packaged `iacstack-runner-terraform` in
the workflow and set its engine to `terraform`. Use a fresh cluster or stack fixture so
one engine does not reuse the other's state. Check the release runner images reported
by Pods; do not accept a successful test running published or rebuilt substitutes.

For a browser gate, use the same installation and the actual Argo review scenario affected
by the change. The direct quickstart supplies a graph and logs, **not** an HTML artifact or
manual approval; use the appropriate review fixture with the same candidate images to test those.
Use [Argo UI access](../website/content/docs/operations/argo-ui.md) and
[terminal troubleshooting](../website/content/docs/operations/troubleshooting.md) for the relevant paths.
In a separate cluster, upgrade from the last supported published version using
this same chart and the candidate images, following its CRD migration notes. Keep
the before/after stack, resource and state evidence. Tear down the test clusters.

For v0.5.0, also exercise the supported quiescent legacy-fixture rollback described in the
[scope decision](../RELEASE_PROCESS.md#scoped-v050-kind-only-qualification); preserve CRDs and
resource/state identities and record limits. The historical v0.4.0-only acceptance profile
is not valid for v0.5.0. Use the generic exact-bundle path above; any version-specific test
helper must be generalized and reviewed separately before claiming acceptance.

Record the install, upgrade, browser result (or meaningful not applicable reason),
EKS runs (or the approved v0.5.0 NOT_RUN/deferred scope) and cleanup, manifest hash and digests in one evidence record. Publish a
sanitized evidence URL in this repository without plans, credentials or raw state.

## 3. Promote without rebuilding

Merge a tree identical to the accepted candidate into `main`. A different merge SHA is
allowed only if the entire Git tree is identical. Do not add files between acceptance and
promotion. Evidence may be recorded out of the source tree, for example as a maintainer
issue comment or run note. A real source change means a new bundle and renewed acceptance.

Run **Release candidate bundle** manually on `main` with operation `promote`.
Supply version, **package run ID**, reviewed manifest SHA-256 and the evidence URL.
This explicit dispatch is the maintainer's acceptance; it does not infer browser
or EKS success from a green build. The workflow confirms the package run provenance
and actual Git tree, validates the bundle, and copies the exact chart and image
manifests to GHCR. It checks the OCI digest for all four assets. On retry it will
reuse matching tags and refuse a tag pointing to different content; GHCR publication
is not an atomic four-package transaction. Save the `release-promotion` artifact and run ID.

Run **Draft GitHub release** with that promotion run ID. It verifies anonymous
pulls, the published digests and the candidate SHA in the image metadata. Run
[Documentation consumer acceptance](../.github/workflows/documentation-acceptance.yml)
against the public packages, then click **Publish** only when all evidence is green.
Publishing to GHCR and publishing the GitHub Release page are separate actions.


## Paired source delivery

The accepted manifest binds the source archive SHA-256, source revision/version and
its source OCI manifest digest. Promotion preflights the four package destinations,
then copies the source OCI artifact to the existing controller package under
the reserved tag `source-$VERSION`. It downloads that artifact anonymously by
digest and checks the archive, SOURCE_REVISION and SOURCE_VERSION **before**
copying any image or chart. Missing, altered, private or inaccessible source
blocks non-source publication. Matching retries reuse the source digest; a tag
pointing to different content is rejected.

The draft repeats the anonymous source check and includes a copyable
`oras pull ghcr.io/OWNER/iacstack-controller@sha256:SOURCE_DIGEST` command
plus the archive checksum. Keep the source tag and digest accessible for the
required distribution period; a seven-day Actions artifact or a private draft
is not the durable source offer. Review registry retention before approving
publication. These checks verify delivery, not complete legal compliance of
every aggregated engine, OS package or frontend asset.

Current source revisions with a licensing review record use package-once
promotion. The legacy rebuild publisher refuses those revisions because it
does not implement paired-source promotion. Historical pre-migration draft
records retain their original path and terms.

Run offline regressions with:

```sh
python3 tests/release/test_public_distribution.py
python3 tests/release/test_release_source.py
python3 tests/release/test_bundle_promotion.py
```

No test above publishes to a registry. Positive approvals exist only in isolated
synthetic fixtures; the repository's release review remains blocked until its
real outstanding conditions are resolved.
