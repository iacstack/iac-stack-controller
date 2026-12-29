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
