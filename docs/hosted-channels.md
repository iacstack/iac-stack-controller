# Hosted distribution channels (G3 proposal)

Status: offline rehearsal only. No active release workflow or authorization changes.
The [current release cycle](release-cycle.md) remains authoritative. Run
`python3 -B tests/release/test_hosted_channels.py -v` with Python 3.11+ and Helm.
The read-only PR check runs this command on standard GitHub-hosted Ubuntu x64 and
Arm64. Both jobs use synthetic data, package the repository chart, render the
packaged archive, and verify six synthetic CLI ZIPs, Krew URLs, four OCI indexes
and paired source. Neither job is an official producer or acceptance run.
No caches, artifact uploads, registry writes, secrets or PR-target execution.

## Decisions to review

* **Direct stable** is the intended path for v0.8.6. Select the stable version
  from an authenticated G1 record. Omit any predecessor packet. Record a
  stable-specific G2 over the verified bytes and checks. Source comes first,
  with anonymous verification before binaries. Keep Latest unchanged during
  staging. Only finalize stable after anonymous checks against the exact Git
  commit, source, four indexes, chart and all CLI assets. Then verify Latest.
* **Optional future preview**, e.g. v1.2.3-rc.1, requires its own scope,
  acceptance and distribution approval before any public transfer. Use
  prerelease=true and make_latest=false throughout. Verify the prior Latest
  is unchanged. Do not submit a preview to the stable Krew index.
* **Future promotion** requires the reviewed preview receipt and a separate
  stable receipt. Preserve both producer manifests, proofs, configs, layers
  and the four original index digests. Copy by digest within the same GHCR
  repositories. Do not rewrite embedded labels. Reuse requires the same
  product revision and tree and a reviewed policy to label immutable image
  content with the target base version from the outset. The preview channel
  is carried by the external tag, receipt, chart and GitHub prerelease.
  If embedded preview identity is required or a product input changes,
  stop promotion and qualify a new build under new scope.
* Chart version drops the leading v, appVersion retains the complete tag.
  Package separate preview and stable charts with Helm overrides from the same
  tree. Recheck the new chart layer, rendered images and install/upgrade tests.
  Reissue versioned corresponding source, CLI provenance, archives, Krew
  and checksums for stable and qualify all changed bytes. No implicit promotion
  of preview evidence or mutable aliases. Reject a missing probe, conflicting
  digest or moved Git tag. An identical existing destination may be skipped
  after verification. Serialize writers and enforce immutable destinations.

## Trust boundary and remaining integration

The planner consumes a frozen local bundle and models the outputs of the
trusted release gate. Its review and producer arguments are **simulations**.
A digest or a JSON boolean provides no authorization. Never accept these
objects from a PR or dispatch input. Production integration requires:

1. A protected main workflow, pinned toolchain, clean isolated native hosts
   and authenticated producer identities tied to repository, workflow SHA,
   scope, tree, run and attempt. Match each native manifest with its accepted
   index. Run the existing full qualification, source, legal, provenance,
   security and native acceptance checks on the exact payload. Keep raw
   reports private. Explicitly review nested public content for disclosure.
2. An approved private, durable, write-once transfer and recovery mechanism
   within zero incremental cost, with disk peaks and retention demonstrated.
   Independent hosted disks cannot provide it. An optional public preview
   cannot transport unapproved material. A public artifact, draft, tag or cache
   cannot substitute for private staging. No such mechanism is enabled here.
3. Authenticated projection of the existing G2 decision binding all checks,
   the selected channel, predecessor if applicable, and exact payload. Preserve
   source-first verification, immutable tag checks, anonymous per-platform
   pulls, and recovery from the retained bytes. The plan contains no publisher.
4. Separate G3 review of any integration or producer changes. The current
   squash equivalence policy does not admit these new executable paths.
   Keep this proposal separate from the frozen cycle. Re-establish scope
   under G1 for a changed tree or scope and verify qualification equivalence
   before reusing evidence. Never infer G2 from approval of this design.

## Resumo operacional

A v0.8.6 segue diretamente como estável. A prévia pública é opcional para
versões futuras. Cada distribuição precisa de revisão dos próprios bytes.
O ensaio não libera publicação. A integração depende de G3, custódia privada
aprovada sem custo adicional, G1 aplicável e G2 específico. Nenhum dado
privado deve ser enviado a um job de PR ou artefato público.
