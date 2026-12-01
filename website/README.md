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

## Languages and search

English pages use the default Markdown filename. Add a matching `.pt-br.md` file with the same page path for Brazilian Portuguese. The sidebar and language switcher use the corresponding page in each language. Each build produces a separate client-side search index for English and Portuguese.

## Build and publish

The Documentation workflow creates a build artifact for changes on the docs branch and for pull requests touching the site. Publishing requires a manual run from `main` with the **Publish the documentation to GitHub Pages** input selected. For the first publication, select **GitHub Actions** under the repository's **Settings → Pages**. GitHub Pages plan and organization policies apply while the repository is private.

The Pages workflow obtains the deployment base URL from GitHub. For a custom domain, verify the domain in the organization, add it to Pages, point DNS to GitHub Pages, then confirm HTTPS. The default project URL is available when the site is first deployed.

## Product branding

The approved vector logo and symbol are in `static/brand/`. The navbar explicitly renders the square mark using a CSS pseudo-element with an embedded SVG data URI in `assets/scss/_styles_project.scss`, independently of Docsy’s optional navbar logo markup. The site favicon uses `static/favicon.svg`. Keep the embedded SVG and favicon synchronized with `static/brand/mark.svg`. The main GitHub README references the full wordmark directly.
