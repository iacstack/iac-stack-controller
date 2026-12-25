# Native Kind regression

The suite records the clean checkout HEAD for each new observation. Start from a clean Linux checkout with Docker, Kind (CI uses 0.30.0), kubectl, Helm, Bash, OpenSSL, Python 3.11+, PyYAML, curl, Git and Go. Use LF endings. Only run in a disposable environment with disk and memory available. Use the official Kind workflow or select individual cases with the commands below. No cloud session, public image push or separate approval service is required.

```bash
python3 -B -m unittest discover -s tests/e2e -p 'test_*.py'
python3 -B tests/e2e/parity/suite.py inventory --execution-engine tekton
python3 -Bu tests/e2e/parity/suite.py regression --execution-engine argo --engine tofu
python3 -Bu tests/e2e/parity/suite.py regression --execution-engine tekton --engine terraform
python3 -Bu tests/e2e/parity/suite.py regression --execution-engine tekton --engine tofu --scenario governed --scenario impact
python3 -Bu tests/e2e/parity/suite.py benchmark --execution-engine argo --count 100 --in-flight 5 --waiting 30
python3 -Bu tests/e2e/parity/suite.py benchmark --execution-engine tekton --count 100 --in-flight 5 --waiting 30
```

The 21 shared entries of `run.SCENARIOS` plus 12 Tekton extensions and the final Helm retention assertion produce 34 named Tekton checks per profile. Ordinary Kind CI groups 18 cases into six jobs for each binary. The extra three registered cases are `managed-approval`, `s3-state` and `html-report`. A Helm retention assertion follows quickstart. The shared inventory dispatches Argo to the existing harness. Tekton installs upstream Pipelines v1.18.0 with a pinned manifest digest and checks the absence of Argo CRDs. It uses admitted Pipeline specs, native TaskRuns and CustomRuns, a real local Git fixture, the published quickstart module, OPA, a Kubernetes backend, and a separate local Moto service for the S3 case. The product checks identities and grants. Scripts in this directory instrument the disposable test runner only. The provider filesystem mirror is built before the timed runs.

| Case | Tekton observation |
| --- | --- |
| ondemand-governance | override, idempotency, denial, rejection, approval, no-change and unchanged declarative intent |
| s3-state | versioned Moto state, immutable pending version and new version after approval |
| html-report | optional sanitized HTML from actual plan, absent when disabled, isolated immutable test Secret |
| managed-approval | reviewer/reader RBAC and delivery through a single CustomRun |
| quickstart | real provider, target, Helm configuration upgrade and rollback, periodic repair |
| reconciliation-triggers | calendar, suspended and coalescing request paths |
| governed | OPA automatic, pending approval through a schedule edit, continuous NoChanges RunRequest back to Ready, contiguous explicit slot and timed drift, retained CLI history and denial |
| independent | target identity and successive intents under a distinct direct alias |
| approvals | supersession, stale decision, rejection |
| dependencies | ordered readiness and blocked execution |
| retries | bounded automatic attempts, explicit recovery |
| disappearance | lost native execution before and after claim |
| deletion | retention, explicit destroy, rejected teardown and fresh attempt |
| suspended-deletion | protected deletion snapshot despite spec change |
| concurrency | concurrent claims on distinct stacks and superseded edits |
| approved-stale | stop controller before claim, change API generation, reject old approval and replan |
| restart-active | same pending gate and claimed execution through rollout |
| changed-target | reject target-version mismatch before claim |
| partial-apply | real partial target mutation, uncertain outcome, blocked retry, inspected recovery |
| brownfield | adopt preexisting Kubernetes state with the same provider |
| multinamespace | same stack name with distinct namespaces, workflow UIDs, state and RBAC |

Additional named Tekton checks cover the Day2 retry, policy and approval negatives, cancellation, expiry, tamper, two CLI capture checks, a 12-stack sample, pinned manual and propagated read-only checks, real window edges and a scrape of both replicas. The calendar test needs a completed check and the driver includes `impact`. The pipeline can defer several observations before opening. No additional approval pod is expected. The optional PVC affinity assistant is a separate scheduling cost. The CLI reads the sanitized managed text. The named HTML transport and Argo Server TLS endpoint belong to Argo. Argo's unguarded legacy alias, v0.5.0 upgrade, packaged v0.4.0 migration and mixed-engine installation remain separate tests. This inventory does not certify release packaging or Day2 integrations beyond the observed native contracts.

