# Proposed standard delivery process

The [active cycle](release-cycle.md), [normal gate](release-normal.md) and
[ADR 0012](adr/0012-release-provenance-and-documentation.md) remain in force.
This parallel preview cannot write to GitHub, publish, dispatch infrastructure
or confer approval. No existing candidate is enrolled.

## Human operation and five handoffs

[Workflow inventory and migration checklist](delivery-workflows.md).
This is the proposed default after review. The source workflow activates only on its configured events. Production
packaging and publication remain subject to the existing gate.
The roles below are responsibilities. A person can perform every step
through the same commands, reviews and GitHub Actions controls, subject to
the existing separation of duties. Optional agent definitions and guidance
live solely in iacstack-maintainers. No agent identity, AI service, private
repository checkout or model decision is needed to run the comparison.

1. Record the problem, expected evidence, exclusions and reproduction in the
   issue. Design the change, select baseline and scope, obtain the applicable
   reviews and keep sensitive records private.
2. Open a dev/* PR using the repository template. Run check, dev and plan
   below. Inspect CI gate and scoped checks in Actions. On the comparison
   branch inspect the archives job and the final coverage record as well.
3. On an isolated disposable host freeze the diagnostic slot below, inspect
   schedule, then run the following from the same clean checkout. Reserve
   release mode for an authorized homologation branch. A human reads the
   failed IDs and cleanup state before choosing a retry.

```sh
python3 -B tools/delivery/cycle.py run-kind --slot "$SLOT" --inputs "$INPUTS"
python3 -B tools/delivery/cycle.py result --slot "$SLOT" --inputs "$INPUTS"
```

4. Use the existing reviewed Kind dispatch for authoritative evidence on
   the admitted revision under the active rules. Verify all profiles and
   cleanup. Leave EKS unselected unless separately authorized.
5. An authorized human follows [the active process](release-normal.md).
   In Actions the Controller release phases are stage, prepare-acceptance,
   scan-controller, packet and promote. Stop before staging without G1,
   approved infrastructure and the complete evidence required there.
   Promotion requires separate G2 on the exact packet digest. Never use
   these PR diagnostics as approval or enable a publisher for rehearsal.


| Owner | Input and action | Output and stop condition |
| --- | --- | --- |
| Qualification | Triage the maintainer request, user impact, affected contracts and distribution rights | Linked need, scope, reproduction and exclusions. Return ambiguous intent for decision. |
| Design | Map behavior, ADRs, risks, references, test plan, baseline and cloud need | Reviewed design and G1 scope. Record the exact revision at freeze. G3 separately reviews process changes. |
| Implementation | Work on dev/* with scoped unit, contract, security and smoke checks. Update scripts, examples and EN/PT-BR docs together. | Reviewed PR, clean immutable candidate and test inputs. Never give PR code release credentials. |
| Homologation | Admit one candidate on test/release-homologation. Run the complete Kind catalog and supplements. Record failures, scoped retests and cleanup. | Case ledger with product/harness identity, independent source proof and remaining gaps. Return product failures to dev. |
| Release | Prepare one private build per scope, recheck installed licenses and sources, security, docs and acceptance on those bytes | Sanitized packet for human G2. A separate trusted writer promotes the same bytes. Verify public reads, release state and bilingual docs. |

Keep one active admission record across jobs and runs. The local exclusive
freeze file models that record. Production needs protected compare-and-set
storage and one repository-wide queue without cancellation. Job concurrency
alone cannot enforce that invariant. Finish or explicitly abandon the slot
under review, preserve its evidence, and admit a new identity after changes.

## Workflow and script map

All workflow names below are under .github/workflows. Native scripts stay
in the repository. Existing inline logic remains active until parity review.

| Existing orchestration | Versioned entry points and inputs | Outputs / consumer |
| --- | --- | --- |
| validate.yml, documentation-check.yml, security.yml, image-build.yml | .github/ci/scope.py on changed paths, Go tests/vet/envtest, tests/contract, tests/acceptance/install_parity.py, native CLI/image checks, CodeQL, govulncheck and Trivy | CI gate, scoped checks and native previews. A PR smoke never fills the release ledger. |
| iacstack-kind-e2e.yml, kind-parity.yml | tests/e2e/run.py, parity/suite.py and qualification.py with driver, binary, cases and temporary diagnostics | Argo and Tekton cases, dependency assertions, setup/teardown and bounded results. export-kind-summary.py is a reporting adapter. |
| alpha-regression-dev.yml, managed-approval-dev.yml, kind-stress.yml, ansible-kind-lab.yml | Existing dev subsets, composable tests, tests/e2e/stress.py and the opt-in Ansible lab | Preserve distinct historical, stress, benchmark and lab profiles. They supplement the functional catalog when scoped. |
| eks-homologation.yml | Main only registers dispatch. Protected lab owns OIDC, reviewed manifest, suite and session. release-gate.py collect-eks validates job evidence | Explicitly scoped preflight, up, sequential test/retest, diagnose, down and independent absence check. Default NOT_RUN. No cloud invocation here. |
| release-process-validation.yml, release.yml | scope.py, release-cycle.py, release-gate.py, native-oci.py, release-bundle.sh, release-cli.py, release-source.py and scripts/verify-upstream-source-artifacts.py consume G1, frozen checkout, qualification, tools and private store | Producer record, native layouts, source pairs, inventories, checksums, manifest and immutable bundle index. |
| release.yml acceptance and packet | release-gate.py prepare-acceptance, scan-controller, packet, tests/release and tests/acceptance harnesses on exact staged bytes | Install, Quickstart, upgrade/rollback, cleanup, CLI, security and documentation evidence for G2. |
| release.yml, promote-reviewed.yml | reviewed-release.py, release-gate.py and verify-native-pulls.py with protected review and accepted digest | Authorized source first, then verified images, chart, CLI and release. Preserve existing tags. |
| documentation-acceptance.yml, documentation.yml | tests/acceptance scripts, website and reviewed examples | Acceptance and site delivery after release verification. |
| release-080.yml, release-085.yml, release-candidate.yml, container-images.yml, github-release.yml | Version-bound historical paths and their original evidence | Keep historical behavior isolated. Do not reuse their approvals, transport or version exceptions. |

The private maintainer interface needs an owner for scope and legal records,
trusted job and report lookup, protected lab/session inventory, storage ACLs,
retention, recovery, publication review and rollback instructions. This map
uses public contracts only. Private paths, permissions and runbooks are
unverified. Keep raw evidence and maintainer records outside public artifacts.

## Operator rehearsal

Run from a clean checkout with Python 3.12, PyYAML and Git. Local and PR
validation use the same command. Version numbers here are synthetic examples.

```sh
python3 -B tools/delivery/cycle.py check
python3 -B tools/delivery/cycle.py dev internal/controller/example.go
python3 -B tools/delivery/cycle.py plan --version v1.2.3 --previous v1.2.2
python3 -B tools/delivery/cycle.py plan --version v1.2.4-rc.1 --previous v1.2.3 --mode release
```

For an isolated rehearsal use a new private directory outside the checkout
and a reviewed input file containing fixture, toolchain, execution environment
and dependency identities. Never put credentials in it. The commands below
plan work without executing a cluster.

```sh
python3 -B tools/delivery/cycle.py freeze --slot "$SLOT" --inputs "$INPUTS" --version v1.2.3 --previous v1.2.2
python3 -B tools/delivery/cycle.py schedule --slot "$SLOT" --inputs "$INPUTS"
python3 -B tools/delivery/cycle.py schedule --slot "$SLOT" --inputs "$INPUTS" --case tekton/tofu/window
python3 -B tools/delivery/cycle.py schedule --slot "$SLOT" --inputs "$INPUTS" --retry failed
python3 -B tools/delivery/cycle.py coverage --slot "$SLOT" --inputs "$INPUTS"
```

Only the separate run-kind command executes the selected local scripts.
Use a disposable native Linux host with an empty Kind inventory and no
credentials. Explicit case IDs select affected cases. Keep dependencies and
rerun grouped supplements together. Diagnostics have their own namespace.
Coverage is advisory. Missing, failed, canceled or unclean attempts cannot
contribute a pass. A newer attempt supersedes earlier evidence. Recheck
the input file and Git state at each operation. The trusted gate must still
verify run/job/attempt, origin, immutable report digests, workflow and scope.
A local file cannot establish remote provenance.

## Result and concurrency policy

Use `result --slot "$SLOT" --inputs "$INPUTS"` as an unconditional finalizer
after each regression, including failed jobs. It returns a nonzero exit and
a bounded failure record on missing, canceled, skipped, interrupted, stale,
conflicting, failed or unclean evidence. Full local coverage requires every
expected ID. A targeted regression still fails the full verdict while gaps
remain. Optional unselected EKS stays NOT_RUN. Requested EKS blocks progress
pending independent proof. The separate always-run PR summary reports only
fixture checks, with both environments NOT_RUN. A hard cancellation can stop
even a finalizer. A missing verdict must block the protected collector.

GitHub [requires the dispatch file on the default branch](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow).
This workflow uses pull_request and protected homologation pushes. No publisher.
The current kind-parity group permits replacement of a pending run even
with cancel-in-progress disabled. Do not send diagnostics there during
homologation. Give each preview run and attempt a separate diagnostic group.
The source workflow serializes pushes in delivery-homologation. Retain
the existing publish-release group across versions for authorized writers.
After G3, coordinate migration of **all** entry points under a common protected
admission lock before enabling them. The [queue max option](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)
allows 100 pending jobs or runs. Reject overflow, confirm admission from the
protected record and require fresh checks before any write. Do not rely on
queue order. Local readers and writers take a nonblocking exclusive slot lock.
The preview never joins a lab session or invokes EKS test, cleanup or OIDC.
The session owner alone handles the existing lab lifecycle.

## Frozen package handoff

Use `build-plan --slot "$SLOT" --inputs "$INPUTS"` with the same CLI after
the selected diagnostics, or after complete local coverage on the designated
homologation branch for release mode. It records one non-executable request
and returns the same digest on retries. It seals the slot against more runs.
Native commands are a review plan. Existing release adapters still have
version-specific assumptions. No candidate is built by this command.

The prospective `inspect` and `recheck` operations require the same slot and
inputs plus `--stage` pointing to a private producer directory. Inspect rehashes
the existing regular-file inventory, paired source, chart layer, image indexes
and six CLI archives and seals the payload identity once. Recheck repeats this
against the same bytes, with `--reports` pointing to an external private directory.
Each planned acceptance ID maps to one JSON file with slashes replaced by
double underscores. Bind case, payloadSHA256, status and cleanupComplete,
plus previousVersion, identityPreserved and rollbackComplete for upgrades.
Hold until trusted run metadata, real job evidence and the active gate
independently establish authorization. These local projections have no privilege.

Use `--retry affected --case <id>` for intentionally scoped regression
replacement on unchanged inputs. A plain selector is diagnostic only.
Use an entirely separate slot for diagnostic packaging. Retain the checkout,
input file and receipts unchanged. For EKS, `plan --eks` only displays the
required stages. An explicitly requested session blocks the local release
path. The protected lab and real cleanup proof remain external.

For a future public RC, issue separate reviewed scope and G2 before any
public transfer. Stable can also proceed directly. Keep the RC off Latest.
Promotion without rebuilding images requires the same product identity,
verified immutable indexes and reviewed label policy. Version-specific
chart, CLI and source changes require new checks and stable G2. Never relabel
a different package under an existing digest or infer stable approval from RC.

## Migration and recovery

1. Compare the preview catalog and CLI outputs against existing native suites,
   including supplemental and historical checks. Resolve drift explicitly.
2. After G3, review admission, evidence storage and authenticated collector
   integration separately. Use standard public hosted workers for unprivileged
   tests. Stop release preparation until durable private custody, isolation,
   restoration and zero incremental cost are demonstrated.
3. Generalize version-specific producers and acceptance harnesses under review.
   Run parallel comparisons using approved private bytes. Never replace the
   current G1/G2 verification with a preview decision. Re-evaluate tree and scope
   before adopting a new cycle. Protect release writes separately from tests.
4. Stop the preview on mismatch and continue using the active workflows.
   Retain failed attempts. Retry transport only against identical accepted
   bytes. For a changed input, close the old candidate and obtain new review.
   Never roll back by rewriting a public tag or suppressing a failing check.

## Operação em português

O fluxo proposto ainda depende de revisão para entrar em operação.
As cinco responsabilidades podem ser exercidas por pessoas, mantendo as
autorizações e a separação de funções. As orientações dos agentes ficam
somente em iacstack-maintainers. Nenhuma etapa exige IA. Use o modelo
do PR, execute check, dev e plan e confira o CI gate. Para o ensaio
descartável use freeze, schedule, run-kind e result com os mesmos insumos.
Consulte a cobertura, a limpeza e os casos ausentes antes de repetir.
Siga os controles vigentes de homologação e release para decisões oficiais.

Qualificação registra a necessidade. Design define escopo e critérios.
Implementação entrega código, testes e documentação em duas línguas.
Homologação congela uma candidata, verifica toda a matriz Kind e registra
EKS como NOT_RUN quando não executado. Release submete os bytes aceitos
à revisão G2 e verifica a publicação autorizada. O ensaio não publica nem
habilita infraestrutura. A adoção depende da revisão G3.

## Disposable integration comparison / Comparação descartável

On the design PR and homologation events, eight separate GitHub-hosted
workers run the complete versioned Kind suites via the same run_group
adapter as local execution. The fixture job runs first. The
always-run coverage job checks exact group membership, checkout SHA/tree,
catalog, workflow, run and attempt, exit, cleanup and matrix result.
A rerun across attempts requires a fresh full matrix. Run cycle.py check
locally for negative controls. Only bounded receipts travel as job outputs.
Raw logs expire with the worker. Their fingerprints aid correlation only.
PR code controls this evidence, so no protected consumer can reuse it for
approval. Other branches skip integration and cannot claim complete coverage.

A comparação usa máquinas efêmeras do GitHub em PRs e na homologação.
O resumo exige a matriz inteira na mesma tentativa, com limpeza comprovada.
Os resultados do PR servem apenas para diagnóstico. EKS permanece NOT_RUN.

The archives job uses synthetic versions only. From a clean Linux x64
checkout with Go, Helm, PyYAML, PRODUCT_SHA set to HEAD's commit ID and
RUNNER_TEMP plus GitHub run, attempt, workflow SHA and repository metadata,
run `python3 -B tools/delivery/archives.py --version v99.0.0-rc.1 --previous v98.0.0`.
The normal plugin producer verifies six archives, notices and provenance.
The extracted Linux x64 CLI and packaged chart feed the offline Kind profiles
of the existing Quickstart checker. Its default six profiles stay unchanged.
No ZIP, chart or Krew manifest leaves the disposable filesystem. This does
not cover installation, upgrade or rollback of a signed final bundle.

O teste gera seis ZIPs e um chart temporários. Executa a CLI Linux x64
extraída e valida os perfis Kind offline de Argo e Tekton. Instalação,
upgrade e rollback dos bytes finais continuam pendentes de custódia aprovada.

## Protected source cutover

1. Review the exact source PR, workflow changes and evidence. Confirm
   both status contexts come from the GitHub Actions app (15368) and
   validate the [proposed rule](../tools/delivery/homologation-ruleset.json)
   with repository administrators. Target only test/release-homologation.
   Require strict up-to-date checks, linear history, PR review workflow,
   deletion and force-push prevention and no bypass actors. Bootstrap only
   from the verified main commit with the ruleset already in force. Creation
   cannot authorize qualification. Read back the effective rules and
   current head. Stop if protection or the app identity cannot be verified.
2. For dev/* PRs the router always adds Go, contract and smoke checks to
   the path-based selection. PRs targeting the homologation branch and
   those leaving it for main additionally run the full source comparison
   on the merge ref. The original design PR exercises the exact head.
   Require CI gate and coverage. Admit only one reviewed change at a time.
   Close or expressly abandon the current slot before advancing it.
3. A push to the protected branch uses the exact integrated SHA. Source
   verification checks protection, workflow identity and branch tip before
   and after testing. A displaced or incomplete run supplies no reusable
   result. Require a full fresh attempt if any group is lost. A reviewer
   can independently recheck an entire successful push from the matching
   clean checkout using the public API with the following command.

```sh
python3 -B tools/delivery/origin.py --run "$RUN_ID" --attempt "$ATTEMPT"
```

The output records the complete catalog and successful job identities.
Verify the reviewed harness and run summary before relying on the result.
API errors, missing checks and old attempts fail closed. Keep the reviewed
record under existing retention controls. Selective diagnostics remain
local. A passing source receipt cannot authorize publication or replace
the current mandatory release evidence. EKS is optional for source review.
The ordinary release gate still requires its approved EKS scope and cleanup.
The protected release process remains unchanged until migration of custody,
producer, exact-byte acceptance and approval controls is proved separately.

## Ativação da homologação

Confira os contextos CI gate e coverage e o aplicativo emissor antes de
aplicar a regra exclusiva da homologação. Crie a branch protegida a partir
da main conferida, sem exceção para usuários. A criação isolada não
qualifica uma candidata. Admita uma alteração por vez. Confirme os
resultados do SHA integrado com origin.py. Falta de prova, consulta
indisponível ou alteração da ponta bloqueiam o reaproveitamento. A
publicação continua subordinada às exigências atuais de G1 e G2.
