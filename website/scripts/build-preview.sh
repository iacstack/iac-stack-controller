#!/usr/bin/env bash
set -euo pipefail

if [[ -z "${CF_PAGES_BRANCH:-}" ]]; then
  echo 'CF_PAGES_BRANCH is required for a Cloudflare Pages build.' >&2
  exit 1
fi

preview_url="${IACSTACK_PREVIEW_URL:-${CF_PAGES_URL:-}}"
args=()
# Preserve the configured command while keeping stable-origin navigation.
if [[ "$CF_PAGES_BRANCH" == main || "$CF_PAGES_BRANCH" == docs-preview ]]; then
  if [[ -n "${IACSTACK_PREVIEW_URL:-}" ]]; then
    echo 'IACSTACK_PREVIEW_URL is only supported for alpha previews.' >&2
    exit 1
  fi
  preview_url=https://iac-stack-controller.pages.dev
  if [[ "$CF_PAGES_BRANCH" == docs-preview ]]; then
    preview_url=https://docs-preview.iac-stack-controller.pages.dev
  fi
elif [[ "$CF_PAGES_BRANCH" =~ ^dev/v[0-9]+\.[0-9]+\.[0-9]+-alpha\.[0-9]+$ ]]; then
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

# Keep Docsy source links on the same revision as the adoption preview.
if [[ "$CF_PAGES_BRANCH" == docs/eks-s3-adoption-085 ]]; then
  export HUGOxPARAMSxGITHUB_BRANCH="$CF_PAGES_BRANCH"
fi

cd "$(dirname "${BASH_SOURCE[0]}")/.."
npm ci --ignore-scripts
hugo --baseURL "$preview_url" --gc --minify --panicOnWarning --cleanDestinationDir "${args[@]}"
python3 scripts/guard-official-assets.py --site . --output public --base-url "$preview_url"
node scripts/check-search.mjs

# Cloudflare is a public mirror/preview; iacstack.io remains the official site.
# Preserve noindex on main, development branches and pull request previews.
printf '/*\n  X-Robots-Tag: noindex, nofollow\n' >> public/_headers

# Verify both documentation roots and the preview origin in the generated site.
test -s public/docs/index.html
test -s public/pt-br/docs/index.html
grep -Fq "$preview_url" public/sitemap.xml

# The homepage is the only page that embeds the demo in each language.
for lang in en pt-br; do
  root=public
  if [[ "$lang" == pt-br ]]; then root=public/pt-br; fi
  home="$root/index.html"
  article="$root/docs/how-it-works/index.html"
  test "$(grep -o '<video' "$home" | wc -l)" -eq 1
  gif=ec2-reconciliation.en.gif
  if [[ "$lang" == pt-br ]]; then gif=ec2-reconciliation.gif; fi
  test "$(grep -Fo "/media/$gif" "$home" | wc -l)" -eq 1
  test -s "public/media/$gif"
  grep -Fq "#reconciliation-demo" "$article"
  if grep -Eq '<video|/media/ec2-reconciliation(\.en)?\.gif' "$article"; then
    echo 'The article should link to the demo, not embed it again.' >&2
    exit 1
  fi
  for format in mp4 webp; do
    grep -Fq "/media/ec2-reconciliation.$lang.$format" "$home"
    test -s "public/media/ec2-reconciliation.$lang.$format"
  done
  if (( ${#args[@]} )); then
    test -s "$root/docs/labs/composable/index.html"
    test -s "$root/docs/operations/terminal-approval/index.html"
    grep -Fq '/docs/operations/terminal-approval/' "$root/docs/operations/index.html"
    grep -Fq '/docs/labs/composable/' "$root/docs/labs/index.html"
  else
    test ! -e "$root/docs/operations/terminal-approval/index.html"
    test ! -e "$root/docs/labs/composable/index.html"
    if grep -Fq '/docs/operations/terminal-approval/' "$root/docs/operations/index.html" ||
       grep -Fq '/docs/labs/composable/' "$root/docs/labs/index.html"; then
      echo 'An unreleased guide is linked from the stable docs.' >&2
      exit 1
    fi
  fi
done
cmp ../docs/media/ec2-reconciliation.gif public/media/ec2-reconciliation.gif
