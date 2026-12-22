# Documentation site

The site uses Hugo Extended and Docsy. Hugo source lives in `website/`. The current repository documentation remains in `docs/` while the release guides are prepared.

## Preview locally

Install Go 1.24 or later, Node.js 24 and Hugo Extended 0.160.1, then run from the repository root:

```bash
cd website
npm ci --ignore-scripts
hugo server
```

Build the static preview with `hugo --source website --gc --minify`. The output is written to `website/public/`.

## Preview documentation pull requests

The public website stays on GitHub Pages. Use a separate Cloudflare Pages project for reviews so that a PR cannot replace the official site. No GitHub Actions deployment token or production DNS change is needed.

### One-time maintainer setup

In Cloudflare **Workers & Pages**, create a **Pages** project using [GitHub integration](https://developers.cloudflare.com/pages/configuration/git-integration/github-integration/) and authorize access to just `iacstack/iac-stack-controller`. Use the following settings:

| Setting | Value |
| --- | --- |
| Framework preset | None |
| Production branch | `main`; disable automatic production deployments under **Settings → Build → Branch control** |
| Preview branches | All non-production branches (or exclude `dependabot/*` with custom branches) |
| Root directory | Repository root, so Hugo can read `docs/diagrams/` |
| Build command | `bash website/scripts/build-preview.sh` |
| Build output directory | `website/public` |
| Build variables (Preview) | `HUGO_VERSION=0.160.1`, `GO_VERSION=1.24.3`, `NODE_VERSION=24`, `SKIP_DEPENDENCY_INSTALL=1` |
| Build watch paths (include) | `website/*` and `docs/diagrams/*` |
| Custom domain | None; do not attach `iacstack.io` |

If setup attempts an initial build of `main`, there should be no preview: the script rejects it. Disable automatic production deployments before verifying the first PR build. Keep the Cloudflare check out of required branch protection; non-site PRs and forks do not get a hosted preview. The existing GitHub CI gate continues to run independently.

### Review a change

Open a PR from a branch in this repository and change a watched path. Once the Cloudflare Pages check passes, open its preview URL from the PR or the Cloudflare deployment list. The branch URL follows the latest deployed commit; use the unique deployment URL if you need to review or share a specific revision. Reviews should cover the English and Portuguese menus, language switcher, search, diagrams and downloadable examples. Confirm that navigation stays on the preview host.

Cloudflare preview URLs are public by default, even though they are [marked `noindex`](https://developers.cloudflare.com/pages/configuration/preview-deployments/). Publish only content that is safe to share before merge. Do not use previews for secrets or unpublished security fixes. Fork PRs can use the local build above and the GitHub Actions artifact instead. To stop previews, disable the Cloudflare preview builds; the GitHub Pages publication process is unaffected.

## Preview the next alpha without opening a PR

Use the same Git repository and a separate Cloudflare Pages project. Do not
change the domain or publishing workflow on the official GitHub Pages site.

1. Open **Workers & Pages → Create → Pages → Import an existing Git repository**.
   Connect GitHub and authorize only `iacstack/iac-stack-controller`.
2. Create a project dedicated to the alpha preview with these settings:

   | Setting | Value |
   | --- | --- |
   | Project name | `iacstack-alpha-preview` (or another available name) |
   | Production branch **of this Pages project** | `dev/v0.1.0-alpha.3`, **not** `main` |
   | Preview branches | None, unless you also want separate per-branch builds |
   | Framework preset | None |
   | Root directory | Repository root (leave blank) |
   | Build command | `bash website/scripts/build-preview.sh` |
   | Build output directory | `website/public` |
   | Build variables in Production | `HUGO_VERSION=0.160.1`, `GO_VERSION=1.24.3`, `NODE_VERSION=24`, `SKIP_DEPENDENCY_INSTALL=1` |

3. Deploy and open the project's assigned `*.pages.dev` URL. Check
   `/docs/labs/composable/` and `/docs/operations/terminal-approval/`, or their
   `/pt-br/` equivalents. The development build includes these Hugo drafts;
   the normal public build does not. On each language’s homepage, check the
   reconciliation MP4 and GIF fallback. The How it works article links to that
   same demo rather than loading it again.
4. Only after checking the Pages URL, optionally add `preview.iacstack.io` in the
   project's **Custom domains**. When the domain is active, set
   `IACSTACK_PREVIEW_URL=https://preview.iacstack.io` in that project's build
   variables and redeploy. Do not attach the bare domain `iacstack.io` or change
   its existing DNS records. The preview is public with a noindex header, not
   private. Do not put secrets or private data in the development branch.

Local alternative: run `cd website && npm ci --ignore-scripts && hugo server -D`.
For a local static build with the draft docs, use
`hugo --source website -D --baseURL http://localhost:1313/` from the repository root.

## Languages and search

English pages use the default Markdown filename. Add a matching `.pt-br.md` file with the same page path for Brazilian Portuguese. The sidebar and language switcher use the corresponding page in each language. Each build produces a separate client-side search index for English and Portuguese.

## Build and publish

The pull request CI runs the documentation build check for site changes. The Documentation workflow also supports a manual build preview. Publishing requires a manual run from `main` with the **Publish the documentation to GitHub Pages** input selected. For the first publication, select **GitHub Actions** under the repository's **Settings → Pages**. GitHub Pages plan and organization policies apply while the repository is private.

The canonical website is [https://iacstack.io/](https://iacstack.io/). Hugo uses this root URL by default; the publishing workflow reads the configured Pages deployment URL and passes it to Hugo. Verify the custom domain in the organization, configure it in Pages, point DNS to GitHub Pages, and enable HTTPS when the certificate is available. After changing the domain, publish a fresh build from main and check the English and Portuguese navigation, styles, search, and downloadable examples at the new root URL.

## Product branding

The approved vector logo and symbol are in `static/brand/`. The navbar explicitly renders the square mark using a CSS pseudo-element with an embedded SVG data URI in `assets/scss/_styles_project.scss`, independently of Docsy’s optional navbar logo markup. The site favicon uses `static/favicon.svg`. Keep the embedded SVG and favicon synchronized with `static/brand/mark.svg`. The main GitHub README references the full wordmark directly.


## Policy Gate example source

`static/examples/policy-gate/` is the static source rendered by the bilingual learning guide and used to build its runner. Keep the learning workflow separate from the reinforced RFC-001 evidence profile. Do not add test hooks or raw runtime files here.

After changing its executable files, run `python3 website/scripts/package-policy-gate.py` from the repository root, commit the source, then set `website/data/policyGateExample.json` to that immutable source commit. Build both engine images with that example revision (the module has a separate pinned revision) and validate the exact downloaded ZIP before setting `learningValidated: true`. The documentation CI checks the source manifest and ZIP equality with `--check`. A docs-only wording/style change does not require a new runner revision.
