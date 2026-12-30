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
