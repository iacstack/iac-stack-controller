# Release qualification playbook

This playbook defines how a change becomes a qualified IaC Stack Controller release, from opening a branch to verifying the published version. The [release process](../RELEASE_PROCESS.md) remains the reference for packaging, registries and release publication. The product's AWS homologation lab is on **Amazon EKS** and is separate from the Platform Engineering POC. **The release qualification suite is on demand.** Commits and pushes to a release branch do not trigger this process. David or a maintainer selects a candidate SHA and manually starts the local smoke or dispatches the full qualification in GitHub Actions; Dot may run or dispatch it when explicitly requested. Do not add push, PR, schedule or label triggers for release qualification. Existing CI is separate; this document does not enable, disable or change any current workflow trigger.

```mermaid
flowchart TD
    A["Release branch and change scope"] --> B["Implement changes and extend regression coverage"]
    B --> C["Manual start: fast smoke on Kind"]
    C --> D["Full applicable Kind matrix"]
    D --> E["AWS EKS: cumulative scenarios on Terraform and OpenTofu"]
    E --> P["Package candidate once; record OCI digests"]
    P --> Q["Clean install and upgrade the candidate packages"]
    Q --> F{"Does this release require browser acceptance?"}
    F -->|Yes| G["Manual Argo acceptance"]
    F -->|No, record why| H["Review evidence and merge"]
    G --> H
    H --> I["Promote accepted digests and prepare draft"]
    I --> J["Verify the actual published artifacts"]
    J --> K["Maintainer publishes and verifies the release"]
```

## 1. Open the candidate and define the scope

Branch from the current `main`, for example `dev/v0.1.0-alpha.4`. Once ready, integrate the reviewed candidate into the fixed `test/release-homologation` branch and freeze its source tree. Use the [artifact promotion guide](release-artifact-promotion.md) for packaging and acceptance. Record the base release, intended version, changes, affected contracts and the behavior that must be preserved. Start the release evidence record with empty results. Commit and push changes as often as needed. When ready, record the exact candidate SHA. GitHub workflow dispatch selects a branch or tag, not a raw commit SHA: verify the run's actual head SHA against the candidate. If it differs, don't use the result for that candidate. Don't start an EKS session while work is still being committed.

Keep tests cumulative **by behavior**. Every release retains the previously required scenarios and adds regressions for changed or newly supported behavior. For a bug fix, add the smallest test that would have caught it. If a case is obsolete because behavior intentionally changed, record the reason and the replacement; do not silently remove it. Record where each case can run: Kind, EKS, or a manual browser. Don't count one case twice because it runs on two engines.

## 2. Get fast feedback and qualify locally

