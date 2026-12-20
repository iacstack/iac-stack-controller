#!/usr/bin/env bash
set -Eeuo pipefail
trap 'printf "Acceptance assertion failed at script line %s (exit %s)\n" "$LINENO" "$?" >&2' ERR
: "${GITHUB_WORKSPACE:?}" "${GITHUB_STEP_SUMMARY:?}"
[[ "$VERSION" == v0.4.0 && "$ENGINE" == terraform && "$MODE" =~ ^(install|upgrade)$ ]]
[[ "$EVIDENCE_RUN_ID" =~ ^[0-9]+$ && "$CANDIDATE_SHA" =~ ^[a-f0-9]{40}$ && "$ACCEPTED_MANIFEST_SHA256" =~ ^[a-f0-9]{64}$ ]]
ref="$CANDIDATE_SHA"
tree="$(git -C "$GITHUB_WORKSPACE/candidate" rev-parse 'HEAD^{tree}')"
repo=iacstack/iac-stack-controller
run="$(gh api "repos/$repo/actions/runs/$EVIDENCE_RUN_ID")"
jq -e --arg ref "$ref" --arg repo "$repo" '
  .repository.full_name == $repo and .head_repository.full_name == $repo
  and .head_sha == $ref and .head_branch == "test/release-homologation"
  and .event == "workflow_dispatch" and .conclusion == "success"
  and .path == ".github/workflows/release-candidate.yml"
' <<<"$run" >/dev/null
gh api "repos/$repo/actions/runs/$EVIDENCE_RUN_ID/jobs?filter=latest&per_page=100" |
  jq -e '[.jobs[] | select(.name == "Package unpublished OCI bundle" and .conclusion == "success")]|length == 1' >/dev/null
gh api "repos/$repo/actions/runs/$EVIDENCE_RUN_ID/artifacts?name=release-candidate-bundle" |
  jq -e '[.artifacts[]|select(.name=="release-candidate-bundle" and .expired==false)]|length==1' >/dev/null
unset run
cd "$GITHUB_WORKSPACE/candidate"
[[ "$(git rev-parse HEAD)" == "$ref" && "$(git rev-parse 'HEAD^{tree}')" == "$tree" ]]
work="$(mktemp -d)"
cluster="iacstack-accept-${GITHUB_RUN_ID:-local}-$ENGINE-$MODE"
export BUNDLE="$work/bundle" KUBECONFIG="$work/kubeconfig" DOCKER_CONFIG="$work/docker-config" HELM_REGISTRY_CONFIG="$work/helm.json"
mkdir "$DOCKER_CONFIG"
cli_container=""
cleanup() {
  local code=$?
  trap - EXIT
  if (( code != 0 )) && [[ -s "$KUBECONFIG" ]]; then
    kubectl -n platform-system get iacstack hello-stack -o json |
      jq -c '{execution:.status.execution|{result,reason,sequence}, conditions:[.status.conditions[]?|{type,status,reason}]}' || true
    kubectl -n argo-workflows get workflows,pods --no-headers || true
  fi
  if [[ -n "$cli_container" ]]; then docker rm "$cli_container" >/dev/null || code=1; fi
  local remaining
  if kind delete cluster --name "$cluster" && remaining="$(kind get clusters)" && ! grep -Fxq "$cluster" <<<"$remaining"; then
    echo "Kind teardown: PASS" >> "$GITHUB_STEP_SUMMARY"
  else
    code=1
  fi
  rm -rf -- "$work"
  exit "$code"
}
trap cleanup EXIT
gh run download "$EVIDENCE_RUN_ID" --repo "$repo" --name release-candidate-bundle --dir "$BUNDLE"
echo "$ACCEPTED_MANIFEST_SHA256  $BUNDLE/manifest.json" | sha256sum -c
jq -e --arg ref "$ref" --arg tree "$tree" --arg v "$VERSION" '
  .source_sha==$ref and .source_tree==$tree and .version==$v
