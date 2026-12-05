# Package and promote a release without rebuilding

This is the manual release path for the first full release `v0.1.0` and later releases. The alpha.3 work is the starting point for `v0.1.0`; earlier alpha tags remain historical. See the
[qualification playbook](release-qualification.md), [CI and test strategy](ci-validation.md),
[Kind scenarios](../tests/e2e/README.md) and
[alpha.3 qualification evidence](https://github.com/iacstack/iac-stack-controller/blob/42377da033311388e5151a3691511bd3365e9445/tests/alpha3-validation.md).
The legacy rebuild workflow remains available for historical prereleases; it is not the preview-to-official path. `v0.1.0` is an early public release, not a 1.0 compatibility or production-support guarantee.

## 1. Build the candidate once

1. Transfer the reviewed candidate to `test/release-homologation` and freeze it. Add its version,
   changelog and compatibility notes **before** freezing. Record the candidate SHA. Run the
   full [Kind regression](../.github/workflows/iacstack-kind-e2e.yml) manually on that revision
   and complete cumulative EKS qualification using the protected lab. Confirm cleanup.
2. Run [Release candidate bundle](../.github/workflows/release-candidate.yml) on
   `test/release-homologation` with operation `package`, version, and the **full Kind run ID**.
   The workflow verifies the exact SHA and all 12 Kind jobs, runs the existing core
   and security gates, then builds the three OCI images with SBOM and provenance
   and packages the Helm chart. It uploads one `release-candidate-bundle`: OCI layouts,
   the chart archive, and `manifest.json` with digests and source identifiers.
3. It does not push to GHCR, create a tag or publish a release. **This is a public GitHub
   repository; treat downloadable Actions artifacts as public.** They contain only the planned
   distributable packages and manifest, not lab evidence with logs, tokens, plans or state.
   The bundle expires in seven days. Record its run ID and manifest SHA-256 from the job summary.

## 2. Publish an opt-in preview

On `main`, manually run **Release candidate bundle → preview**. Use the target version,
package run ID, reviewed manifest SHA-256 and an explicit attempt such as `rc.1`.
This job copies the built content to a dedicated GHCR path, not the official path.
For example, the first attempt for `v0.1.1` uses
`ghcr.io/iacstack/preview/0.1.1/rc.1/`. The chart is published as
`charts/iacstack-controller:0.1.1` under that prefix. `rc.1` is part of the
**path**, not the chart version. Otherwise a chart version change at promotion would
rebuild its bytes and change its digest.

The Actions summary and `release-preview` artifact record the attempt and its digests.
Check that the four GHCR preview packages allow anonymous pulls before sharing them;
first-time GHCR packages may need to be made public explicitly. The preview is not
a GitHub Release or Latest. Describe it as a candidate, with consumer acceptance pending.
If it fails, build another candidate and use a new preview ID such as `rc.2`. Never
override an existing digest. Until promotion, the official chart path keeps serving
the last published version.

An opt-in preview selects its own chart path and version. It does not change when
an ordinary consumer installs or upgrades an official chart.

### First apply from the preview

Use a fresh disposable Kind cluster with Argo Workflows installed as in the
[Kind quickstart](https://iacstack.io/docs/getting-started/quickstart/), but stop before
its official controller install. From the candidate checkout, download the preview
receipt to get the exact version, attempt and digests. The quickstart's controller
values are required to register the `direct` alias used by the sample stack. The example also adapts the quickstart fixture's Git fetch to accept the pinned commit SHA instead of treating it as a branch. It does not modify the packaged images.

```bash
PREVIEW_RUN_ID=12345 # replace with the preview run ID
EVIDENCE="$(mktemp -d)"
gh run download "$PREVIEW_RUN_ID" -R iacstack/iac-stack-controller -n release-preview -D "$EVIDENCE"
RECEIPT="$EVIDENCE/release-preview.json"
VERSION="$(jq -er .version "$RECEIPT")"
SOURCE_SHA="$(jq -er .source_sha "$RECEIPT")"
test "$(git rev-parse HEAD)" = "$SOURCE_SHA" || exit 1
PREVIEW="ghcr.io/iacstack/preview/${VERSION#v}/$(jq -er .preview_id "$RECEIPT")"
CONTROLLER_DIGEST="$(jq -er .digests.controller "$RECEIPT")"
RUNNER_DIGEST="$(jq -er '.digests["runner-opentofu"]' "$RECEIPT")"
CHART_DIGEST="$(jq -er .digests.chart "$RECEIPT")"
EXAMPLE=website/static/examples/quickstart

helm install iacstack-controller "oci://$PREVIEW/charts/iacstack-controller@$CHART_DIGEST" \
  -n platform-system --create-namespace -f "$EXAMPLE/controller-config.yaml" \
  --set-string image.repository="$PREVIEW/iacstack-controller" \
  --set-string image.digest="$CONTROLLER_DIGEST" --wait --timeout 5m
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io \
  crd/iacstackapprovals.iacstack.io --timeout=120s

kubectl kustomize "$EXAMPLE" > "$EVIDENCE/workflow.yaml" &&
  sed -e "s|iacstack-runner-opentofu:local|$PREVIEW/iacstack-runner-opentofu@$RUNNER_DIGEST|" \
      -e 's|ref="refs/heads/\$version"|ref="$version"|' \
      -e 's|git check-ref-format "\$ref"|git check-ref-format --allow-onelevel "$ref"|' \
    "$EVIDENCE/workflow.yaml" | kubectl apply -f -
sed "s|version: main$|version: $SOURCE_SHA|" "$EXAMPLE/stack.yaml" | kubectl apply -f -
kubectl -n platform-system wait --for=condition=Ready iacstack/hello-stack --timeout=5m
kubectl -n iacstack-quickstart get configmap hello-stack -o jsonpath='{.data.message}{"\n"}'
WF="$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.workflow}')"
kubectl -n platform-system get pods -l app.kubernetes.io/instance=iacstack-controller -o wide
kubectl -n argo-workflows get pods -l "workflows.argoproj.io/workflow=$WF" -o json |
  jq -r '.items[].status.containerStatuses[]? | select(.name == "main") | [.image,.imageID] | @tsv'
```

Expect `Hello from IaCStack`, a `Ready` stack and a workflow that used the digest-pinned
preview runner. Check the controller Pod's image reference and runtime image ID too. A
runtime may report the platform-specific manifest or image ID rather than the multi-platform
index digest; record both the declared reference and the observed ID. An image override alone
does not select the Helm package. Do not install a second controller over an existing
installation just to try a preview.

## 3. Test the published preview, not a rebuild

Use the preview chart and runner digests for the recorded acceptance. If you need to reproduce a failure without registry access, download the exact bundle using the alternative below.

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
  crd/iacstackapprovals.iacstack.io --timeout=120s
kubectl kustomize "$EXAMPLE" > "$BUNDLE/quickstart.yaml" &&
  sed -e "s|iacstack-runner-opentofu:local|iacstack-runner-opentofu:$VERSION|" \
      -e 's|ref="refs/heads/\$version"|ref="$version"|' \
      -e 's|git check-ref-format "\$ref"|git check-ref-format --allow-onelevel "$ref"|' \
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

Record the install, upgrade, browser result (or meaningful not applicable reason),
EKS runs and cleanup, manifest hash and digests in one evidence record. Publish a
sanitized evidence URL in this repository without plans, credentials or raw state.

## 4. Promote without rebuilding

Merge a tree identical to the accepted candidate into `main`. A different merge SHA is
allowed only if the entire Git tree is identical. Do not add files between acceptance and
promotion. Evidence may be recorded out of the source tree, for example as a maintainer
issue comment or run note. A real source change means a new bundle and renewed acceptance.

Run **Release candidate bundle** manually on `main` with operation `promote`.
Supply version, **package run ID**, **preview run ID**, reviewed manifest SHA-256 and the evidence URL. Promotion checks the anonymous preview digests against the exact bundle before copying.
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
Publishing to GHCR and publishing the GitHub Release page are separate actions. After the first full release is accepted, mark it Latest in GitHub Releases. Do not use a mutable `:latest` image or an unversioned chart as the installation default.
