# Independent runner packages — review proposal

This PR exercises three existing Docker targets with disposable native hosts.
No release trigger, distribution rights, environment, writer or registry change
is requested here. The existing Controller release cycle remains separate.

| GHCR package under iacstack | Proposed first immutable tag | Runtime |
| --- | --- | --- |
| iacstack-runner-ansible | runner-v0.1.0 | Python 3.12.16, Core 2.21.7, Runner 2.4.3 |
| iacstack-runner-terraform | runner-v0.1.0 | Terraform 1.17.3 |
| iacstack-runner-opentofu | runner-v0.1.0 | OpenTofu 1.13.13 |

Version each package independently. Start with Ansible if separately cleared.
Reserve `source-runner-v0.1.0` in each package for corresponding source.
No Git tag, GitHub Release, Helm chart, Controller image, standalone CLI or
moving alias. Never use the Controller's `vX.Y.Z` or `source-vX.Y.Z` namespace.
Require an authoritative availability and ownership check on both tags,
including package creation and visibility. Treat denied or uncertain reads
as blocking. Serialize authorized writers, enforce tag immutability and
refuse any differing existing digest. Use the verified multiarch index
digest in workloads. A compatible pull reference has the form
`ghcr.io/iacstack/iacstack-runner-ansible@sha256:<64 hex digits>`.

## Consumer boundaries

* Compare the stable v0.8.5 API, CRDs, command code, dependency files and
  internal sources. The single expected CLI catalog delta changes Terraform
  1.17.2 and OpenTofu 1.13.11 to 1.17.3 and 1.13.13. The image contains
  the CLI built from its own revision. Do not infer a plugin release.
* Validate the pinned v0.8.5 Bash workflow contracts and exercise standalone
  local plan/apply/no-change/destroy. Old generated kits enforce toolVersion.
  The generic workflow generator also needs python3 and kubectl. These
  minimal engine images cannot directly replace that full execution kit.
  Revalidate saved plans, scripts, engine pins and provider locks before use.
* The Ansible preview reads a pinned proposed Argo template and profile as
  data. Its image placeholder still needs replacement by the approved digest
  and a new contract check. The offline fixture uses an exact Git revision,
  nested project, local inventory, a local collection and a hashed Python wheel
  installed at runtime. It exercises Runner's API and CLI as UID 10001 with
  no network. Supply project-specific transports, credentials and requirements
  separately. No cluster execution, grant, live claim or remote host is tested.

## Review and adoption

Run the PR workflow on the standard public Ubuntu x64 and Arm64 hosts.
Each job runs `bash tests/runners/check.sh` with its selected target, native
CPU, ephemeral workspace and pinned reference checkouts. It inspects the exact
local image config, proof subjects, SBOM, provenance, package/source pairs,
copyright hashes, Go notices and engine or Python inventories. Trivy checks
the loaded image. No raw reports, source bundles or images are uploaded.
PR diagnostics and digests cannot authorize publication.

1. Review this separate process under G3. Confirm package ownership, rights,
   free self-hosted distribution scope, source retention, zero-cost private
   custody and guarded promotion before authorizing any writer. The historical
   Terraform review covers an older version and scope. Review the actual
   Business Source License and intended use again. Check OpenTofu MPL and
   dependencies, Ansible GPL terms and corresponding sources, native wheels,
   interpreter, pip, Go, Debian and all transitive notices independently.
2. G1 must identify each package, tag, selected source tree, inputs, build
   recipe, supported references and architectures. Recheck mutable build inputs.
   A protected producer must collect full reports and assemble each index
   from both verified native manifests of the same revision, run and attempt.
   Verify installed files against exact source archives, include build scripts
   and project sources, review all public content and retain the exact bytes.
3. Require separate G2 for the checked package and source digests. Publish
   and verify corresponding source first. Promote the same reviewed image
   bytes without rebuilding, verify anonymous pulls on both CPUs and compare
   child configs and proofs. Keep failures private for recovery. Stop if any
   prerequisite is unavailable. This PR implements preview checks only.

## Resumo

A versão pertence a cada pacote. A imagem Ansible pode ser avaliada primeiro.
Aprovações anteriores do Controller não autorizam distribuição independente.
A publicação continua bloqueada até revisão de direitos, processo e bytes.
