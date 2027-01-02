#!/usr/bin/env bash
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ $LAB =~ ^iacstack-rfc005-007-p[0-9]+-[0-9]+-[0-9]+$ ]]
export D="$RUNNER_TEMP/$LAB" CANDIDATE="$GITHUB_SHA"
export KUBECONFIG="$D/kubeconfig" PATH="$D:$PATH" IACSTACK_INSTALLATION_NAMESPACE=production
tree="$D/tree"
case "$1" in
  up)
    test "$(git rev-parse HEAD)" = "$CANDIDATE"
    mkdir "$D" "$tree"
    git archive HEAD | tar -x -C "$tree"
    cd "$tree"
    python3 tests/e2e/platform/prepare.py
    bash tests/e2e/parity/kind.sh "$DRIVER"
    ;;
  beta)
    cd "$tree"
    [[ $(kubectl config current-context) == "kind-$LAB" ]]
    [[ $(git -C "$GITHUB_WORKSPACE" rev-parse HEAD) == "$CANDIDATE" ]]
    kubectl iacstack generate workflow --engine "$DRIVER" --preset manual-approval --output "$D/generated"
    grep -Fx 'apiVersion: iacstack.io/v1beta1' "$D/generated/examples/stack.example.yaml"
    kubectl iacstack contract validate "$D/generated/examples/stack.example.yaml"
    python3 -Bu tests/e2e/platform/status_091.py
    ;;
  test)
    cd "$tree"
    [[ $(kubectl config current-context) == "kind-$LAB" ]]
    python3 -Bu tests/e2e/platform/live.py
    ;;
  down)
    if [[ -f "$D/created" ]]; then
      bash tests/e2e/parity/kind.sh down
      test ! -e "$KUBECONFIG"
      echo "CLEANUP PASS $LAB"
    else
      echo "No cluster ownership marker"
    fi
    ;;
  *) exit 2 ;;
esac
