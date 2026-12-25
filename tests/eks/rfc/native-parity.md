# Native EKS regression plan

**Pending live qualification for both binaries.** This branch only stages the harness for product `17936e0a4640f6bfb7dc1c4e8081970966366a71`. The earlier six Day2 results for `tekton` do not qualify the new `tekton-native` infrastructure profile. No load benchmark is part of this profile.

The protected workflow continues to guard repository, actor, session, sandbox account, cluster endpoint, candidate tree and AWS environment. The staging branch cannot run the EKS job. Start on a fresh session with the two Tekton rounds. Never start Tekton-only after an Argo installation. After both native jobs have cleaned up their workloads and identities, run the Argo jobs on that same session. The Argo controller must not enable Tekton aliases. Record the remaining engine CRDs and do not claim this second phase as an Argo-only cluster. The default `full` job still exercises Argo. Use the existing preflight, provision, test, cleanup and evidence processes. The native test skips Argo bootstrap, requires its CRD to be absent and installs the pinned Tekton release in a fresh sandbox. The two binary runs can share the same dedicated native session sequentially, using distinct run namespaces, service accounts, image digests and state keys.

The existing `aws-state` case uses the explicit RFC 010 markers for plan,
approval and apply with both binaries. All other infrastructure recipes remain
literal. The admitted inline PipelineRun spec and the pending and completed
Apply receipts are compared after the existing destroy and lock checks.
The comparison uses snapshots already collected by this case, adds no API
calls and does not independently attest a caller or a live AWS principal.
These task names belong to this fixture only. Its S3 backend and private
workspace are separate from the Auto Mode PVC quickstart.

## Inventory

| Shared case | Native assertion | Boundary |
| --- | --- | --- |
| direct | actual Kubernetes provider, saved plan, claim, target, S3 state | no manual step |
| manual | managed decision over reviewed bytes | CustomRun instead of Suspend |
| opa | actual Rego review | one decision |
| checkov | pinned scanner | rejection on untrusted output |
| combined | scan, policy, rejected update, stable state | no extra approval controller |
| approval-guards | reader denial, wrong plan, missing CHG, rejection | expiry in separate CustomRun case |
| drift-and-isolation | two stacks, periodic repair, same target UID, second state unchanged | control-plane scheduling unchanged |
| aws-state | STS identity, scoped security group and governed teardown | no IMDS, no inbound rules |
| interruption | leader rollout, pending execution loss, blocked retry, new intent | delete exact PipelineRun |
| adoption | pipeline-owned tasks, bound runner identity, verified plan transfer | Argo template-specific sealing node N/A |
| terminal | CLI steps, logs, plan, artifacts, decision | preview Secret replaces Argo HTTPS path |
| supersession | terminal old execution, no old apply and stale approval | distinct native UIDs |
| apply-interruption | kill exact owned Pod during observed partial write and live lock, verify recovery | a stale lock fails the case |
| policy-gate | existing verified binary, allow, approve, reject, deny, invalid context and combined | no Policy Gate source changes |
| reconciliation-triggers | requester RBAC, tag drift, slot and no-op, São Paulo Cron | same scheduler |
| v050-ondemand | immutable per-request receipts, conflict, FIFO, restart, outsider and stale binding | infrastructure request, Day2 install/verify scripts are Argo-specific |
| v050-observability | real scrape of two replicas, rules, dashboard, local notification | no external routing |
| impact | real upstream output, pinned public revision, checker without SA token or AWS identity | read-only comparison, no cascading apply |
| window | deny mutation before real calendar edge, metrics, fresh gate, verify repair | periodic remediation only |

The remaining six cases are `customrun`, `decline`, `deny`, `expire`, `cancel` and `tamper`. They reuse the separate receipt-only ServiceAccount with no Pod Identity or idle approval container. Identity, retry, anti-replay and preview replacement checks remain distinct from provider evidence. The total is 25 cases per binary. The historical four-to-seven CRD upgrade is Argo-only because v0.5.0 had no Tekton binding. Do not turn this exclusion into a pass. Mixed installation remains a separate qualification.

The test image changes only the pinned lab copy of the runner. Each native TaskRun has an emptyDir. The producer conditionally writes the private binary plan to the session workspace under PipelineRun UID. The consumer reinitializes the pinned source and backend in a fresh Pod, reads that object and verifies the plan token before claiming. The text preview has its own digest and immutable Secret identity. The S3 key keeps the lab convention `planned.tgz` for cleanup, but contains the raw saved plan. Never publish workspace, Secret data, provider logs or kubeconfigs. Keep both pod identity and version cleanup within the existing session perimeter.

## Offline verification

Set `PARITY_CANDIDATE` to a clean checkout of the pinned product so the tests also construct every Pipeline profile and compile the test image hooks. Those two tests explicitly skip if the source is missing.

```bash
for file in tests/eks/*.sh tests/eks/policy-gate/*.sh; do bash -n "$file" || exit; done
for suite in tests/eks tests/eks/suite tests/eks/adoption tests/eks/iam; do
  python3 -B -m unittest discover -s "$suite" -p 'test_*.py' || exit
done
```

## Protected dispatch after the Kind gate

With authorization and review of the exact staging diff into the protected lab ref, use the following commands individually. Wait for each job and inspect its results before continuing. A failure after provisioning still requires teardown. Check stack deletion, inventory, versioned workspace cleanup and session costs. The existing 100-minute job limit remains in force. Stop and diagnose timeouts without replaying successful scenarios or changing credentials.

```bash
ref=test/alpha3-eks-homologation
: "${SESSION:?new sandbox session required}"
gh workflow run eks-homologation.yml --ref "$ref" -f operation=preflight -f session="$SESSION"
gh workflow run eks-homologation.yml --ref "$ref" -f operation=up -f session="$SESSION"
gh workflow run eks-homologation.yml --ref "$ref" -f operation=test -f session="$SESSION" -f suite=tekton-native -f engine=terraform
gh workflow run eks-homologation.yml --ref "$ref" -f operation=test -f session="$SESSION" -f suite=tekton-native -f engine=tofu
# Only after native cleanup. Run one job at a time, checking its conclusion and receipts.
for engine in terraform tofu; do
  for suite in full impact window; do
    echo "gh workflow run eks-homologation.yml --ref $ref -f operation=test -f session=$SESSION -f suite=$suite -f engine=$engine"
  done
done
gh workflow run eks-homologation.yml --ref "$ref" -f operation=down -f session="$SESSION" -f confirm_destroy="iacstack-e2e-$SESSION"
```

The loop prints the individual commands to review. Never dispatch them concurrently. The upgrade-only prerequisite of `suite=rfc` is zero IaCStack CRDs. After native installation, use separate impact and window selections. Keep the prior Argo EKS upgrade evidence separate from the new Kind upgrade. Never delete CRDs to make a lab look new. Existing evidence remains attributed to its actual product and harness commits. The new native job still needs image build, admission, runner identity, IAM prefix enforcement, real provider, task interruption, cleanup and cost verification.
