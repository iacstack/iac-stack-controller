# ADR 0043 — Beta by default on new installations

Accepted for local development of the v0.9.2 candidate. Release qualification pending.

For new installations this supersedes the storage and watch choices in [ADR 0030](0030-compatible-beta-api.md) and the alpha-only representation in [ADR 0034](0034-persisted-stack-composition.md). The published v0.9.1 artifacts retain their original behavior.

## Contract

The seven core resources and optional IaCStackComposition serve both versions. Only v1beta1 has storage enabled. Kubernetes discovery prefers beta by version priority. Alpha clients address the same object by its existing name and namespace. Both schemas, defaults, CEL rules, columns and status subresources match. Use a single beta watch per resource. Keep the shared Go models, admission policy, authorization, workflow identities and execution envelope unchanged.

Install the matching chart on a clean cluster. Its crds directory contains seven definitions. For Composition, explicitly install optional/iacstackcomposition.yaml from the same package before enabling the feature. Keep its admission and catalog requirements. Validate the preferred version at /apis/iacstack.io and check each installed CRD for a single stored version v1beta1. Do not deploy this candidate against a released image.

The matching CLI emits beta for new Stack examples, approvals and run requests. For Composition it requires the live capability v1beta1 on v0.9.2. It accepts alpha manifests there and uses alpha with v0.9.0 or v0.9.1 capabilities. Older platform clients with a strict Controller version allowlist need a compatible update. The Tekton approval gate and external engine APIs retain their own versions.

## Existing installations

Helm does not upgrade existing CRDs automatically. Inventory the live definitions, status.storedVersions, admission policies, clients and recovery options before any upgrade. Changing the storage flag affects future writes only. Older objects may remain encoded as alpha. Keep both versions served and retain the stored version history. Never delete and recreate CRDs or clear that history to force a downgrade. Migration and rollback qualification require a separate decision.
