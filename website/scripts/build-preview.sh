#!/usr/bin/env bash
set -euo pipefail

if [[ -z "${CF_PAGES_BRANCH:-}" || "$CF_PAGES_BRANCH" == main ]]; then
  echo 'This script is for non-main documentation previews only.' >&2
  exit 1
fi

preview_url="${CF_PAGES_URL:-}"
if [[ ! "$preview_url" =~ ^https://[a-z0-9-]+\.[a-z0-9-]+\.pages\.dev/?$ ]]; then
  echo 'CF_PAGES_URL must be an HTTPS Cloudflare Pages preview URL.' >&2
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
hugo --baseURL "$preview_url" --gc --minify --panicOnWarning

# Verify both documentation roots and the preview origin in the generated site.
test -s public/docs/index.html
test -s public/pt-br/docs/index.html
grep -Fq "$preview_url" public/sitemap.xml
