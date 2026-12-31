# Workflow migration inventory

Proposed operating model, pending activation review. Snapshot of the 21
workflow files at main 658f2136561a7b5974690d771a7b8c04f843401a on
2026-12-28. Each was registered active. Registration also includes paths
outside main. Scope this comparison to files present on main. The new
delivery-preview.yml is an additional PR diagnostic. The custody fixture row
was added after the snapshot for the G3 proposal.

Run IDs below identify sampled [Actions runs](https://github.com/iacstack/iac-stack-controller/actions).
Open each at `actions/runs/<id>` in this repository. Samples reflect the
latest visible run at inspection, including historical revisions. We checked
job conclusions and selected diagnostic logs. No private session contents
are required. All sampled runs succeeded except release.yml where select
failed and downstream jobs were skipped. A successful historical run grants
no authority today. A dash means no standalone run was returned.

| File | Class | Incoming events or callers | Sample |
| --- | --- | --- | --- |
| hosted-distribution.yml | Stable platform release | Read-only PR checks, protected main dispatch | - |
| hosted-custody-check.yml | Proposed diagnostic | PR, inert native custody fixtures | 52631245563 |
| validate.yml | Standard | PR, push, manual, container-images, release-candidate | 52332606463 |
| iacstack-kind-e2e.yml | Standard / internal | Daily 05:00 UTC, manual, validate, container-images | 52308505170 |
| image-build.yml | Internal | validate, container-images | — |
| release-process-validation.yml | Standard | PR | 52332606485 |
| release.yml | Standard protected | Manual, gated phases | 52287730638 |
| documentation-check.yml | Documentation / internal | validate | — |
| documentation-acceptance.yml | Documentation | PR, manual | 52210828979 |
| documentation.yml | Documentation | Manual site deployment | 52140404123 |
| security.yml | Security / internal | Daily 05:30 UTC, manual, validate, container-images, release-candidate twice | 52317172760 |
| kind-parity.yml | Diagnostic | Manual | — |
| kind-stress.yml | Diagnostic | Manual | 50137282635 |
| alpha-regression-dev.yml | Diagnostic | Push, manual | 47207881174 |
| managed-approval-dev.yml | Diagnostic | Push, manual | 47207881434 |
| ansible-kind-lab.yml | Lab | Push, PR, manual | 52026618304 |
| eks-homologation.yml | Lab | Manual registration, separately protected execution | 52000355677 |
| release-080.yml | Historical | Manual | 52027813602 |
| release-085.yml | Historical | Manual | 52139859198 |
| release-candidate.yml | Historical | Manual | 51432871499 |
| promote-reviewed.yml | Historical dependency | Manual | 51663541649 |
| container-images.yml | Historical | Manual | 47550389095 |
| github-release.yml | Historical | Manual | 51433668185 |

## Safe cutover checklist

1. Retain all rows. Re-run the inventory test on the intended base. Audit
   the 11 local reusable calls, all external consumers and dispatch links.
   Review CODEOWNERS, issue forms and pull_request_template.md. Preserve
   compatibility, licensing, verification, skipped checks and rollback fields.
   Search the scripts, tests, ADRs and maintainer runbooks for each old name.
   In particular, scope.py and release-pr-kind.sh query iacstack-kind-e2e
   run history. hosted-085.py reads release-085 history. release-cycle.py,
   release-gate.py and reviewed-release.py bind workflow identities or
   changes to protected paths including promote-reviewed. Keep those paths.
2. Compare required contexts on the actual target branches with repository
   admins. The public rules lookup showed PR, linear history, deletion and
   force-push restrictions on main and no matching rules on the test branch.
   Classic protection lookup returned HTTP 401. Effective required contexts,
   external callers and private runbooks remain unconfirmed. Keep CI gate,
   security, documentation and both scheduled profiles stable. A zero run
   count alone cannot justify retirement.
3. After review, admit one frozen revision through a protected collector
   on the homologation branch. Bind trusted workflow identity, source,
   inputs, attempts and complete case coverage. Compare the old and new
   results in parallel. Keep dev PR checks scoped, with explicit diagnostic
   groups isolated from authoritative queues. Retain EKS ownership and
   outstanding cleanup with the existing lab operator.
4. Before any retirement, record retained run IDs, evidence checksums,
   approvals, access, restore drill and replacement callers. Prove equivalent
   checks, schedules and rollback in a separate reviewed change. Migrate
   one caller at a time. On mismatch stop adoption, revert that caller
   through review and use the original path without rewriting evidence.
   Historical wrappers are candidates for review only. No deletion,
   deactivation, permission change or publisher activation is proposed here.

## Operação

Os 21 arquivos continuam preservados. O inventário distingue os fluxos
principais, internos, de documentação e segurança, de laboratório e históricos.
Antes de qualquer retirada, confirme os checks efetivos, consumidores externos,
agendamentos, retenção e restauração. Em divergência, interrompa a migração
e restaure o chamador anterior por revisão. O laboratório EKS continua sob
responsabilidade de quem abriu a sessão.

## Private Controller v0.9.0

The hosted dispatch below is disabled for this version. Use `release.yml` on
protected main with the existing approved private store, restricted native
runners and environment. No job on a review branch is a release producer.
If the controls are unavailable, stop before staging. Never use an ordinary
Actions artifact, a draft or a public registry as temporary storage.

1. Obtain independent review of the changes after Document. The protected
   `licensing/release-scopes/v0.9.0.json` must bind the exact candidate and
   tree, previous version v0.8.7, both Linux CPUs, all six CLI platforms,
   the existing free self-hosted model and the explicit Kind-only scope.
   Its `deliveryReview` records `qualifiedSHA`, `documentSHA`, `candidateSHA`,
   `candidateTree`, `independent`, `status` and the SHA-256 of
   `git diff --no-ext-diff --no-textconv --no-renames --binary --full-index <Document> <candidate>`.
   Store that hash as `diffSHA256`. Keep three independent reports in
   `reports/<sha256>`, bound as `qualificationReportSHA256`,
   `documentReportSHA256` and `deliveryReportSHA256`. Retain all four original
   Kind history job identities and report hashes in the scope and private
   qualification record. They are one subset of the full reviewed matrix.
2. The first dispatch selects `stage`. A separate `prepare-acceptance` verifies
   both native platforms. Complete the [release checks](release-cycle.md),
   including actual Kind installs, upgrades and guarded rollback, CLI installs
   on each native platform, distribution rights, documentation and security.
   Run `scan-controller` and then `packet` on the same control revision.
   Leave the packet input empty for all preparation jobs. Keep the bundle
   and index unchanged. A changed build needs a fresh review.
3. Inspect the full private packet, its producing run and all referenced
   evidence. A subsequent human decision must name its exact SHA-256 in the
   protected `licensing/artifact-reviews/v0.9.0-<sha256>.json` and enclose
   the same `packet`. Alongside all standard G2 fields record `approvedBy`,
   `approvedAt` with time zone, `decisionReference`, `rightsReviewReference`,
   `humanApproval`, `artifactRightsApproved`, `terraformUseReviewed` and
   `kubectlReviewed`. Use references safe for the repository. Keep sensitive
   evidence private. Only the two decision files may differ on main.
4. Only after those approvals may a separate `promote` dispatch select the
   exact hash. It rechecks the stored bytes before copying paired source
   first, verifies anonymous recovery, then copies the reviewed images and
   chart. Validate both CPUs and the actual CLI, kubectl and notices. Latest
   requires the matching promotion receipt and all six ZIPs. This route has
   one `iacstack.yaml` and one `kubectl-iacstack-SHA256SUMS` for all six ZIPs.
   Check public downloads against the approved asset hashes. On a partial
   write stop, inventory the public state and resolve recovery under review.
   Never replace an existing tag or rebuild an accepted payload.

## Hosted distribution from v0.8.7

**For v0.9.0 follow the private procedure above.**

After qualification, a maintainer dispatches **Hosted Controller distribution**
on protected main with the stable version, the full main commit and one phase.
This dispatch authorizes publication of that pair. No second approval, custody
key or waiting job is required. The build has read access. The publication job
uses the main-only `controller-release` environment. Only Linux writes packages.

```bash
gh workflow run hosted-distribution.yml --ref main -f version="$VERSION" -f revision="$REVISION" -f phase=linux
```

For v0.8.7 the accepted product remains unchanged from b44feb69. The protected
Kind evidence from 52619877286 was reconciled separately (146 cases and eight
cleanups). The original aggregator conclusion remains failed. The release
job does not repeat those cases. Required PR checks remain independent.

Each native job packages its own ZIP with notices and provenance. The Linux
pair also produces four OCI layouts per CPU. AMD64 packages Helm and the
corresponding source. Actions retains public distribution files for seven
days. After both jobs succeed the publisher assembles the indexes, publishes
corresponding source before registry binaries, and uploads the complete Linux
CLI set to a draft before marking Latest. Verify the public chart and assets.

Repeat the dispatch with the same version and revision for `windows`, then
`darwin`. Each adds its own pair and metadata without rebuilding Linux.
If a run stops after a write, inspect the existing tag, registry and release
assets before recovery. Never replace published bytes or rerun a job with
artifacts from another attempt.

| Phase | Krew manifest | Checksums |
| --- | --- | --- |
| Linux | `iacstack.yaml` | `kubectl-iacstack-SHA256SUMS` |
| Windows | `iacstack-windows.yaml` | `kubectl-iacstack-windows-SHA256SUMS` |
| macOS | `iacstack-darwin.yaml` | `kubectl-iacstack-darwin-SHA256SUMS` |

**Disponibilidade da CLI em português.** A v0.8.7 começa com Linux AMD64 e ARM64.
Windows vem em seguida e macOS por último, cada um nas mesmas duas arquiteturas.
Antes de instalar, confira se os arquivos do seu sistema já estão na release
e valide o ZIP com a lista de hashes da linha correspondente. Cada manifesto
Krew cobre apenas o seu sistema. Uma etapa pendente não indica suporte publicado.