' "$BUNDLE/manifest.json" >/dev/null
{
  echo "### $ENGINE / $MODE"
  echo "Bundle SHA-256: $ACCEPTED_MANIFEST_SHA256"
  echo "Source: $ref and tree $tree; package run $EVIDENCE_RUN_ID."
  jq -r '.digests|to_entries[]|"\(.key): \(.value)"' "$BUNDLE/manifest.json"
} >> "$GITHUB_STEP_SUMMARY"
unset GH_TOKEN
bash .github/ci/release-bundle.sh load-local
kind create cluster --name "$cluster" --kubeconfig "$KUBECONFIG" --wait 180s
runner=opentofu
if [[ "$ENGINE" == terraform ]]; then runner=terraform; fi
controller="iacstack-controller:$VERSION"
candidate_runner="iacstack-runner-$runner:$VERSION"
kind load docker-image --name "$cluster" "$controller" "$candidate_runner"
example="$work/quickstart"
cp -R website/static/examples/quickstart "$example"
fixture_script="$example/scripts/validate-plan-apply.sh"
# Preserve the quickstart's normal version fallback; accept our exact SHA for this isolated fixture.
grep -Fxq '  ref="refs/heads/$version"' "$fixture_script"
sed -i 's|^  ref="refs/heads/\$version"$|  ref="$version"|' "$fixture_script"
sed -i '/^  git check-ref-format "\$ref"$/c\  [[ "$ref" =~ ^[a-f0-9]{40}$ ]]' "$fixture_script"
helm upgrade --install argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm \
  --version 2.0.20 -n argo-workflows --create-namespace --wait --timeout 5m