1. On explicit request, run the short Kind smoke **locally from the candidate checkout**: `python3 -u tests/e2e/run.py --engine tofu --scenario quickstart --timeout 420`. The [existing change-aware PR checks](ci-validation.md) are separate and do not count as starting release qualification. If the smoke fails, stop and fix before spending on EKS.
2. Use **IaCStack E2E em Kind → Run workflow** for the full applicable regression on **Terraform and OpenTofu**. The current button runs the full 12-job matrix; it does not offer a short-smoke choice. Check the actual run SHA and record results for the baseline and new behavior. The EKS workflow has its own separate smoke option.
3. After EKS qualification, [package the candidate once](release-artifact-promotion.md#1-build-the-candidate-once). Qualify a **clean installation** of the candidate chart and images on a new cluster. On a separate fixture, start from the last supported published version with a real stack/state, perform the upgrade and verify that stack, managed resource and state remain intact and a new change reconciles. A smoke rollback against the same chart is not evidence of a version-to-version upgrade. Record starting and target versions and engine results. Schedule install/upgrade at the end of acceptance if needed, but do not publish without them. EKS-specific migration checks are additional where applicable.

## 3. Run the AWS baseline on one disposable EKS lab

Manually dispatch `up`, `test`, and `down` against one protected session for the candidate SHA. Run the smoke when validating a fresh environment or investigating setup, then manually run the cumulative full suite for each engine. A timeout or failure does not authorize automatic retries. The **default is two separate runs** on the same EKS session: Terraform, confirm its cleanup, then OpenTofu, confirm its cleanup. Each gets its own 100-minute limit in the alpha.3 workflow. The combined `both` option is valid when timings demonstrate a safe margin for both motors and cleanup; it is not a bypass for separate results. Do not launch concurrent runs against the same lab; a future parallel mode would need isolated sessions and verified coordination.

The default-branch registration stub has no AWS permissions. Run the implementation from the explicitly authorized protected branch, using the agreed candidate SHA; do not broaden OIDC trust to make a dispatch work. The fixed branch is usable only once the exact Environment and IAM allowlists have been aligned. The [alpha.3 lab procedure](https://github.com/iacstack/iac-stack-controller/blob/61f27a2476ff4683ddfb900977d656a2c341c492/tests/eks/README.md) and [separate Terraform and OpenTofu results](https://github.com/iacstack/iac-stack-controller/blob/42377da033311388e5151a3691511bd3365e9445/tests/alpha3-validation.md#eks) are the reference until the harness is promoted and its protected workflow is verified for subsequent candidates.

| # | Baseline scenario | What it must prove |
|---|---|---|
| 1 | Direct apply | Changes apply without a manual or policy gate in the direct workflow. |
| 2 | AWS state | A real disposable AWS resource is created and removed; remote S3 state is verified. |
| 3 | Terminal journey | List stacks, steps and artifacts; read logs and named artifacts, including after the producing Pod is removed; review and approve the exact plan, including drift, without the Argo UI. |
| 4 | Manual approval | Review and approval gate the intended apply. |
| 5 | OPA | Policy permits and denies the expected inputs. |
| 6 | Checkov | The workflow takes both the passing and blocked routes as expected. |
| 7 | Combined pipeline | Multiple checks and authorization work together. |
| 8 | Approval guards | Wrong, rejected or expired approval does not authorize an apply. |
| 9 | Drift and isolation | External drift is detected and unrelated stacks remain isolated. |
| 10 | Interruption before apply | Stopping before apply does not mutate the target. |
| 11 | Pipeline adoption | An adapted reference workflow runs through the controller contract. |
| 12 | Superseded plan | Approval of a replaced plan cannot authorize the new plan. |
| 13 | Recovery during apply | Controlled interruption after partial progress preserves recoverability: verify state and lock, then recover with a fresh plan. This does not simulate abrupt node loss. |

Run teardown even if tests fail or are canceled; if a canceled job cannot clean up, use a separate approved `down` operation and confirm deletion. Preserve shared/manual resources and private evidence. A test table that passed with a canceled cleanup is not proof of a completed run. If browser acceptance needs that same AWS lab, keep it only for that session and tear it down immediately after.

### Future EKS cases: reconciliation triggers

**Planned only.** These cases extend a future approved EKS qualification. Do not run an EKS session for Kind-only candidate qualification. Record EKS as not run, not passed. Do not substitute this checklist for the Kind regression or the supported-version upgrade check.

Use the protected disposable lab and the exact candidate revision. Run Terraform and OpenTofu separately after confirming each previous run has cleaned up. Use synthetic drift on disposable resources, existing scoped AWS identities, and a delegated Kubernetes identity with no direct AWS mutation or approval privileges.

| Case | Procedure | Required evidence |
| --- | --- | --- |
| Named on-demand request | Seed two request slots and scope a real authenticated caller to one slot. Attempt the permitted request; deny writes to the second slot, another namespace/target, the stack spec and approvals. | Allowed request reaches only the intended stack. Rejected requests create no workflow and do not alter cloud resources. |
| Duplicate request and approval | Introduce a controlled change on the disposable AWS target. Trigger an on-demand run, wait for human approval, repeat the sequence while the run is active, and restart the controller. Verify no apply before approval. After a valid approval, verify external state and send a no-change request. | One attempt for the original request, recovery without replay or an approval bypass, one corrective apply, and a verified no-op afterward. |
| Calendar and non-UTC zone | Set calendar checks in `America/Sao_Paulo`, record the expected UTC equivalents of the selected slots, and verify the actual attempt. Hold one run pending approval through another slot. Separately suspend the stack, block a dependency, and take the controller offline across a full slot, then resume. | No overlapping attempt, no replay of a missed slot, no cloud mutation while suspended or blocked, and one new attempt at the next eligible slot. Existing interval stacks continue without help. |

Link the run, candidate SHA, per-engine timestamps, workflow and approval identifiers, sanitized cloud evidence, and final teardown verification. If a test fails, record the first failure and verify cleanup; do not automatically rerun an AWS apply or widen IAM.

## 4. Perform manual browser acceptance when applicable

Required when workflow graph, logs, HTML/JSON artifacts, review/approval, UI auth/RBAC, templates shown to the operator, or documented screen flows change. A maintainer may also require it for any high-risk release. Otherwise record **Not applicable** with a reason. Prefer Kind when the user journey is identical; use EKS for an AWS-specific access or artifact path. Test the actual candidate, not an older image installed by a POC.

Open the exact workflow in the browser. Inspect the graph and logs, open a real artifact and verify it belongs to the correct attempt. If the configured journey includes browser approval/rejection, use the intended identity, review the saved plan before approval and confirm the result; do not count CLI approval as browser approval. Use test data and omit tokens, state and sensitive logs from evidence. Record the environment, source SHA, steps and verdict.

## 5. Review, package and publish

- Review the PR, release notes and migration instructions. Link the SHA-bound results from Kind, EKS and browser acceptance, plus install/upgrade and cleanup. Don't merge or publish on a failed, missing or pending required gate.
- Merge via the normal protected flow. Record the exact source SHA on `main`. Reuse only evidence with the scope and revision the relevant gate supports. If code, charts, runners or test inputs changed since qualification, rerun affected scenarios; don't treat previous candidate runs as proof for new bytes. A documented docs-only delta is not equivalent to exact-SHA CI.
- Use [artifact promotion](release-artifact-promotion.md) for the new path: copy accepted OCI digests to GHCR without rebuilding, create a draft tied to the promotion run, and run consumer acceptance against the actual packages before clicking **Publish**. GHCR publication precedes the draft and may already be public. The legacy workflow used for v0.1.0 rebuilds; never describe it as exact-artifact promotion. Do not overwrite a published version to fix a defect.
- After publication, verify the release page, chart and image pulls, relevant docs and known limitations. Retain the evidence and link it from the release record.

## Evidence checklist

For each row, record scenario, engine, environment, source SHA, run/job link, duration and status: **Passed / Failed / Blocked / Not applicable** (with a reason). Mark any unfinished work as pending, not passed. Keep one release summary, e.g. `tests/releases/v0.1.0-alpha.4.md`. Record: clean install; supported upgrade; fast smoke; full Kind regression; cumulative EKS matrix; browser decision/result; AWS teardown; and final OCI/consumer checks.

## Other processes worth defining next

1. **Change intake and review:** request, acceptance criteria, scope, regression impact, and who approves a PR. Link to the release evidence rather than keeping duplicate status.
2. **Failure triage and lab recovery:** capture the failing stage and error, distinguish a product defect from a runner/IAM/lab failure, prefer a small repro before rerunning, and verify cleanup separately. Never add permissions or rerun apply automatically just because a job failed.
3. **Hotfix and rollback**, once the first two work: who freezes/publishes a new version, how to recover safely when CRDs or state are involved, and how to notify adopters. Automate repetitive evidence collection after the handoffs are clear, not before.
