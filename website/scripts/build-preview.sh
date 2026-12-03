#!/usr/bin/env bash
set -euo pipefail

if [[ -z "${CF_PAGES_BRANCH:-}" || "$CF_PAGES_BRANCH" == main ]]; then
  echo 'This script is for non-main documentation previews only.' >&2
  exit 1
fi

preview_url="${IACSTACK_PREVIEW_URL:-${CF_PAGES_URL:-}}"
args=()
if [[ "$CF_PAGES_BRANCH" =~ ^dev/v[0-9]+\.[0-9]+\.[0-9]+-alpha\.[0-9]+$ ]]; then
  if [[ ! "$preview_url" =~ ^https://([a-z0-9-]+\.)?[a-z0-9-]+\.pages\.dev/?$ && "$preview_url" != https://preview.iacstack.io && "$preview_url" != https://preview.iacstack.io/ ]]; then
    echo 'Development preview requires a Pages URL or https://preview.iacstack.io.' >&2
    exit 1
  fi
  args+=(--buildDrafts)
elif [[ -n "${IACSTACK_PREVIEW_URL:-}" || ! "$preview_url" =~ ^https://[a-z0-9-]+\.[a-z0-9-]+\.pages\.dev/?$ ]]; then
  echo 'CF_PAGES_URL must be an HTTPS Cloudflare Pages deployment preview URL.' >&2
  exit 1
fi
preview_url="${preview_url%/}/"

hugo_version="$(hugo version)"
if [[ ! "$hugo_version" =~ ^hugo[[:space:]]v0\.160\.1([-+[:space:]]|$) || "$hugo_version" != *+extended* ]]; then
  printf 'Hugo Extended 0.160.1 is required; found: %s\n' "$hugo_version" >&2
  exit 1
fi

cd "$(dirname "${BASH_SOURCE[0]}")/.."
npm ci --ignore-scripts
hugo --baseURL "$preview_url" --gc --minify --panicOnWarning --cleanDestinationDir "${args[@]}"

# The Cloudflare project can call this its production branch. It is still a
# public development preview, so explicitly prevent search indexing.
printf '/*\n  X-Robots-Tag: noindex, nofollow\n' >> public/_headers

# Verify both documentation roots and the preview origin in the generated site.
test -s public/docs/index.html
test -s public/pt-br/docs/index.html
grep -Fq "$preview_url" public/sitemap.xml
