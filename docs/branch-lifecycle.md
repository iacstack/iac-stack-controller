# Branch lifecycle and recovery

Proposed policy for review. No branch operation is authorized by this list.

- Keep main permanent and protected. Publish Hugo from website/ on main
  through the existing approved documentation workflow. No site branch is needed.
- Protect test/release-homologation **before** admission. This future
  permanent branch must survive auto-deletion. Require protected changes,
  no deletion or force pushes and one immutable SHA/tree at a time.
  Verify the rules and the effective checks with maintainers before use.
  Keep the existing protected test/alpha3-eks-homologation lab separate.
- Work in short-lived dev/* and docs/* branches. GitHub's enabled
  delete-after-merge setting handles eligible PR heads. Before merging,
  resolve stacked PRs and move durable references to retained commits or
  release digests. Recheck the ref after merge. Auto-deletion does not
  authorize cleanup of unrelated branches.
- Keep v0.8.0 at `478c17753f345c433a70c9d697fb281af1e3e4d7` and v0.8.5 at
  `3234ab12ce710f58af09a306e59cb2697152bfac`, their release records,
  digests, source and evidence. Preserve test/controller-086-kind while
  suspended. Branch cleanup never includes tags, releases, images or logs.

## Review snapshot, 2026-12-28

Compared 85 remote heads and 181 PR records against main
`658f2136561a7b5974690d771a7b8c04f843401a`. Hold the two protected bases,
the suspended candidate and both ends of open PRs #108, #140, #142, #154,
#177, #179, #180, #181 and #182. These account for 12 distinct heads.
The 53 other holds include docs-site and docs/rfc-005-mcp-core-freeze
(ancestors with no matching merged head) and 51 outside main's ancestry.
Squash, rebase or matching content alone cannot demonstrate safe removal.

The following **20 review candidates** meet all local history predicates.
Each head equals the recorded merged PR head and is reachable from main
and both retained release tags. None points directly at a tag, is protected,
or is an open PR endpoint. A full main-tree literal search found no branch
dependency. The container-images hits referred to the workflow filename.
The latest 100 sampled runs showed no active job on these names.
External references and retained evidence still require owner confirmation
for every row. **Zero deletions approved.**

| Branch | Recoverable commit | Merged PR | Reason | Recovery |
| --- | --- | --- | --- | --- |
| `ci/tiered-validation` | `e93ab0c48d28bb2f7a19d3345c28a95889fab27d` | #20 | Merged and retained | R1 |
| `codex/docs-site` | `f3733dc9287672c04da2475b6dd41f75d4e42300` | #3 | Merged and retained | R1 |
| `codex/import-standalone-controller` | `4f4c75350bcb941548a066c37ed827df4093eb3c` | #2 | Merged and retained | R1 |
| `community/project-foundation` | `a11c820cf2317b4dea833576e74dbcf498367dea` | #19 | Merged and retained | R1 |
| `container-images` | `7669469ba4508e004b6d8911bc6360662e243d42` | #10 | Merged and retained | R1 |
| `docs-native-quickstart` | `0cf95d8cd88e071f4861460d7d3f6086004e878e` | #6 | Merged and retained | R1 |
| `docs-operations-guide` | `1834375554d556a6a439ed5ae1c94d64949eec1b` | #8 | Merged and retained | R1 |
| `docs-product-overview` | `607a91b4f88c59822be263009eee797fd2de4bcb` | #7 | Merged and retained | R1 |
| `docs-site-identity` | `3e0208e1fc3325a6a471f968c2e575c9c510cd5f` | #4 | Merged and retained | R1 |
| `docs-workflow-guides` | `dfd651c506a3fcdecdf774773b943c629fb4226b` | #5 | Merged and retained | R1 |
| `docs/api-first-platform-adoption` | `01f256fdd544ffa203e1e187c9d0c5582e3a4aa8` | #14 | Merged and retained | R1 |
| `docs/getting-started-navigation` | `cdfc8aad8f68eb3338af46c6e1ef44dfdf2b0c5b` | #18 | Merged and retained | R1 |
| `docs/helm-first-release` | `c56a239e974b5f3ab7f5523ec070fa8f3957b119` | #13 | Merged and retained | R1 |
| `docs/product-branding` | `2ed64426a7474acd9e025e7c0bace57574382668` | #15 | Merged and retained | R1 |
| `fix/docs-navbar-brand` | `6204fac52490144f72e27fa9a8e6d288d14fb37c` | #16 | Merged and retained | R1 |
| `helm-chart` | `d8ba6df0fce3a6fa172c034a0155feab3fc26f58` | #11 | Merged and retained | R1 |
| `import-standalone-controller` | `e3cad2a429281bbf6197c99f0d3004bc89a1fd4c` | #9 | Merged and retained | R1 |
| `release/v0.1.0-alpha.2` | `8a2df232edc663ea531618873149e490dcbf29a3` | #21 | Merged and retained | R1 |
| `security-checks` | `0bd91c5d6aa341e8318e7b9ab8957c3e787d6ff6` | #12 | Merged and retained | R1 |
| `test/documentation-consumer-acceptance` | `411d48baa612f50d81c103d6e2eb3c4dd156ca8f` | #17 | Merged and retained | R1 |

## Before any separate cleanup decision

1. Take a fresh full mirror for read-only analysis and paginate all branches,
   PR heads and bases, tags, rules and Actions runs. Compare each exact ref
   via `git ls-remote --heads origin "refs/heads/$branch"` and each PR via
   GitHub. Verify the expected commit with `git cat-file -e "$sha^{commit}"`
   and `git merge-base --is-ancestor "$sha" "$ref"` for all three anchors.
   A changed head or new base invalidates the row.
2. Recheck [workflow callers, schedules and templates](delivery-workflows.md),
   dispatch inputs, pending approvals and active labs. Search the source,
   site links, package provenance and release records. Ask maintainers to
   validate external consumers, deployment settings, private runbooks,
   audit retention and any session evidence before sign-off. Do not assume
   PR history preserves logs. Keep every uncertain row.
3. Save the approved ref-to-SHA map and independently verified backup under
   existing retention rules. Rehearse R1 in an isolated clone. Require
   separate per-list authorization and atomic expected-head checks before
   any future cleanup. Stop on drift or missing permissions.
4. **R1** applies to each row. From the verified retained object, recreate
   the exact original branch name at its recorded SHA in a recovery clone
   with `git branch "$branch" "$sha"`. Verify with
   `git rev-parse "refs/heads/$branch"`. Restore a remote ref only with
   explicit approval, only if absent, using a create-only operation. Compare
   the remote SHA, protections and consumers again. Never overwrite a reused
   name. Restoring a ref cannot restore expired artifacts or logs.

## Operação em português

Mantenha main e a homologação permanente protegidas. Antes de ativar
test/release-homologation, valide a proteção contra remoção automática e
alteração forçada. Preserve o laboratório existente, a candidata suspensa
e as duas versões publicadas. O Hugo usa website/ na main. As branches
dev/* e docs/* são temporárias, com remoção automática após merge quando
elegíveis. A lista é para revisão. Confirme dependências externas, PRs,
evidências e recuperação R1 antes de pedir autorização separada.
