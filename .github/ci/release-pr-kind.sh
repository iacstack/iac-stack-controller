#!/usr/bin/env bash
set -euo pipefail

# The caller selects only the same-repository pull request from the
# homologation branch into the v0.3.0 main baseline. Fail closed on drift.
branch=test/release-homologation
baseline=c89d8d3dbc939f7a26eacf1542475d0435365572
die() { printf '%s\n' "$*" >&2; exit 1; }
[[ "$GITHUB_REPOSITORY" == iacstack/iac-stack-controller &&
   "$GITHUB_EVENT_NAME" == pull_request &&
   "$PR_HEAD_REPOSITORY" == "$GITHUB_REPOSITORY" &&
   "$PR_HEAD_BRANCH" == "$branch" && "$PR_BASE_BRANCH" == main &&
   "$PR_BASE_SHA" == "$baseline" &&
   "$PR_HEAD_SHA" =~ ^[a-f0-9]{40}$ ]] || die 'Unexpected v0.4.0 promotion context.'
[[ "$(git rev-parse HEAD)" == "$GITHUB_SHA" &&
   "$(git rev-parse HEAD^1)" == "$baseline" &&
   "$(git rev-parse HEAD^2)" == "$PR_HEAD_SHA" &&
   "$(git rev-parse 'HEAD^{tree}')" == "$(git rev-parse "$PR_HEAD_SHA^{tree}")" ]] ||
  die 'The GitHub test merge is not the exact qualified candidate tree.'
[[ "$(grep -Ec '^## v0\.4\.0[[:blank:]]' CHANGELOG.md)" == 1 ]] || die 'Declare exactly one v0.4.0 changelog entry.'

paths="$(git diff --name-only --no-renames "$baseline" "$PR_HEAD_SHA")"
[[ -n "$paths" ]] || die 'The release candidate must differ from its baseline.'
while IFS= read -r path; do
  case "$path" in
    README.md|CHANGELOG.md|docs/*|website/content/*|website/layouts/home.html|website/hugo.*|website/config/*|\
    website/i18n/en.yaml|website/i18n/pt-br.yaml|\
    website/layouts/_partials/navbar-lang-selector.html|\
    website/layouts/_partials/sidebar-tree.html|\
    website/layouts/_shortcodes/quickstart-command.html|\
    website/static/examples/consumer/workflow.yaml|\
    website/static/examples/eks-lab/workflows/steps/direct.yaml|\
    website/static/examples/eks-lab/workflows/steps/manual.yaml|\
    website/static/examples/eks-lab/workflows/steps/opa.yaml|\
    website/static/examples/kind-lab/manual-workflow.yaml|\
    internal/cli/*|internal/controller/reconciler_test.go|tests/e2e/run.py|tests/release/test_bundle_promotion.py|\
    .github/ci/release-bundle.sh|.github/ci/release-pr-kind.sh|\
    .github/workflows/iacstack-kind-e2e.yml|.github/workflows/release-candidate.yml|\
    .github/workflows/documentation-acceptance.yml) ;;
    *) die "Ineligible for focused CLI release qualification: $path" ;;
  esac
done <<<"$paths"

runs="$(gh api --paginate --slurp \
  "repos/$GITHUB_REPOSITORY/actions/workflows/iacstack-kind-e2e.yml/runs?branch=test%2Frelease-homologation&event=workflow_dispatch&status=success&head_sha=$PR_HEAD_SHA&per_page=100" |
  jq -r --arg sha "$PR_HEAD_SHA" --arg branch "$branch" \
    '[ .[].workflow_runs[] | select(.head_sha == $sha and .head_branch == $branch and
         .event == "workflow_dispatch" and .conclusion == "success") | .id ] | reverse | .[]')"
while IFS= read -r run; do
  [[ "$run" =~ ^[0-9]+$ ]] || continue
  if EVIDENCE_RUN_ID="$run" VERSION=v0.4.0 KIND_PROFILE=terraform-v040 GITHUB_SHA="$PR_HEAD_SHA" \
     bash "$(dirname -- "${BASH_SOURCE[0]}")/release-bundle.sh" verify-kind; then
    printf 'Reused exact v0.4.0 Terraform Kind evidence: run %s, candidate %s\n' "$run" "$PR_HEAD_SHA"
    exit 0
  fi
done <<<"$runs"
die 'No successful focused Terraform Kind evidence for this exact v0.4.0 candidate.'
