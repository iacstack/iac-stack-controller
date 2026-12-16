#!/usr/bin/env bash
set -euo pipefail
[[ "$VERSION" == v0.1.1 && "$ENGINE" =~ ^(terraform|tofu)$ && "$MODE" =~ ^(install|upgrade)$ ]]
[[ "$EVIDENCE_RUN_ID" == 49843541380 && "$ACCEPTED_MANIFEST_SHA256" =~ ^[a-f0-9]{64}$ ]]
ref=ae9d8a4cb22da9fa05916be7abc169631748a479
tree=22c96395f1f9434b0f8241ae9ab752d0d8ea6ec2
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
cluster="iacstack-accept"
export BUNDLE="$work/bundle" KUBECONFIG="$work/kubeconfig" DOCKER_CONFIG="$work/docker-config" HELM_REGISTRY_CONFIG="$work/helm.json"
mkdir "$DOCKER_CONFIG"
cleanup() {
  local code=$?
  trap - EXIT
  if (( code != 0 )) && [[ -s "$KUBECONFIG" ]]; then
    kubectl -n platform-system get iacstack hello-stack -o json |
      jq -c '{execution:.status.execution|{result,reason,sequence}, conditions:[.status.conditions[]?|{type,status,reason}]}' || true
    kubectl -n argo-workflows get workflows,pods --no-headers || true
  fi
  if kind delete cluster --name "$cluster" && ! kind get clusters | grep -Fxq "$cluster"; then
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
example=website/static/examples/quickstart
helm upgrade --install argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm \
  --version 2.0.20 -n argo-workflows --create-namespace --wait --timeout 5m
kubectl wait --for=condition=Established crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io --timeout=120s
chart="$BUNDLE/iacstack-controller-0.1.1.tgz"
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
create_stack() {
  # The fixture clones a branch when it starts without a resolved reference.
  [[ "$(git ls-remote "https://github.com/$repo.git" refs/heads/test/release-homologation | cut -f1)" == "$ref" ]]
  sed 's|version: main$|version: test/release-homologation|' "$example/stack.yaml" | kubectl apply -f -
  wait_result 0
  [[ "$(configmap | jq -er .data.message)" == "Hello from IaCStack" ]]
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
  return 1
}
configmap() { kubectl -n iacstack-quickstart get configmap hello-stack -o json; }
stack() { kubectl -n "$ns" get iacstack hello-stack -o json; }
schema() {
  kubectl get crd iacstacks.iacstack.io iacstackapprovals.iacstack.io -o json |
    jq -cS '[.items[] | {name:.metadata.name, spec}] | sort_by(.name)' | sha256sum
}
state_metadata() {
  local name
  name="tfstate-default-hello-stack"
  # Compare identity and payload hash without emitting the state, even on failure.
  kubectl -n iacstack-quickstart get secret "$name" -o json |
    jq -cSe '{uid:.metadata.uid,data:.data}' | sha256sum
}
check_runner_pod() {
  local img="$1"
  kubectl -n argo-workflows get pods -o json |
    jq -e --arg img "$img" 'any(.items[]; . as $pod | any(.spec.containers[]; .image==$img and (.name as $n | any($pod.status.containerStatuses[]?; .name==$n and ((.imageID // "")|length)>0 and .state.terminated.exitCode==0))))' >/dev/null
}
check_controller_pod() {
  kubectl -n "$ns" get pods -o json | jq -e --arg img "$controller" '
    any(.items[]; . as $pod | any(.spec.containers[]; .image==$img and (.name as $n | any($pod.status.containerStatuses[]?; .name==$n and .ready and ((.imageID // "")|length)>0))))' >/dev/null
}
if [[ "$MODE" == install ]]; then
  install_chart install "$chart" iacstack-controller "$VERSION" Never
  wait_crds
  render_workflow "$candidate_runner"
  create_stack
  check_controller_pod
  check_runner_pod "$candidate_runner"
  state_metadata >/dev/null
  echo "Packaged fresh install, controller, runner, resource and state: PASS" >> "$GITHUB_STEP_SUMMARY"
else
  base_chart=oci://ghcr.io/iacstack/charts/iacstack-controller
  helm pull "$base_chart" --version 0.1.0 --destination "$work"
  baseline_runner="ghcr.io/iacstack/iacstack-runner-$runner:v0.1.0"
  install_chart install "$work/iacstack-controller-0.1.0.tgz" ghcr.io/iacstack/iacstack-controller v0.1.0 IfNotPresent
  wait_crds
  render_workflow "$baseline_runner"
  create_stack
  check_runner_pod "$baseline_runner"
  stack_uid="$(stack | jq -er .metadata.uid)"
  cm_uid="$(configmap | jq -er .metadata.uid)"
  state_before="$(state_metadata)"
  schema_before="$(schema)"
  render_workflow "$candidate_runner"
  install_chart upgrade "$chart" iacstack-controller "$VERSION" Never
  wait_crds
  check_controller_pod
  [[ "$(schema)" == "$schema_before" ]]
  [[ "$(stack | jq -er .metadata.uid)" == "$stack_uid" && "$(configmap | jq -er .metadata.uid)" == "$cm_uid" ]]
  [[ "$(state_metadata)" == "$state_before" ]]
  prior_sequence="$(stack | jq -er .status.execution.sequence)"
  kubectl -n "$ns" patch iacstack hello-stack --type=merge -p '{"spec":{"inputs":{"message":"Updated after packaged upgrade"}}}'
  wait_result "$prior_sequence"
  [[ "$(configmap | jq -er .data.message)" == "Updated after packaged upgrade" && "$(configmap | jq -er .metadata.uid)" == "$cm_uid" ]]
  check_runner_pod "$candidate_runner"
  state_metadata >/dev/null
  echo "Published v0.1.0 to packaged v0.1.1 upgrade, live CRDs and existing state retained, new reconciled change: PASS" >> "$GITHUB_STEP_SUMMARY"
fi