### Regression evidence

The Tekton suite uses the candidate runner's own CLI under its standalone plugin name. The development binary reports `dev`. The local image tag belongs to one lab, while the admitted tasks use a verified image digest. The provider profile selects Terraform or OpenTofu for infrastructure cases. Day2 receipt checks exercise neither provider. To retest the lifecycle and historical reads, select `--scenario governed` on the affected binary. Repeating a selector does not rerun a case.

The public console contains only `START`, `ASSERT`, `PASS` and `FAIL` markers with case, execution engine, binary profile, child kind and check. Native assertions compare the CLI's owner-verified child UIDs against the original execution. An assertion identifies one observation. Count a case only after its own pass and require successful suite exit and cleanup. Cleanup checks both the Kind inventory and lab image tags. The legacy `terminal*.txt` files contain bounded assertions only. Keep the private output directory on the disposable runner. Its `private.log` contains the candidate revision, setup and diagnostic output.

## Five-stage baseline

1. Use the functional regression evidence and a direct two-stack smoke plus one reviewed Terraform warm-up, checking independent lineages. For Argo the small local TLS server uses a per-lab certificate. Artifact reads require a short-lived restricted reader token.
2. Admit alternating Terraform and OpenTofu stacks from two submitter threads. Limit unsettled requests to the same configured count across both aliases. No native apply retries. One Workflow, one first attempt, one claim binding, one apply Pod and one state lineage per successful stack are required. Verify actual output and Kubernetes target UID from the state. Use monotonic time for wall throughput. Time to observed Ready starts before submission. Queue is API creation to native start. Execution is native start to finish. Driver backlog is measured separately. Kubernetes timestamps can have one-second resolution. Percentiles use nearest rank. Count overlap using half-open intervals, with claim acceptance to observed closure as a conservative proxy for time in the mutation section. Samples of Running Pods include executor work.
3. Collect kubelet Summary API CPU in millicores and memory working set in MiB. Group controller replicas, workflow controller plus server, local artifact store, runners, optional assistant and node. Missing readings stay missing. Sample at least seven times five seconds apart for idle and wait, and approximately every ten seconds during the load. Retain completed objects between stages. Queue thirty managed gates in batches, require all pending without claims and no matching active runner Pods at both observation edges. Compare object counts before attributing memory changes to approval.
4. Restart the two controller replicas and Argo controller during a claimed attempt and a pending decision. Resume only the original UIDs. Terminate a post-claim Workflow before the provider call and inject a pre-claim runner error. Exercise the delegated path where eligibility is proven and the existing administrative path for an unbound pre-plan failure. A dedicated fault template adds a Terraform local barrier after an actual ConfigMap change. Interrupt exactly the owning provider under a live lock, check the uncertain closure and refusal of replay, inspect the persisted state, then reconcile a new revision. Never force-unlock.
5. Verify kubectl status, steps, logs, preview bytes, artifacts, decision and current Helm history. Install the reference rules and dashboard into temporary Prometheus, Grafana and Alertmanager instances with a local sink. Success requires both scrape targets, rule evaluation, dashboard import and query API responses. This checks API operability, not visual layout. The history is limited to live resources and local records. Report rendered YAML line counts and distinct templates, without assigning subjective maintenance scores.

Run Argo and Tekton serially using the same fixture, binary split, controller resources, admission cap, warm-up, sampling and interval definitions. Count PipelineRun/TaskRun/CustomRun UIDs, PVCs and affinity assistants separately. A new cluster is required per round. Do not compare results across different resource ceilings or simultaneous workloads.

`--output` selects a parent for unique diagnostics. Replay `python3 -B tests/e2e/parity/summarize.py PATH/benchmark` to validate collected evidence. Keep raw diagnostics, kubeconfigs, state and private previews off public artifacts. The driver deletes only the marked Kind cluster and its exact image tags. If interrupted outside the finally block, locate the unique marked directory under the selected output parent, use its absolute path as `D` and its basename as `LAB`, check the kubeconfig context and call `bash tests/e2e/parity/kind.sh down`.

### Supplemental runner measurements

