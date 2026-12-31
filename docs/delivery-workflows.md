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

Follow [ADR 0041](adr/0041-controller-090-platforms.md) after the scoped
process decision and integration on protected main. Use **Hosted Controller
distribution** with the approved full main SHA and the main-only
`controller-release` environment. Confirm the destinations, authorized
writers, zero additional spend and [runner terms](licensing.md#controller-v090-runner-review).
Reuse prior qualification only where the inputs are unchanged.

For preparation leave every review field empty. Run Windows first, Linux
independently on the same SHA, then macOS only if wanted. Each command
queues its own pair of native amd64 and arm64 jobs.

```sh
gh workflow run hosted-distribution.yml --ref main -f version=v0.9.0 -f revision="$REVISION" -f phase=windows
gh workflow run hosted-distribution.yml --ref main -f version=v0.9.0 -f revision="$REVISION" -f phase=linux
# Optional, with a separate queue
gh workflow run hosted-distribution.yml --ref main -f version=v0.9.0 -f revision="$REVISION" -f phase=darwin
```

Each producer writes two native archives and `review.json` to a separate
unpublished transport draft. Compare the run summary with its downloaded
receipt. Review provenance, clean installation, SHA-256, notices, source
applicability, SBOM, security and any limitations. Linux alone produces the
source archive, four dual-architecture images and Helm chart. The Linux
review loads those exact files, scans eight runtimes and runs six package
cases in disposable Kind clusters. Only the validated `package-evidence.json`
summary goes back to the Linux draft. Raw data remains on the ephemeral
runner and expires with it. Never upload public Actions artifacts.

After human approval of the exact set, use `phase=publish-090` on the
same revision. Supply `windows_review` and `linux_review`, each in
`runID:reviewSHA256` format, plus `approved_evidence` with the Linux
summary SHA-256. Leave `darwin_review` empty to omit macOS even if queued,
failed or complete. Only include it for an explicitly approved complete
pair. A supplied, invalid macOS receipt stops publication.

The job rechecks each selected original run and reconstructs all approved
bytes before publishing sources, images, chart and the final release.
Expect two CLI ZIPs, one manifest and one checksum file per selected OS.
Confirm anonymous recovery, tag, Latest and the versioned documentation.
On partial writes or mismatches, stop and inventory the destinations.
Keep all failed drafts and runs. Do not rerun jobs, replace assets, publish
a transport draft or reuse an earlier packet. Cleanup needs separate review.

### Private package evidence for G2

For an independent recheck, use the two Linux `native-*.zip` files and `review.json` from the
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

The command reconstructs the packet, checks the Linux CLI receipts and
source copies against the joined images, derives the packaged CRDs and
scans all four images for both Linux architectures. Inspect the actual
reports under `security/`. Critical or fixable High findings block promotion
for both the controller and the runners. The source receipt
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

Use `verify` to reproduce a summary from the same private reports.
A new observation has its own hash. Keep independent rechecks separate
from the original Linux evidence and never replace that evidence. The publication job checks
the summary against reconstructed inputs. It cannot verify private
observations by itself or grant human approval.

### Operação da v0.9.0

Após a decisão de processo e a integração na main protegida, confira o SHA,
os destinos, os acessos de escrita e o custo. Use os comandos acima com os
campos de revisão vazios. Prepare `windows` e `linux` de forma independente
e deixe `darwin` por último, se desejado. Cada execução precisa entregar
amd64 e arm64. O Linux inclui fontes, imagens, chart e o resumo dos testes.

Confira os hashes dos rascunhos, os avisos, as licenças, as oito varreduras
e os seis casos de pacote. Somente após o aceite humano do conjunto exato,
use `publish-090` no mesmo SHA com `windows_review` e `linux_review` no
formato `ID:SHA256-do-review.json` e `approved_evidence` com o SHA-256 de
`package-evidence.json`. Deixe `darwin_review` vazio para publicar a base
sem aguardar o macOS. Inclua-o apenas com o par completo aprovado. Em caso
de falha, preserve as execuções e os rascunhos e revise a recuperação.
Nunca publique os rascunhos de transporte.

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
