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

## Controller v0.9.0 on GitHub

[ADR 0040](adr/0040-controller-090-hosted.md) requires a release-specific
process decision. Both actions below use **Hosted Controller distribution**
on protected main, version `v0.9.0`, the full approved main SHA and the
main-only `controller-release` environment. Do not dispatch the historical
`Controller release` workflow or the direct platform phases for this version.

1. Confirm scope, target commit, authorized writers, protected environment,
   existing zero-spend limits and destinations. Reconcile the qualified
   product and documented changes against that revision. Keep prior
   qualification evidence only for unchanged inputs. Confirm distribution
   rights and the [runner terms](licensing.md#controller-v090-runner-review).
2. Dispatch `prepare-090` with all review inputs empty. Six native jobs
   produce and check the CLI ZIPs, including notices. The Linux jobs check
   both architectures of four images. Linux amd64 also packages the chart
   and corresponding source. Only the upload step receives an explicit token
   in each native job. An unpublished draft named for the producer run
   carries six archives and `review.json`. Never publish that draft.
3. Inspect the successful run and all native receipts, security findings,
   install checks, supported limits, source and third-party materials including
   Terraform, kubectl, NOTICE, SBOM and provenance. Verify EN/PT documentation,
   the release notes and applicable upgrade and rollback evidence. Compare
   the SHA-256 of the downloaded `review.json` with the job summary. Follow
   the private package checks below. Keep the actual evidence private.
4. Only after the maintainer explicitly accepts these exact bytes, use
   `publish-090` with `producer_run` and the approved 64-character hex
   hashes of `review.json` (`approved_packet`) and `package-evidence.json`
   (`approved_evidence`). The job checks the producer, six downloads,
   source applicability, summary and index before copying the source first.
   It verifies public source recovery before the four images and Helm chart.
   It checks anonymous pulls and publishes the final release with six ZIPs,
   three manifests and three checksum files. Confirm anonymous downloads,
   tag, Latest and the versioned documentation.
5. On changed, missing or conflicting data, stop. Retain the original run,
   inspect any partial writes and obtain a recovery decision. Do not rerun
   jobs, overwrite a tag or promote a different packet. Draft cleanup is
   separate from publication.

### Private package evidence for G2

Use the original six `native-*.zip` files and `review.json` from the
same draft. Check out the exact producer revision on a private Linux amd64
host with the v0.8.7 tag, Python 3.11+, PyYAML 6.0.3 and Helm. Set
`DOWNLOADS` to that directory, `WORK` to a new private path outside Git,
`PACKET` to the hash from the run summary and `TRIVY` to the Linux-64bit
archive pinned by `security.yml`. Use a current Trivy vulnerability database.
Keep the raw files, logs, identities and cluster details private.

```sh
python3 -B tools/delivery/check_090.py --work "$WORK" --review-sha256 "$PACKET" \
  prepare --downloads "$DOWNLOADS" --trivy "$TRIVY"
```

The command reconstructs the packet, checks the six CLI receipts and
source copies against the joined images, derives the packaged CRDs and
scans all four images for both Linux architectures. Inspect the actual
reports under `security/`. Critical or fixable High findings block the
controller. Review any runner findings explicitly. The source receipt
is `bundle/upstream-source-verification.json`. Compare its hash and source
index with `manifest.upstream_sources` in `review.json`.

For the real package checks use the isolated acceptance environment with
`VERSION=v0.9.0 ARCH=amd64 BUNDLE="$WORK/bundle" bash .github/ci/release-bundle.sh load-local`.
Use the archived chart and copy `/usr/local/bin/iacstack` from a loaded
runner to `$WORK/acceptance-cli/iacstack`. Check its hash against
`acceptance-inputs.json`. The verifier does not deploy or generate test
observations. Have the acceptance harness save one private `cases/<id>.json`
per actual run under `$WORK`, using these IDs.

- `install-{argo,tekton}-{terraform,tofu}` covers four clean installations.
- `upgrade-rollback-argo-{terraform,tofu}` covers two upgrades from the
  published v0.8.7, each followed by rollback and restoration.

Each report records `id`, `mode`, `engine`, `tool`, the file SHA-256
`inputsSHA256`, `manifestSHA256`, `digests`, `cliSHA256`, `chartSHA256`,
`observedConfigs` keyed by controller and active runner, `crds` (count),
`crdUIDs` (name to UID), `status`, `exitCode`, `ready`, `assertionsComplete`
and `cleanupComplete`. Upgrade reports also record `previousVersion`,
`previousSHA`, `previousCRDs`, `previousCRDUIDs`, `rolledBackCRDUIDs`,
`restoredCRDUIDs`, `identityPreserved`, `rollbackReady` and `rollbackComplete`.
Capture `uid`, `lineage` and `stateSHA256` at each of `before`, `upgraded`,
`rolledBack` and `restored`. Retain observations independently of the expected
inputs. A missing observation leaves the check pending.

```sh
python3 -B tools/delivery/check_090.py --work "$WORK" --review-sha256 "$PACKET" verify
```

Re-run `verify` against the private reports to reproduce the summary
and its SHA-256. Inspect both raw results and summary before G2. Only
the sanitized `package-evidence.json` (hashes, counts, identifiers and
check outcomes) may accompany `review.json` in the existing transport
draft. Approval covers both digests together. The publication job checks
the summary against reconstructed inputs. It cannot verify private
observations by itself or grant human approval.

### Operação da v0.9.0

Na main protegida, confira a versão, a revisão completa, os destinos e
quem pode acessar o rascunho. Execute `prepare-090` uma vez com os campos
de revisão vazios. Verifique os seis pacotes, as imagens, o chart, as
fontes, os avisos e as provas do mesmo lote. Confira o hash de
`review.json` com o resumo da execução. Use os comandos acima para conferir
as oito imagens Linux e os relatórios reais das quatro instalações e dos
dois ciclos de upgrade e rollback. Guarde as provas brutas em local privado.
Acrescente ao rascunho apenas o resumo sanitizado `package-evidence.json`.
Após o aceite humano do G2 sobre o lote exato, informe a execução original
e os hashes aceitos dos dois JSONs em `publish-090` (`approved_packet` e
`approved_evidence`).
Nunca publique o rascunho de transporte. Em falha parcial, interrompa e
confira os destinos antes de decidir sobre a recuperação.

## Hosted distribution from v0.8.7

**For v0.9.0 follow the separate review procedure above.**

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
