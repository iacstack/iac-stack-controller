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
| hosted-distribution.yml | Proposed distribution | PR read-only checks, protected main dispatch after review | - |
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

## Hosted distribution review for v0.8.7

This proposal needs review before use. On a public repository the PR jobs
use standard GitHub-hosted workers and read permissions. They check native
CLI installation with disposable ZIPs and re-evaluate the original receipts.
No PR artifact is eligible for distribution.

1. Review the reconciliation job and compare the full delivery delta against
   `tools/delivery/087-delivery-paths.txt`. Run
   `python3 -B tools/delivery/reconcile.py` with read access to Actions.
   The fixed protected push 52619877286 attempt 1 remains **failed**.
   The separate decision compares each group with the aggregator inputs,
   checks archive and preview jobs and binds all 146 IDs and eight cleanups.
   It credits only that source tree. A missing log, rerun, changed protected
   head, changed workflow or differing receipt blocks reuse. No check is
   written or overridden. Required GitHub checks must independently pass.
2. Review and integrate the delivery stack through normal PRs. Record the
   merged candidate SHA/tree, successful same-tree PR CI run (productCI)
   and bilingual Document review. In a separate protected PR add only
   `licensing/release-scopes/v0.8.7.json`. Follow release-gate.py scope_check
   and distribution.py select. Bind sourceRun 52619877286, sourceAttempt 1,
   sourceDecisionSHA256 from the decision, four push integration jobs,
   six packaged cases, four image names, both Linux platforms and all six CLI
   platforms. The new scope supersedes the prior single-run G1. Record
   `"publicationOrder": ["linux", "windows", "darwin"]` exactly. The reviewed
   candidate must retain the prior scope byte for byte. The new scope is the
   only change in the subsequent protected PR. Record the explicit cloud exclusion. This requires review of
   the evidence reuse and delivery changes. A partial approval cannot dispatch.
3. Verify the controller-release environment is restricted to protected main.
   Check repository release immutability before authorizing Linux. Appending
   assets to an immutable release is unsupported. Keep all protections in place.
   Dispatch **Hosted Controller distribution** on main for v0.8.7, phase
   `linux`. This phase publishes the two Linux ZIPs, chart, source and four
   dual-architecture images after Linux G2. Include the phased availability
   and manifest filenames in the reviewed release notes.
   Each native disk retains its own bytes. Linux workers run package-specific
   acceptance including the v0.8.5 upgrade and rollback on AMD64. Only
   bounded receipt metadata and the review packet leave the workers before G2.
4. Within 90 minutes of packet creation, review the packet, payload evidence,
   security, notices, corresponding source and release notes. If satisfied,
   add only `licensing/artifact-reviews/v0.8.7-<packetSHA256>.json` through
   protected review. Include the exact packet under packet, the releaseNotes
   with tag and full candidate SHA, and all release-gate.py review_check
   fields. bundleIndexSHA256 here identifies the ordered transport hashes.
   If verification is incomplete, let the workers expire. A new dispatch
   needs fresh packet review. No approval or release record is supplied here.
   Each phase has its own run, first attempt, pair of native producers and
   separate G2. Never borrow an archive or receipt from another run.
5. After G2 all producers rehash. The source job verifies public anonymous
   access before binary export. Publication rechecks the assembled bundle,
   chart render, OCI indexes, both architectures, CLI downloads and Latest.
   A failure after a public write requires inspection of existing objects
   before recovery. Never overwrite a published version or reuse another run.

6. Once Linux is Latest and anonymously verified, dispatch `windows` on
   protected main. After that run succeeds dispatch `darwin`. Each adds
   exactly two native ZIPs and two distinct metadata files to the same
   release after its own review. No rebuild of Linux, registry write, tag
   change or removal of previous assets is part of these jobs. Every previous
   phase requires the original approved packet, successful run, same scope,
   same source and matching public assets. Do not change main between phases
   except for each required G2 record. A partial upload stops the next
   phase. Inspect it and seek reviewed recovery without overwriting files.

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