kubectl wait --for=condition=Established crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io --timeout=120s
chart="$BUNDLE/iacstack-controller-${VERSION#v}.tgz"
ns=platform-system
render_workflow() {
  kubectl kustomize "$example" |
    sed -e "s|iacstack-runner-opentofu:local|$1|" -e "s|value: tofu|value: $ENGINE|" |
    kubectl apply -f -
}
install_chart() {
  local mode="$1" path="$2" image_repo="$3" tag="$4" pull_policy="$5"
  helm "$mode" iacstack-controller "$path" -n "$ns" --create-namespace \
    -f "$example/controller-config.yaml" --set-string "image.repository=$image_repo" \
    --set-string "image.tag=$tag" --set "image.pullPolicy=$pull_policy" --wait --timeout 5m
}
wait_crds() {
  kubectl wait --for=condition=Established crd/iacstacks.iacstack.io crd/iacstackapprovals.iacstack.io --timeout=120s
}
wait_candidate_crds() {
  wait_crds
  kubectl wait --for=condition=Established crd/iacstackreconcilerequests.iacstack.io --timeout=120s
}
create_stack() {
  # Set the long interval in the first generation. A second spec write can
  # supersede the initial apply and make the visible result NoChanges.
  sed -e "s|version: main$|version: $ref|" \
    -e '/^spec:$/a\  reconciliation:\n    driftCheckInterval: 24h' \
    "$example/stack.yaml" | kubectl apply -f -
  wait_result 0
  [[ "$(stack | jq -er .status.resolvedSource.reference)" == "$ref" ]] || {
    echo "Initial execution did not report the expected pinned source" >&2; return 1;
  }
  assert_no_state_lock || { echo "Initial backend state lock was not released" >&2; return 1; }
  [[ "$(configmap | jq -er .data.message)" == "Hello from IaCStack" ]] || {
    echo "Initial application did not write the expected ConfigMap" >&2; return 1;
  }
}
wait_result() {
  local after="$1" now=$((SECONDS+300))
  while (( SECONDS < now )); do
    if stack | jq -e --argjson after "$after" '.status.execution |
      (.sequence // 0) > $after and .finishedAt != null and .result == "Ready" and .reason == "Verified"' >/dev/null; then
      return 0
    fi
    sleep 4
  done
  printf 'Expected a finished Ready/Verified execution with sequence > %s\n' "$after" >&2
  return 1
}
configmap() { kubectl -n iacstack-quickstart get configmap hello-stack -o json; }
stack() { kubectl -n "$ns" get iacstack hello-stack -o json; }
crd_identities() {
  kubectl get crd iacstacks.iacstack.io iacstackapprovals.iacstack.io iacstackreconcilerequests.iacstack.io -o json |
    jq -cS '[.items[] | {name:.metadata.name, uid:.metadata.uid}] | sort_by(.name)' | sha256sum
}
assert_helm_crd_ownership() {
  local crd
  for crd in iacstacks.iacstack.io iacstackapprovals.iacstack.io iacstackreconcilerequests.iacstack.io; do
    kubectl get crd "$crd" -o json --show-managed-fields |
      jq -e 'any(.metadata.managedFields[];
        .manager=="helm" and .operation=="Apply" and (.fieldsV1["f:spec"] | has("f:versions")))' >/dev/null
  done
}
state_metadata() {
  local name
  name="tfstate-default-hello-stack"
  # Compare identity and payload hash without emitting the state, even on failure.
  kubectl -n iacstack-quickstart get secret "$name" -o json |
    jq -cSe '{uid:.metadata.uid,data:.data}' | sha256sum
}
get_state_uid() {
  kubectl -n iacstack-quickstart get secret tfstate-default-hello-stack -o jsonpath='{.metadata.uid}'
}
assert_no_state_lock() {
  # Both Kubernetes backends unlock by clearing holderIdentity and lock-info;
  # the Lease object normally persists. This test must reject a held lock.
  kubectl -n iacstack-quickstart get leases -o json |
    jq -e 'all(.items[] | select(.metadata.name | startswith("lock-tfstate-"));
      (.spec.holderIdentity == null) and
      ((.metadata.annotations // {}) | has("app.terraform.io/lock-info") | not))' >/dev/null
}
check_runner_pod() {
  local img="$1" deadline=$((SECONDS+90))
  while (( SECONDS < deadline )); do
    if kubectl -n argo-workflows get pods -o json |
    jq -e --arg img "$img" 'any(.items[]; . as $pod | any(.spec.containers[]; .image==$img and (.name as $n | any($pod.status.containerStatuses[]?; .name==$n and ((.imageID // "")|length)>0 and .state.terminated.exitCode==0))))' >/dev/null; then
      return 0
    fi
    sleep 2
  done
  return 1
}
check_controller_pod() {
  kubectl -n "$ns" get pods -o json | jq -e --arg img "$controller" '
    any(.items[]; . as $pod | any(.spec.containers[]; .image==$img and (.name as $n | any($pod.status.containerStatuses[]?; .name==$n and .ready and ((.imageID // "")|length)>0))))' >/dev/null
}
check_scoped_request_and_fleet() {
  local slot=hello-stack account=acceptance-operator config="$work/operator-kubeconfig"
  local kubernetes_uid request_uid seq deadline token image_cli="$work/iacstack"
  kubernetes_uid="$(stack | jq -er .metadata.uid)"
  seq="$(stack | jq -er .status.execution.sequence)"

  # Keep only the service account permissions a namespaced operator requires.
  kubectl -n "$ns" create -f - <<EOF
apiVersion: iacstack.io/v1alpha1
kind: IaCStackReconcileRequest
metadata:
  name: $slot
spec:
  stackUID: $kubernetes_uid
  sequence: 0
EOF
  request_uid="$(kubectl -n "$ns" get iacstackreconcilerequest "$slot" -o jsonpath='{.metadata.uid}')"
  kubectl -n "$ns" create serviceaccount "$account"
  kubectl -n "$ns" create role acceptance-request --verb=get,patch \
    --resource=iacstackreconcilerequests.iacstack.io --resource-name="$slot"
  kubectl -n "$ns" create role acceptance-fleet --verb=list --resource=iacstacks.iacstack.io
  kubectl -n "$ns" create role acceptance-status --verb=get --resource=iacstacks.iacstack.io --resource-name="$slot"
  kubectl -n "$ns" create rolebinding acceptance-status --role=acceptance-status --serviceaccount="$ns:$account"
  kubectl -n "$ns" create rolebinding acceptance-request --role=acceptance-request --serviceaccount="$ns:$account"
  kubectl -n "$ns" create rolebinding acceptance-fleet --role=acceptance-fleet --serviceaccount="$ns:$account"
  (umask 077; kubectl config view --raw --minify -o json | jq 'del(.users)' >"$config")
  token="$(kubectl -n "$ns" create token "$account")"
  kubectl --kubeconfig "$config" config set-credentials "$account" --token="$token" >/dev/null
  unset token
  kubectl --kubeconfig "$config" config set-context --current --user="$account" --namespace="$ns" >/dev/null

  # Query server authorization and fail closed on errors, not just broad denial.
  [[ "$(kubectl --kubeconfig "$config" -n "$ns" auth can-i patch "iacstackreconcilerequests.iacstack.io/$slot" || true)" == yes ]]
  [[ "$(kubectl --kubeconfig "$config" -n "$ns" auth can-i patch "iacstackreconcilerequests.iacstack.io/other" || true)" == no ]]
  [[ "$(kubectl --kubeconfig "$config" -n "$ns" auth can-i patch "iacstacks.iacstack.io/$slot" || true)" == no ]]
  [[ "$(kubectl --kubeconfig "$config" -n "$ns" auth can-i create iacstackapprovals.iacstack.io || true)" == no ]]
  [[ "$(kubectl --kubeconfig "$config" -n "$ns" auth can-i get workflows.argoproj.io || true)" == no ]]
  [[ "$(kubectl --kubeconfig "$config" auth can-i list iacstacks.iacstack.io --all-namespaces || true)" == no ]]
  kubectl --kubeconfig "$config" -n "$ns" patch iacstackreconcilerequest "$slot" \
    --type=merge -p '{"spec":{"sequence":1}}'

  deadline=$((SECONDS+300))
  until stack | jq -e --arg uid "$request_uid" --argjson previous "$seq" '
    .status as $s | ($s.lastReconcileRequest.uid == $uid and $s.lastReconcileRequest.sequence == 1)
    and $s.execution.sequence > $previous and $s.execution.finishedAt != null
    and $s.execution.trigger == "OnDemand" and $s.execution.result == "Ready"
    and $s.lastReconcileRequest.workflow == $s.execution.workflow
  ' >/dev/null; do
    if (( SECONDS >= deadline )); then
      echo "Scoped request did not complete" >&2
      return 1
    fi
    sleep 4
  done

  # Test the actual CLI shipped in the accepted runner, not go run from source.
  cli_container="$(docker create "$candidate_runner")"
  docker cp "$cli_container:/usr/local/bin/iacstack" "$image_cli"
  docker rm "$cli_container" >/dev/null
  cli_container=""
  chmod +x "$image_cli"
  KUBECONFIG="$config" "$image_cli" kubectl list --state ready -o json |
    jq -e --arg ns "$ns" --arg name "$slot" '
      length == 1 and .[0].namespace == $ns and .[0].name == $name and
      .[0].state == "ready" and .[0].conditionCurrent == true and
      (.[0].workflow.name | length) > 0
    ' >/dev/null
  KUBECONFIG="$config" "$image_cli" kubectl status "$slot" -n "$ns" -o json |
    jq -e --arg ns "$ns" --arg name "$slot" --arg uid "$request_uid" '
      .namespace == $ns and .name == $name and .state == "ready" and
      .requestReadStatus == "Found" and .request.state == "Accepted" and
      .request.uid == $uid and .request.sequence == 1 and
      ((.observedAt | type) == "string") and (has("derivedRequest") | not)
    ' >/dev/null
  echo "Scoped on-demand request and packaged fleet/status CLI without Argo read: PASS" >> "$GITHUB_STEP_SUMMARY"
}
approval_stack() { kubectl -n "$ns" get iacstack compose-manual -o json; }
approval_workflow() { kubectl -n argo-workflows get workflow "$approval_wf" -o json; }

register_native_approval_fixture() {
  local base="$GITHUB_WORKSPACE/published/examples/composable-pipeline"
  local compose="$work/compose"
  cp -R "$base" "$compose"
  sed -i "s/^IAC_ENGINE=tofu$/IAC_ENGINE=$ENGINE/" "$compose/settings.env"
  # Register only the released manual integration and preserve it bit-for-bit
  # across the controller upgrade; the active Workflow uses the old runner.
  sed -n '/^- name: compose-manual$/,/^- name: compose-opa$/{ /^- name: compose-opa$/d; s/^/  /; p; }' \
    "$compose/controller-values.yaml" >> "$example/controller-config.yaml"
  grep -q '^  - name: compose-manual$' "$example/controller-config.yaml"
}
apply_native_workflow() {
  local compose="$work/compose"
  kubectl kustomize "$compose" |
    sed "s|iacstack-runner-opentofu:compose-dev|$baseline_runner|g" |
    kubectl apply -f -
}

wait_at_native_gate() {
  local deadline=$((SECONDS+300)) running
  while (( SECONDS < deadline )); do
    running="$(approval_stack)"
    approval_wf="$(jq -r '.status.execution.workflow // empty' <<<"$running")"
    if [[ -n "$approval_wf" ]] &&
      jq -e '.status.execution | .phase == "Waiting" and .finishedAt == null' <<<"$running" >/dev/null &&
      approval_workflow | jq -e '
        [.status.nodes[]? | select(.type=="Suspend" and .displayName=="approval" and .phase=="Running")] | length == 1
      ' >/dev/null; then
      return 0
    fi
    sleep 3
  done
  echo "Published native approval did not reach a live suspend gate" >&2
  return 1
}

native_gate_snapshot() {
  local stack_json workflow_json
  stack_json="$(approval_stack)"
  workflow_json="$(approval_workflow)"
  jq -cSe -n --argjson stack "$stack_json" --argjson wf "$workflow_json" '
    [$wf.status.nodes[]? | select(.type=="Suspend" and .displayName=="approval" and .phase=="Running")] as $g |
    select($g | length == 1) |
    select($stack.status.execution.phase=="Waiting" and $stack.status.execution.finishedAt==null) |
    {stackUID:$stack.metadata.uid, wfUID:$wf.metadata.uid, wf:$wf.metadata.name, node:$g[0].id,
      seq:$stack.status.execution.sequence, start:$g[0].startedAt}
  ' | sha256sum
}

reject_native_gate() {
  local version argo="$work/argo" deadline=$((SECONDS+300)) app
  app="$(helm list -n argo-workflows --filter '^argo-workflows$' -o json |
    jq -er '.[0].app_version | select(test("^v?[0-9]+[.][0-9]+[.][0-9]+$"))')"
  version="v${app#v}"
  curl -fsSL --retry 3 "https://github.com/argoproj/argo-workflows/releases/download/$version/argo-linux-amd64.gz" |
    gzip -dc > "$argo"
  chmod +x "$argo"
  "$argo" -n argo-workflows node set "$approval_wf" --node-field-selector displayName=approval \
    --output-parameter approval=Reject --phase Succeeded
  # The already-reviewed gate must take the rejection branch on the same Workflow.
  while (( SECONDS < deadline )); do
    if approval_stack | jq -e --arg wf "$approval_wf" --argjson seq "$approval_seq" '
      .status.execution | .workflow==$wf and .sequence==$seq and .finishedAt!=null and .result=="ReconcileBlocked"
    ' >/dev/null; then
      [[ "$(approval_workflow | jq -er '[.status.nodes[]? | select(.displayName=="approval") |
         .outputs.parameters[]? | select(.name=="approval") | .value] | select(length==1) | .[0]')" == Reject ]]
      [[ -z "$(kubectl -n iacstack-quickstart get configmap compose-manual --ignore-not-found -o name)" ]]
      echo "In-flight published native Argo approval preserved and rejected without Apply: PASS" >> "$GITHUB_STEP_SUMMARY"
      return 0
    fi
    sleep 3
  done
  echo "Native gate did not finish as an explicit rejection" >&2
  return 1
}

enable_direct_output_aliases() {
  # Leave the legacy compose-manual mapping intact while migrating direct.
  local values="$example/controller-config.yaml"
  grep -qx '^  - name: direct$' "$values"
  sed -i '/^  - name: direct$/,/^  - name: compose-manual$/{
    s/^        resolvedSource: /        executionBinding: /
    s/^        result: /        executionResult: /
  }' "$values"
  grep -qx '        executionBinding: resolved-source' "$values"
  grep -qx '        executionResult: execution-result' "$values"
}

if [[ "$MODE" == install ]]; then
  enable_direct_output_aliases
  install_chart install "$chart" iacstack-controller "$VERSION" Never
  wait_candidate_crds
  render_workflow "$candidate_runner"
  create_stack
  check_controller_pod || { echo "Candidate controller image did not report readiness" >&2; exit 1; }
  check_runner_pod "$candidate_runner" || { echo "Candidate runner image did not finish successfully" >&2; exit 1; }
  state_metadata >/dev/null
  assert_no_state_lock || { echo "Backend state lock was not released" >&2; exit 1; }
  check_scoped_request_and_fleet
  assert_no_state_lock
  echo "Packaged fresh install with modern output aliases, controller, runner, resource and state: PASS" >> "$GITHUB_STEP_SUMMARY"
else
  base_chart=oci://ghcr.io/iacstack/charts/iacstack-controller
  [[ "$(git -C "$GITHUB_WORKSPACE/published" rev-parse HEAD)" == c89d8d3dbc939f7a26eacf1542475d0435365572 ]]
  [[ "$(git -C "$GITHUB_WORKSPACE/published" rev-parse 'HEAD^{tree}')" == 755ccd19fc6bd061be943958e415bfa6146ed1bf ]]
  pull_evidence="$(helm pull "$base_chart" --version 0.3.0 --destination "$work" 2>&1)"
  grep -Fxq 'Digest: sha256:83f8abbbb211fe375fa4bd99f8b2d817b72385314f7c0f13df973a361fff979f' <<<"$pull_evidence"
  helm show chart "$work/iacstack-controller-0.3.0.tgz" | grep -Fxq 'version: 0.3.0'
  baseline_runner="ghcr.io/iacstack/iacstack-runner-$runner:v0.3.0"
  register_native_approval_fixture
  install_chart install "$work/iacstack-controller-0.3.0.tgz" ghcr.io/iacstack/iacstack-controller v0.3.0 IfNotPresent
  wait_candidate_crds
  render_workflow "$baseline_runner"
  apply_native_workflow
  create_stack
  check_runner_pod "$baseline_runner"
  stack_uid="$(stack | jq -er .metadata.uid)"
  cm_uid="$(configmap | jq -er .metadata.uid)"
  state_before="$(state_metadata)"
  crds_before="$(crd_identities)"
  kubectl apply -f "$work/compose/manual/stack.yaml"
  wait_at_native_gate
  approval_seq="$(approval_stack | jq -er .status.execution.sequence)"
  pending_before="$(native_gate_snapshot)"
  # This disposable fixture is Helm-owned. Do not take fields from another manager
  # or delete/recreate a CRD. Verify the existing owner and dry-run the exact apply.
  assert_helm_crd_ownership
  helm show crds "$chart" > "$work/candidate-crds.yaml"
  kubectl apply --server-side --field-manager=helm --dry-run=server -f "$work/candidate-crds.yaml"
  kubectl apply --server-side --field-manager=helm -f "$work/candidate-crds.yaml"
  wait_candidate_crds
  render_workflow "$candidate_runner"
  enable_direct_output_aliases
  install_chart upgrade "$chart" iacstack-controller "$VERSION" Never
  wait_candidate_crds
  check_controller_pod
  [[ "$(native_gate_snapshot)" == "$pending_before" ]]
  reject_native_gate
  [[ "$(crd_identities)" == "$crds_before" ]]
  assert_helm_crd_ownership
  [[ "$(stack | jq -er .metadata.uid)" == "$stack_uid" && "$(configmap | jq -er .metadata.uid)" == "$cm_uid" ]]
  [[ "$(state_metadata)" == "$state_before" ]]
  [[ "$(stack | jq -er .spec.reconciliation.driftCheckInterval)" == 24h ]]
  [[ "$(stack | jq -er .spec.lifecycle.deletionPolicy)" == Retain ]]
  state_uid="$(get_state_uid)"
  prior_sequence="$(stack | jq -er .status.execution.sequence)"
  kubectl -n "$ns" patch iacstack hello-stack --type=merge -p '{"spec":{"inputs":{"message":"Updated after packaged upgrade"}}}'
  wait_result "$prior_sequence"
  [[ "$(configmap | jq -er .data.message)" == "Updated after packaged upgrade" && "$(configmap | jq -er .metadata.uid)" == "$cm_uid" ]]
  check_runner_pod "$candidate_runner"
  [[ "$(get_state_uid)" == "$state_uid" && "$(state_metadata)" != "$state_before" ]]
  assert_no_state_lock
  check_scoped_request_and_fleet
  assert_no_state_lock
  echo "Published v0.3.0 to packaged $VERSION upgrade, live CRDs and existing state retained, fresh reconciliation with modern output aliases: PASS" >> "$GITHUB_STEP_SUMMARY"
  echo "Managed approval across upgrade: not exercised by the native Argo fixture." >> "$GITHUB_STEP_SUMMARY"
fi
