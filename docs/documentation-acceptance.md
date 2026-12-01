# First-time user acceptance

Record release, site revision, engine, commands and actual results. A green Hugo build is not a functional acceptance test.

| Scenario | Evidence | Status |
| --- | --- | --- |
| Product understanding | Go operator, CRD, API-first, responsibilities | Pending independent review |
| Helm clean install, both engines | Public artifacts pull; stack and ConfigMap verified | Pending |
| OPA, approval/rejection | AutoApply, RequireApproval, Deny, claim and target behavior | Pending |
| Custom alias and runner | New stack, custom image, CLI signals | Pending |
| Pipeline migration | Isolated state, no-change, controlled update, one writer | Pending |
| Workspace integrity | Saved plan, token and no apply on mismatch | Pending |
| Platform integration | GitOps/portal path and security boundaries | Pending independent review |
| Lifecycle | Drift, failure, destroy, upgrade, uninstall | Pending |
| EN/PT rendering | Links, diagrams, desktop/mobile navigation | Pending |

Development E2E complements but does not replace consumer tests against published artifacts.