When the kubelet misses short-lived Pods or reports zeros for all of them, record the blind spot. On a cgroup v2 Kind node using the systemd layout, optionally run `bash tests/e2e/parity/cgroup.sh` during the measured workload with the generated `LAB`, `D` and `KUBECONFIG=$D/kubeconfig`. Only the matching control-plane container is read. The script uses 120 iterations with one-second sleeps, joins Pod UIDs to this run's performance Pods and exports intervals with at least two readings. Use actual elapsed time for deltas of `usage_usec`. Report `memory.current` separately from kubelet working set. A sample of live cgroups does not give a peak for the entire run. Keep the interval and sampling overhead comparable in subsequent rounds.

The benchmark automatically takes a paired observation after operations. For a manually retained test cluster, run `python3 -Bu tests/e2e/parity/drain.py` before teardown. This issues real reject decisions for the remaining UID-matched test gates, verifies every closure and the original workload states, and records two windows with the same fleet. Run `summarize.py` afterwards. This diagnostic changes only the disposable test gates. Process CPU deltas and controller-runtime reconciliations are reported separately from kubelet samples.

`decisions.py` is a targeted follow-up after operations in the same exclusive, manually managed lab. It retains the original rendered templates, installs the corrected approval result step and exercises approval and refusal for each binary. A declined execution must have `status.execution.reason=ExecutionBlocked`, `status.result.reason=ApprovalRejected`, no claim, no apply Pod and no target. A new successful approval must have exactly one owned Apply and a matching claim. Do not count an untyped skip as approval rejection.

Tekton observations join PipelineRun UID and stack annotations, native child references, owned CustomRun UIDs and TaskRun pod identities. Validate the two ends of the pending interval. Count PVC affinity assistants separately. PVCs remain with completed PipelineRuns until cleanup. Do not interpret PVC requests as measured disk use. The local review Secret contains sanitized action JSON. Plan logs may be empty on success. Verify a non-empty runner error separately. A typed Reject result is checked at the owned CustomRun for Tekton and in the published result for Argo.

## Qualification probes

Run the additional probes on a manually retained, isolated lab, outside the performance window. Supply the same D, LAB, KUBECONFIG, PATH and CANDIDATE values that suite.py would set. Use a new lab for an upgrade. Set QUALIFY_UPGRADE=1 before kind.sh argo to install the pinned public v0.5.0 controller and chart, exercise real legacy backends and verify seven CRDs and rollback on *quiescent legacy objects only*. The test builds a local chart, does not qualify a packaged distribution and never deletes CRDs to downgrade. Its short-lived legacy runner alone has the old patch permission on two named fixture stacks. New aliases use the controller-owned claim. Remove the cluster with kind.sh down in a finally block.

The 0.6 qualification chart can come from a separate reviewed checkout via QUALIFY_CHART. The probe reads each file in the packaged crds directory individually. Helm 3.19 can concatenate the files without YAML document boundaries in `helm show crds`. Piping that output into kubectl may update just one resource. Require seven distinct names, the original four UIDs and a sole Helm spec owner, validate the complete stream with a server dry run, then apply it using Helm's Update field manager and compare the installed versions to the package. Do not force an ownership conflict or reuse this isolated ownership assumption in a GitOps installation. The probe verifies chart behavior against a local source build and cannot qualify published image digests.

After setup, run boundaries.py with --binary terraform or tofu and --execution-engine argo or tekton. Use distinct --prefix values starting with compose-edge. Allow about five minutes. The test crosses an actual cron edge in America/Sao_Paulo with overlapping allow and deny rules, a held runner on either side of claim, suspended monitoring, a retry using a short-lived scoped identity and explicit changes during denial. A missing edge is a failed timing precondition. Never change the system clock.

The Argo benchmark uses an empty-string default for its optional global execution-result on failure, consistent with the composable recipes. A missing file with a null global value violates the output contract. The controller must reject a retry of that invalid envelope. Do not manufacture a terminal result to make the failure eligible. For the pre-claim technical failure, require the original plan and authorization identity, a failed Pod, confirmed closure, no claim and no target change by the runner before submitting two concurrent requests.

Run review_integrity.py on the Argo-only test installation after benchmark setup and before teardown. The test uses two dedicated stacks. Only the lab administrator acting inside the local Moto deployment can alter the fixture object. A bit flip with the same byte count must invalidate both CLI preview and approval. Require the exact waiting UID, no decision or claim, then a typed rejection with no target. Do not run this probe on cloud storage.
