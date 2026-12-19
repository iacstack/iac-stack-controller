# Packaged-candidate acceptance (isolated review branch)

Use this branch only after the final candidate SHA passed Kind and the separate EKS run/teardown evidence is reviewed. Run the protected release workflow on the homologation ref with `operation=package` to produce the unpublished bundle first. No build, publication, registry push, production credentials, or AWS work occurs in this acceptance workflow.

Manually dispatch the registered `.github/workflows/release-candidate.yml` on `test/packaged-kind-acceptance` (do not select main or homologation), with:

- `operation=accept`
- `version=v0.2.0` (must exactly match the frozen candidate's package)
- `candidate_sha`: exact tested source commit on the protected homologation branch
- `evidence_run_id`: successful package run ID, **not** the Kind source test run ID
- `accepted_manifest_sha256`: manifest SHA-256 printed by that successful package run

Require four actual success conclusions: clean install and upgrade for both Terraform and OpenTofu. The script verifies the package provenance, source commit/tree, manifest, and bundled layouts before loading them into disposable Kind. Upgrade starts with the publicly shipped v0.1.1 chart and images. It checks in-place CRDs/stack/resource/real state storage, the new request CRD and the scope of a request, and reads the fleet with the exact bundled CLI. Both upgrades also preserve an actual native Argo approval suspension from the unmodified published fixture and explicitly reject it on the same Workflow; this does not test a pending **managed** approval record across upgrade. Retain the package run, acceptance summaries, and separate EKS evidence for the independent release promotion decision.
