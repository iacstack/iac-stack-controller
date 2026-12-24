#!/usr/bin/env bash
set -euo pipefail
: "${D:?}" "${LAB:?}" "${REV:?}"
[[ "$LAB" == iacstack-rfc005-007-* && "$REV" =~ ^[a-z0-9]+$ ]]
ctx="$D/context"
p=tests/e2e/parity
module=website/static/examples/quickstart/module
mkdir -p "$ctx/$p/source/$module" "$ctx/$module" "$ctx/examples/tekton" "$ctx/examples/composable-pipeline"
cp "$module/main.tf" "$ctx/$module/"
cp "$module/main.tf" "$ctx/$p/source/$module/"
cat >>"$ctx/$p/source/$module/main.tf" <<'TF'

resource "kubernetes_config_map_v1" "second" {
  count = var.message == "partial" ? 1 : 0
  metadata {
    name      = "${var.stack_name}-second"
    namespace = "iacstack-quickstart"
  }
  data       = { owner = "fixture" }
  depends_on = [kubernetes_config_map_v1.example]
}
TF
(
 cd "$ctx/$p/source"
 git init -q
 printf baseline >expected.txt
 git add "$module/main.tf" expected.txt
 export GIT_AUTHOR_DATE=2026-01-01T00:00:00Z GIT_COMMITTER_DATE=2026-01-01T00:00:00Z
 git -c user.name=kind -c user.email=kind@example.invalid commit -q -m fixture || git diff --cached --quiet
 git rev-parse HEAD > "$D/reference"
)
cp -R examples/composable-pipeline/{scripts,policy} "$ctx/examples/composable-pipeline/"
cp examples/tekton/execute.py "$ctx/examples/tekton/"
cp "$p/interrupt.tf" "$p/check.py" "$p/overlay.py" "$ctx/$p/"
docker build --build-arg LAB="$LAB" -f "$p/runner.Dockerfile" -t "parity-runner:$LAB-$REV" "$ctx"
