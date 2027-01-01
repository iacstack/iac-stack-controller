# Controller v0.9.1 operational status and adoption guide

## Findings before implementation

Audit base [Controller main](https://github.com/iacstack/iac-stack-controller/tree/96e4d22370b339740b5c2195d78f19ab561ab443). Scope comes from [section 3 of the roadmap](https://github.com/iacstack/iac-stack-controller/blob/864e34415890dbb8272bffc7fec618c52b241c69/docs/roadmap-v0.9.1-portfolio-cli.md#3-one-operational-status-vocabulary).

1. `AGE_SECONDS` in list measured a condition. Compact age measured the Stack. Neither measured execution duration. Request timestamps can survive a retry.
2. `Accepted` can mean a reserved request, a scheduled retry or a recorded decision. `Delivered` loses the vote itself. `AuthorizationRequested` and a claim describe the write protocol. A confirmed closure can accompany failure.
3. `AutoApply` is a policy recommendation. The ability to retry manually and a scheduled automatic attempt are separate observations. An old plan, revoked record or stale attempt cannot justify a review hint.
4. The parent looked for `Drifted` and `WaitingForApproval` on a child. The writer emits `DriftDetected` and `ExecutionWaiting`. The raw drift latch could outlive its evidence. Check receipts, stale generations, new attempts and suspension need their own tests.
5. Impact could copy an edge from an incomplete projection. The first publication is a baseline. Missing, expired and unchanged evidence have different meanings. A transitive possibility is weaker than a direct comparison.
6. Condition selection and retry metrics lacked consistent freshness checks. Examples of lost reason codes include `DecisionChanged`, `ReadOnlyDrift` and `OutputReferenceChanged`. The dashboard's display string differed from the emitted drift code.

## Crosswalk for the 40 original status fields

The left column is the v0.9.0 `statusFields` key and the support-oriented `status --legacy` spelling. `S` means Stack `.status`, `E` means `S.execution`, `V` means `S.summary` (also `.summary` in status JSON), and `J` means the root of CLI status JSON. `C` is the selected True condition at the current observed generation. The display column names the new primary reading or explains why the raw value is preserved. Detail consumers are `describe` and read-only inspectors in MCP and Backstage. All action/owner decisions use the precedence table below. A row with no action is context only.

| Old key | JSON path | Producer | Display or retained value | Validity and consumer rule |
|---|---|---|---|---|
| STACK | metadata.namespace, metadata.name / J.namespace, J.name | API | Stack, NAME | Use both and recheck UID after navigation |
| STATE | J.state / V.status | fleet selector / Controller | Fleet state / STATUS | Keep the lower-case filter separate from the operator status |
| EXECUTION | V.status | Controller | Status | Replaces a client-only phase interpretation |
| DRIFT | V.drift | Controller | DRIFT, Detected / In sync / Unknown | Active signal or verified bound observation only |
| REVIEW BINDING | E.reviewBinding.state, J.reviewState | review predicate | Review binding, Current / Invalid / Unknown | Recheck expiry and attempt before viewing a plan |
| WORKFLOW_REF | S.capabilities.alias | discovery | Workflow ref | Registered alias only, no run identity |
| ALIAS | S.capabilities.alias | discovery | Alias | Preserve legacy registration name |
| CLAIM_PROTOCOL | S.capabilities.claimProtocol | discovery | Claim protocol | Version string, no grant |
| READ_ONLY_CHECK | S.capabilities.check | discovery | Read only check | Supported true/false, missing unknown |
| CHECK | S.check.{name,phase,reason,closure} | check reconciler | Check request | Request phase and reason. Read closure separately |
| REASON | C.reason / J.reason, V.reason | controller | Reason | Machine code, never display raw condition message as instructions |
| DERIVED_REQUEST | J.request.state | slot reader | Reconcile request | Pending, Accepted, NotRequested, Suspended, WaitingForDependencies, WaitingForExecution, NotFound, Forbidden, Indeterminate. Accepted displays as Reserved in describe |
| REQUEST_UID | J.request.uid | API | Request UID | Match live slot UID |
| REQUEST_SEQUENCE | J.request.sequence | slot reader | Request sequence | Nonnegative slot cursor, zero means no request |
| WAITING_FOR | J.request.waitingFor.{sequence,namespace,name,uid} | slot reader | Blocking execution | Execution blocking this request, re-read if identity changes |
| LAST_ACCEPTED | S.lastReconcileRequest / J.lastReconcileRequest | reservation | Last reserved request | UID plus sequence, workflow and acceptedAt, no human decision |
| WORKFLOW | E.integration.namespace, E.workflow / J.workflow | adapter snapshot | Workflow | Namespace and native name, never match by name alone |
| WORKFLOW_UID | E.workflowUID | adapter | Workflow UID | Reject replacement, absent before acknowledgement |
| CLOSURE | E.closure / V.closure | terminal evidence | Closure | Active, Confirmed or Unknown. Inspect effect separately |
| RETRY_ELIGIBLE | E.retryEligible / V.retry | retry predicate | Manual retry eligibility / Retry | Boolean or absent. Scheduled has precedence over availability |
| RETRY_BLOCKED_REASON | E.retryBlockedReason | retry predicate | Retry blocked reason | Preserve finite refusal code. EvidenceUnavailable means unknown |
| ENGINE | E.integration.engine / J.execution.engine | binding | Engine | argo or tekton, missing is unknown except the original Argo snapshot |
| ORIGIN | E.origin | scheduler | Origin | Original trigger retained across retries |
| WINDOW_POLICY | E.windowPolicy | scheduler | Window policy | Configured policy identifier, not a write permit |
| NEXT_WINDOW_UTC | E.nextAllowedWindow | scheduler | Next window UTC | RFC3339 during window wait, check again when reached |
| EXECUTION_SEQUENCE | E.sequence | scheduler | Execution sequence | Positive per-Stack cursor, bind to Stack UID |
| ATTEMPT | E.attempt | scheduler | Attempt | Retry ordinal, zero is meaningful |
| EXECUTION_PHASE | E.phase / V.phase | Argo or Tekton adapter | Execution phase | Pending, Running, Waiting, AuthorizationRequested, Applying, Succeeded, Failed, Blocked, Cancelled. Missing is unknown |
| TRIGGER | E.trigger | scheduler | Trigger | GitOps, OnDemand, RunRequest, DependencyReady, DriftCheck, Retry or ManualRetry |
| RUN_REQUEST | E.runRequest.name / J.execution.runRequest | reservation | Run request | Individual request name within namespace, distinct from slot |
| RUN_REQUEST_UID | E.runRequest.uid | reservation | Run request UID | Preserve original receipt through retries |
| APPROVAL | E.approvalState / V.approval | approval reconciler | Gate state / Human decision | Accepted or Delivered alone cannot establish Approved |
| FAILED_STEP | E.failedStep | adapter | Failed step | Bound workflow only. Keep step identity |
| FAILED_NODE_ID | E.failedNodeID | adapter | Failed node ID | Require matching Argo node or recorded Tekton child |
| EXIT_CODE | E.exitCode | adapter | Exit code | Optional numeric exit result, never infer from missing |
| FAILURE_SUMMARY | J.execution.failedStep, J.execution.exitCode | CLI | Failure summary | Derive locally from safe fields, never copy logs |
| NEXT_ACTION | V.nextAction, V.owner | Controller | NEXT ACTION / Owner | Replaces inferred commands. A suggestion cannot authorize any operation |
| EXECUTION_POLICY | S.result.details.policyDecision / V.policy | bound diagnostic | Policy | AutoApply → Allowed, RequireApproval → Review required, Deny → Denied. No effect implied |
| POLICY_REASON | S.result.reason / J.execution.policy.reason | policy diagnostic | Policy reason | Valid code only when policyWorkflowUID matches |
| POLICY_REPORT | S.result.details.policyReportRef / J.execution.policy.reportRef | policy diagnostic | Policy report | Valid name only, check access separately |

## Additional producer and consumer paths

| Source and JSON path | Before → proposed interpretation and label | Validity, precedence and consumer |
|---|---|---|
| API metadata.creationTimestamp, C.lastTransitionTime / J.conditionSince, J.conditionAgeSeconds | AGE → Stack age, AGE_SECONDS → condition age | Ignore missing and future times. Never reset Stack age on retry |
| E.scheduledAt, E.finishedAt, E.observationEndedAt | Execution duration, observation stopped | Use scheduled to finished only on confirmed closure. A stopped observer cannot supply finish time |
| J.observedAt, S.lastCheckTime, S.lastSuccessTime, S.lastDriftTime, S.lastScheduledCheckTime | Read time, last completed check, success, drift event, scheduled check | RFC3339 instants. Old success is historical, not current health |
| S.observedGeneration, C.observedGeneration, J.conditionCurrent | Evidence current / stale | Require current Stack UID, generation, revision and intent. Keep historical codes only as evidence |
| E.approval, E.reviewBinding, E.acceptedApproval | Pending, Accepted, Delivered, Expired, Closed, InvalidDecision, DecisionChanged → human decision and delivery | Validate stack, intent, sequence, native UID, node, plan, receipt and review digest. Re-read for plan hints |
| E.approvalDeliveredAt, E.approvalWaitStartedAt | Delivery time, review wait start | Match the exact gate and its deadline. Pending delivery is not another review |
| E.authorization, E.grant, S.claim | Technical authorization | Expose state only. Never serialize a token, grant payload or approval inputs to a view |
| E.result, E.reason, E.closure, E.invalidContract | Effect, reason and closure | Verified, NoChanges and Destroyed require confirmed matching success. Uncertain writes require operator verification |
| E.nextRetryAt, E.retryRequest, E.retryEligible | RetryScheduled → Scheduled, manual availability separate | Preserve retry UID and clock. Controller waits for the scheduled attempt |
| S.driftPending, E.drift, S.driftObservation.{source,state,stackUID,evidenceUID,observedGeneration,reason,lastObservedAt,firstDetectedAt,continuity} | Outstanding → Detected, InSync → In sync | A latch or False historical condition cannot prove convergence. Check source, target, latest attempt and clock |
| S.check.{uid,baseWorkflowUID,eventID,resolutionHash,workflowUID,phase,reason,finishedAt,closure} | Check observation | Reserved interrupts coverage. Require current receipt and resolution, confirmed Succeeded, ChangesDetected or NoChanges |
| S.executionDataPublication.state, S.outputPublication.state, S.outputContractV2.{freshness,comparison,sequence,eventDigest} | Execution data, public outputs, comparison | Collected applies to execution only. Fresh, Stale, Unavailable and Baseline are distinct. Never display output values here |
| S.dependencyImpactV2.items[].{assessment,changedKeys,reason,checkState,checkRef,sourceUID,sourceSequence,targetUID,targetGeneration,eventDigest,observedAt} | Direct impact vs check state | Affected, TypeChanged, Unchanged, NotSubscribed, Baseline, UnsupportedProfile, Stale or Unknown. Check phase is independent. Never infer applied changes |
| impact JSON .depth, .cycle, .partial, .binding, .assessment | Graph exposure → Possible | Transitive and unfiltered edges show reachability. Validate current identities before direct V2 comparison |
| J.requestReadStatus, J.request.state | Found, NotFound, Forbidden, Error | Access failure is not an empty queue. Re-read both resources before asserting a blocker |
| RunRequest .status.{phase,reason,closure}, request JSON .controllerObserved, .submission | Request phase, closure and submission | Created / Existing acknowledge the write. Pending can be unobserved. Accepted reserves work. Rejected can mean invalid input. NotStarted excludes a run |
| RunRequest .status.{stackRef,workflow,sequence,attempt,acceptedAt,startedAt,finishedAt,baseIntentHash,overridesHash,intentHash} | Request identity and times | Keep identifiers, hashes and times unchanged. Ignore stale generations, never echo overrides |
| CheckRequest .status.{phase,reason,closure} and RetryRequest .status.{phase,reason,acceptedAt,sequence,attempt,finishedAt} | Check request / Retry request | Submitted is a client receipt. Accepted means reserved. Read to terminal, monitor closure separately |
| history .items[].{nativeState,uid,sequence,operation,runRequest} | Native state | Retained Argo Workflow or Tekton PipelineRun only. Empty history says nothing about deleted attempts |
| Composition .status.{phase,reason,counts,nextAction,conditions,observedGeneration,template,renderDigest} | Drifted → DriftDetected | Show highest-priority phase, reason, actor and childID. A stale digest or UID prevents Ready |
| Composition .status.children[].{id,uid,generation,observedGeneration,sequence,phase,reason,observedAt} | Child state and transition | A fresh child may be healthy alongside a blocked sibling. Preserve individual rows and count once each |
| `iacstack_condition`, `iacstack_stack_state`, `iacstack_execution_phase` | Condition, fleet state, engine phase | Preserve bounded machine codes and filters. Unknown covers new or malformed codes |
| `iacstack_drift_pending`, `iacstack_drift_observation_state`, `iacstack_observed_generation_current` | Raw latch, current evidence, generation | Use current evidence for display. An absent series cannot mean healthy |
| `iacstack_policy_decision`, `iacstack_retry_eligible`, `iacstack_run_requests`, `iacstack_check_requests` | Policy permission, manual retry, retained requests | Fixed label sets. No arbitrary messages, names of requests, IDs, hashes or tokens in new labels |

The original wire fields remain evidence for the reconciler and existing clients. The display contract changes in this release. See [the Stack writer](../internal/controller/reconciler.go), [approval writer](../internal/controller/approval.go), [review predicate](../internal/execution/review.go), [Argo](../internal/execution/argo/), [Tekton](../internal/execution/tekton/), [CLI](../internal/cli/), [CRDs](../config/crd/) and [metrics](../internal/observability/).

## Adoption contract for IaC Stack MCP and Backstage 0.5.1

[Controller and CLI v0.9.1](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.1) implement the Stack projection, CLI read paths, CRD columns, Composition classification and metrics described here. [Main CI](https://github.com/iacstack/iac-stack-controller/actions/runs/53051587110) and the [focused Kind test](https://github.com/iacstack/iac-stack-controller/actions/runs/53049748126/job/164268938294) passed. The MCP and Backstage examples specify expected behavior, not proof of either client’s compatibility.

### Read order and validity

1. Read the authorized object in its namespace. Pin the UID and generation. Verify the selected True condition and `S.observedGeneration` against `metadata.generation`. Do not use list position, object name alone, a False historical condition or `resourceVersion` as a timestamp.
2. Require `V.version = v1`, the same `V.stackUID` and `V.observedGeneration`. When present, `V.sequence` and `V.workflowUID` must match `E`. Require the same revision annotation, operation, deletion state, frozen intent and native attempt. A schedule-only edit can keep a validated attempt under the existing generation rule. Use the [reference reader](../internal/summary/summary.go). If a consumer cannot validate a binding, suppress action links and mark the observation unknown. Never forward the raw Stack to another user or a model.
3. `V.evidence` means Current, Stale or Unknown for this snapshot. Invalid or missing fields can still make one dimension Unknown. A missing `summary` on an older Controller, during rollout or after size reduction gives no operational verdict. Keep the raw observation separately with its source and timestamp. Do not reconstruct authorization, success or live review eligibility. Display `—` only for explicit None or NotApplicable. Use Unknown for missing applicable evidence. A disconnected client must flag cached data as historical.
4. When a gate expires, re-read. Never offer approval based on cached Pending. Read the authorized review bytes, verify their digest and verify that the attempt, node, plan and required fields still match the live gate. Keep existing RBAC, approval record validation, grant, claim and effect checks. A user with access to summary has no additional privileges.
5. `J.observedAt` is the client read time. `metadata.creationTimestamp` starts Stack AGE. `C.lastTransitionTime` starts condition age. `E.scheduledAt` through confirmed `E.finishedAt` measures execution duration. `E.observationEndedAt` ends observation without promising closure. `S.driftObservation.lastObservedAt` is the last evidence time and `firstDetectedAt` describes an episode. Never use a request timestamp to estimate execution age. Report UTC, reject invalid or future times, and expire observations at the next interval or scheduled cron occurrence. A cron slot or a missed observation is not evidence of convergence.

### Precedence and responsibility

Use the returned `V.status`, `V.nextAction` and `V.owner` as a unit. This is the decision order for current evidence. A lower-priority fact can remain visible in a separate field.

| First matching evidence | STATUS | NEXT ACTION | Owner |
|---|---|---|---|
| Missing or ambiguous observation | Unknown | Verify outcome if published, otherwise Unknown | Unknown |
| OutcomeUncertain or lost execution after a claim | Blocked | Verify outcome | Operator |
| RetryScheduled on a bound unclaimed attempt | Queued | Wait | Controller |
| Confirmed cancellation or failed attempt | Cancelled or Failed | View logs | Operator |
| DependencyBlocked, DependencyCycle or OutputReferenceChanged | Waiting for dependencies | Check dependency | Operator |
| Other ReconcileBlocked | Blocked | Verify outcome | Operator |
| Suspension | Suspended | None | Operator |
| WaitingForDriftRemediationWindow | Waiting for window | Wait | Controller |
| Idle or monitoring disabled | Idle | None | None |
| Scheduling, submission or pending execution | Queued | Wait | Controller |
| InvalidDecision or DecisionChanged | Blocked | Verify outcome | Operator |
| Live pending gate with matching review | Awaiting approval | Review plan | Reviewer |
| Confirmed verified destruction | Destroyed | None | None |
| Ready base plus detected change from a current Check | Blocked | Verify outcome | Operator |
| Ready base with confirmed Verified or NoChanges | Ready | None | None |
| Active AuthorizationRequested | Awaiting authorization | Wait | Controller |
| Active Applying | Applying | Wait | Workflow |
| Other active observed work | Running | Wait | Workflow |

Missing proof for one of these conclusions gives Unknown. A blocking condition wins over drift. A pending human review wins over the drift badge. Preserve both dimensions. For an individual run, keep its effect separate from the base of the Stack.

### Published dimensions

All paths below are under `.status.summary` on Stack and `.summary` in current-status JSON. All dimensions allow Unknown unless the field is explicitly optional. These are sanitized, read-only strings except the two integer cursors. Preserve wire tokens exactly in MCP. Translate labels only in the UI.

| Field and label | Old evidence → emitted values | Binding, expiry and consumer behavior |
|---|---|---|
| version, stackUID, observedGeneration, sequence, workflowUID | New v1 envelope, opaque UIDs, integer generation and sequence | Controller copies existing identities. Absent before a valid observation or attempt. Do not use them as labels in metrics |
| evidence, status, owner, nextAction | New interpretation of C and E → see tables above | Snapshot validity precedes display. No implied write scopes |
| reason · Reason | C.reason with invalid or replaced decision detail → [bounded codes](../internal/summary/summary.go), including DriftDetected for a current positive Check over Ready | Keep raw diagnostic code separate. Unknown for new or malformed labels. Never parse free text |
| phase · Execution phase | E.phase → phase vocabulary above | Describes the adapter observation only |
| approval · Human decision | E.approvalState + E.acceptedApproval.decision → Pending, Approved, Rejected, Expired, Closed, Invalid, Decision changed, NotApplicable | Accepted Approve / Reject needs matching record UID and name, Stack, workflow, intent, plan, node and review digest. A delivered gate by itself proves no vote |
| review · Review | E.reviewBinding.state → Current, Closed, Invalid, NotApplicable | Current requires ReviewAvailable. Invalid, missing, expired or already accepted gates yield no review action |
| delivery · Decision delivery | Accepted → Pending, Delivered with time → Confirmed, Closed, Expired, NotApplicable | A matching time must precede the gate deadline. A vote may outlive delivery eligibility |
| authorization · Write authorization | E.phase, E.grant, S.claim → NotRequested, Requested, Claimed | A managed claim must match workflow, attempt, grant, UID and acceptance before expiry. Historical receipt only. Never disclose the authorization value |
| closure · Closure | E.closure → Active, Confirmed, Unknown | Require a valid finish and no observation gap for Confirmed. NotStarted belongs to requests |
| effect · Effect | Verified, NoChanges, Destroyed, Uncertain | Trust confirmed result evidence only. A failed run with confirmed closure can have unknown effect. Verify uncertain writes at the target |
| drift · DRIFT, optional driftCondition · Drift condition | active drift or compatible confirmed observation → Detected + DriftDetected, InSync, Unknown | CLI renders InSync as In sync. Positive Check requires matching receipt, base, resolution, finish and generation. Reserved Check interrupts coverage. A latch does not establish recovery |
| retry · Retry | E.retryEligible and C.reason → Available, Unavailable, Scheduled | Available requires a bound confirmed technical failure, no claim and no blocker. Scheduled is Controller work. Unknown includes EvidenceUnavailable |
| policy · Policy | S.result.details.policyDecision → Allowed, Review required, Denied | AutoApply, RequireApproval, Deny respectively. Require matching policyWorkflowUID. None of these establishes a completed apply |
| executionData · Execution data | S.executionDataPublication.state → Collected, Stale, Unavailable | Scope to publication UID, sequence, intent and native UID. Missing is Unknown |
| outputs · Public outputs | S.outputPublication.state or S.outputContractV2.freshness → Fresh, Stale, Unavailable | Prefer v2 and check producer, workflow, sequence, intent and revision. Omit values, even when fresh |
| comparison · Output comparison | S.outputContractV2.comparison → Baseline, Changed, Unchanged | Baseline has no prior comparison. TypeChanged belongs to per-key or edge evidence. Never infer impact from an omitted event |

For Composition, read `.status.children[]` and `.status.counts` in the same snapshot. Validate the template digest and version, parent generation, child identity and observed generation. The CLI returns `.items[]`, `.phase`, `.counts`, `.partial` and `.nextAction.{actor,code,childID}`. Ignore action and counts from a partial read. For normal aggregation the first matching phase wins in this order, starting with Blocked, Failed, Suspended, Partial, WaitingForRequest, WaitingForApproval, DriftDetected, Progressing and Ready. Within a priority the first child in plan order supplies the action. A blocked sibling does not erase a drift count. The reviewer handles WaitingForApproval. The operator handles a blocked, failed, suspended, request-only or drifting child. The Controller owns remaining progression. Teardown and deletion have their own lifecycle. Preserve Reserved, Staged, Teardown and Destroyed.

For `requests`, read `.phase` together with `.submission`, `.controllerObserved` and `.closure`. The RunRequest phases are Pending, WaitingForDependencies, WaitingForExecution, Accepted, Running, Succeeded, Failed, Blocked, Rejected, Cancelled and Expired. The slot's Accepted is displayed as Reserved in detail. `check` returns `.receipt.{uid,eventID,phase,reason,closure,workflowUID,finishedAt}`. Submitted is a CLI acknowledgement, Reserved is the Stack reservation, Waiting, Accepted and Running are progress, Succeeded, Failed, Blocked and Rejected are outcomes. `retry` returns `.phase` and `.failure`. Read the corresponding request by UID for Accepted, Running or terminal result. The controller can retry an existing request. Preserve its UID and inspect the new attempt. A request rejection never implies a rejected plan.

For `impact --outputs` use `.items[].assessment` independently of `.items[].checkState`. Recheck both UIDs, target generation, source sequence, revision and event digest. Missing, ambiguous or partial direct comparisons are Unknown. Affected, TypeChanged and Unchanged describe a comparison only. Possible is transitive reachability. A cycle or partial graph requires operator inspection. Never enqueue a Check or apply from an impact row.

### Sanitized cross-consumer fixtures

Rows are independent excerpts after binding checks. Inputs are relative to V unless a request, edge, child or parent is named. They omit identities for readability and cannot be submitted to Kubernetes. CLI cells show the relevant columns or detail fields. MCP snippets are proposed read-only response fragments. Backstage cells give localized text, semantic state and next step. All omitted actions are disabled.

| Case | Sanitized JSON | CLI cells or fields | MCP response | Backstage text · state · action |
|---|---|---|---|---|
| Review | `{"approval":"Pending","review":"Current","nextAction":"Review plan"}` | Awaiting approval · Pending · Review plan | `{"review":"Current","owner":"Reviewer","nextAction":"Review plan"}` | Aguardando aprovação · atenção · revisar plano |
| Vote | `{"approval":"Approved","delivery":"Pending"}` | Approved · Decision delivery Pending | `{"approval":"Approved","delivery":"Pending"}` | Aprovado, entrega pendente · informação · aguardar |
| Refusal | `{"approval":"Rejected","delivery":"Confirmed"}` | Rejected · Decision delivery Confirmed | `{"approval":"Rejected","delivery":"Confirmed"}` | Recusado e entregue · atenção · consultar motivo |
| Expiry | `{"approval":"Expired"}` | Expired | `{"approval":"Expired","actions":[]}` | Prazo encerrado · atenção · nenhuma |
| Replaced | `{"approval":"Decision changed","reason":"DecisionChanged"}` | Decision changed · Verify outcome | `{"approval":"Decision changed","actions":[]}` | Decisão alterada · bloqueado · conferir registro |
| Write | `{"authorization":"Requested","approval":"Approved","delivery":"Confirmed"}` | Awaiting authorization · Approved · Wait | `{"approval":"Approved","authorization":"Requested"}` | Autorização técnica pendente · informação · aguardar |
| Claim | `{"authorization":"Claimed","phase":"Applying","effect":"Unknown"}` | Applying · Write authorization Claimed | `{"authorization":"Claimed","effect":"Unknown"}` | Aplicação em andamento · informação · aguardar |
| Gap | `{"reason":"OutcomeUncertain","effect":"Uncertain"}` | Blocked · Verify outcome | `{"effect":"Uncertain","owner":"Operator"}` | Efeito incerto · bloqueado · verificar recurso |
| Child | `{"drift":"Detected","driftCondition":"DriftDetected"}` | Detected · Drift condition DriftDetected | `{"drift":"Detected","driftCondition":"DriftDetected"}` | Desvio detectado · alerta · verificar filha |
| Parent | `{"phase":"DriftDetected","counts":{"Ready":1,"DriftDetected":1},"nextAction":{"actor":"Operator","childID":"app","code":"DriftDetected"}}` | DriftDetected · app · Operator | `{"phase":"DriftDetected","childID":"app","actor":"Operator"}` | Desvio na app · alerta · verificar filha |
| Sibling | `{"phase":"Blocked","counts":{"Blocked":1,"DriftDetected":1}}` | Blocked · DriftDetected 1 | `{"phase":"Blocked","counts":{"Blocked":1,"DriftDetected":1}}` | Bloqueio e desvio · bloqueado · inspecionar bloqueio |
| Child recovered | `{"status":"Ready","effect":"Verified","drift":"InSync"}` | Ready · In sync · — | `{"status":"Ready","drift":"InSync"}` | Em sincronia · sucesso · nenhuma |
| Parent recovered | `{"phase":"Ready","counts":{"Ready":2}}` | Ready · Ready 2 | `{"phase":"Ready","counts":{"Ready":2}}` | Duas filhas prontas · sucesso · nenhuma |
| Slot | `{"request":{"state":"Accepted"}}` | Reconcile request Reserved | `{"request":{"state":"Accepted"},"approval":"Unknown"}` | Pedido reservado · informação · aguardar |
| RunRequest | `{"phase":"Rejected","closure":"NotStarted"}` | REQUEST_PHASE Rejected · CLOSURE NotStarted | `{"requestPhase":"Rejected","closure":"NotStarted"}` | Pedido recusado · atenção · verificar motivo |
| Check | `{"receipt":{"phase":"Submitted"}}` | Check requestPhase=Submitted | `{"requestPhase":"Submitted","drift":"Unknown"}` | Verificação enviada · informação · aguardar |
| Dependency | `{"reason":"DependencyBlocked","owner":"Operator"}` | Waiting for dependencies · Check dependency | `{"reason":"DependencyBlocked","owner":"Operator"}` | Dependência pendente · atenção · verificar origem |
| Window | `{"reason":"WaitingForDriftRemediationWindow"}` | Waiting for window · Wait | `{"nextAction":"Wait","owner":"Controller"}` | Aguardando janela · informação · aguardar |
| Failure | `{"closure":"Confirmed","phase":"Failed","reason":"ExecutionFailed","retry":"Available"}` | Failed · Closure Confirmed · Retry Available | `{"closure":"Confirmed","retry":"Available","effect":"Unknown"}` | Falha confirmada · erro · consultar logs |
| Retry | `{"reason":"RetryScheduled","retry":"Scheduled"}` | Queued · Retry Scheduled · Wait | `{"retry":"Scheduled","owner":"Controller"}` | Nova tentativa agendada · informação · aguardar |
| Policy | `{"policy":"Allowed","effect":"Unknown"}` | Policy Allowed · Effect Unknown | `{"policy":"Allowed","effect":"Unknown"}` | Política permite aplicar · informação · aguardar resultado |
| Baseline | `{"executionData":"Collected","outputs":"Fresh","comparison":"Baseline"}` | Public outputs Fresh · Output comparison Baseline | `{"outputs":"Fresh","comparison":"Baseline"}` | Primeira medição · neutro · nenhuma |
| Old values | `{"outputs":"Stale","comparison":"Unknown"}` | Public outputs Stale | `{"outputs":"Stale","comparison":"Unknown"}` | Saídas desatualizadas · atenção · atualizar leitura |
| Unavailable | `{"executionData":"Unavailable"}` | Execution data Unavailable | `{"executionData":"Unavailable"}` | Dados indisponíveis · atenção · verificar publicação |
| Impact edge | `{"assessment":"Affected","checkState":"NotRequested"}` | Affected · NotRequested | `{"assessment":"Affected","checkState":"NotRequested"}` | Dependente afetada · atenção · inspecionar comparação |
| Partial edge | `{"partial":true,"items":[{"assessment":"Unknown"}]}` | Unknown · partial | `{"partial":true,"actions":[]}` | Impacto incompleto · desconhecido · consultar origem |
| Stale | `{"evidence":"Stale","drift":"Unknown"}` | Unknown · Unknown · Verify outcome | `{"evidence":"Stale","actions":[]}` | Observação antiga · desconhecido · atualizar leitura |
| Missing summary | `{}` | Unknown · Unknown · Unknown | `{"status":"Unknown","actions":[]}` | Sem observação · desconhecido · nenhuma |
| No gate | `{"approval":"NotApplicable","delivery":"NotApplicable"}` | APPROVAL — | `{"approval":"NotApplicable"}` | Sem etapa de aprovação · neutro · nenhuma |

### Migration and rollback

- Upgrade read clients first. The new CLI accepts trusted, live v0.9.0 and v0.9.1 discovery documents. Older clients can reject v0.9.1 discovery. Use the existing installation namespace, config revision and lease checks. Keep previous binaries and manifests available.
- Apply the release CRDs explicitly before rolling the Controller. Helm does not upgrade existing CRDs from `crds/` automatically. Both served Stack versions have the same additive optional object. No storage conversion, editing status, recreating workloads or pipeline changes are required. The Controller writes the summary with status, including Check writes. A reconciled object may lack summary when the size budget protects execution evidence. Do not force a new execution to populate it.
- Update parsers. Default `status` prints the six columns even through a pipe. Use `-o json` for automation, `--legacy` or `-o table` for the previous support keys. `describe` explains the normalized dimensions and labels raw evidence. `list` changes AGE_SECONDS to CONDITION_AGE_SECONDS and EXECUTION to STATUS. Raw condition, state, workflow and DRIFT_PENDING remain diagnostic columns. The drift filter on updated Stacks reads current evidence, including a simultaneous approval. Legacy filter rows can still reflect a historical latch. Current JSON adds `summary` when present. Historical JSON keeps its prior shape.
- `kubectl get iacstacks` shows Status, Approval, Drift, Next Action and Age. Wide output retains the recorded phase and technical columns. Kubernetes prints stored values such as InSync and None verbatim. It cannot expire a stale review or refresh an observation at display time. Use the plugin for a validated reading.
- `requests` uses REQUEST_PHASE and CLOSURE. `check` and `retry` label requestPhase and retryRequestPhase. Request JSON retains the original phases. Keep `plan --raw` byte-exact and separate from terminal hints. A refreshed digest match is required before suggesting an approval command.
- Replace the old Composition drift token in phase, counts, reason, child rows, filters and alert tests with DriftDetected. Treat historical reads as historical. The Grafana label changes to DriftDetected. Preserve the existing `drifted` URL variable for saved links. Use `iacstack_drift_detected` for current coverage and keep `iacstack_drift_pending` for the recorded remediation latch. Missing series give no verdict. Update dashboards after the collector. Avoid aggregating different versions as one replica set.
- To roll back, disable dependent action links and restore the previous Controller through its documented rollback checks. Retain additive CRDs while mixed versions exist. A leftover summary may outlive the writer, so ignore it on a downgraded cluster. Restore matching clients and dashboard, then review stored objects before changing CRDs. Never delete CRDs or edit claims, votes, timestamps, receipts, hashes or request cursors to change the display.

### Reusable acceptance criteria

1. Feed the rows above to both renderers. Keep Unknown, Stale, Unavailable, NotApplicable and Baseline distinct. Reject a new unknown enum, expired lease, replaced UID, older sequence, future timestamp, missing capability, conflicting digest or denied read without enabling any action.
2. For both Argo and Tekton, test approval and rejection before delivery, expiry, replacement, invalid record, obsolete plan, and delivery without a valid accepted record. Verify that requesting authorization never prompts for a second vote and a claim never implies success. Validate the review digest independently. A changed attempt during the second read must suppress commands.
3. Reorder True and historical False conditions. Combine drift with an unrelated Ready child and then a higher-priority blocker. Count each child once and verify restored counts, actions and series after recovery. Reuse the serialized fields for MCP and localized Backstage snapshots.
4. A confirmed failure stays failed. RetryScheduled must not offer another retry. An uncertain claim must send the operator to verify the target. Test partial impact, transitive exposure, baseline, changed type, unavailable outputs and a replaced producer. Never infer an empty result from Forbidden.
5. Compare the default plugin table, detail, JSON, list, wide columns and current metrics. Unknown reasons collapse to one metric label. Reject any secret, token, approval input, log text, arbitrary diagnostic, plan body or output value in the derived summaries and downstream fixtures.

### Verification and reproduction

- [Summary tests](../internal/summary/summary_test.go), [managed approval](../internal/controller/approval_test.go), [API aggregation](../internal/controller/composition_api_test.go), [impact](../internal/cli/impact_test.go) and [bounded metrics](../internal/observability/operational_metrics_test.go) cover the read rules. The [plugin test](../tests/contract/platform_test.go) uses an ephemeral API server and the installed kubectl plugin. These API cases use explicit fixtures. [Offline smoke](../tests/contract/beta_operator_smoke.py) verifies command dispatch and output formats.
- After the first local attempt stopped before cluster creation, the [two-child test](https://github.com/iacstack/iac-stack-controller/actions/runs/53049748126/job/164268938294) passed on a disposable Linux AMD64 Kind cluster with Argo Workflows and Terraform. It tested `8be4012f4f8ecad9b1441f5a233e0bd192040353` in [PR #201](https://github.com/iacstack/iac-stack-controller/pull/201). The test distinguished approval, delivery and claim, observed `DriftDetected` on the Composition, then verified both children were `Ready`. The sibling kept its UID and execution sequence. Cleanup passed. This run did not test Tekton, EKS or downstream clients.
- On a Linux x86-64 machine with local Docker, working Kind, kubectl, Helm, Git, OpenSSL, tar, Python 3 and PyYAML, check out the tested commit above and run the following from its root. Allow space for the node and runner images and access to public build dependencies. The script uses a new kubeconfig, a random cluster name and a separate archived worktree. Only the matching ownership marker allows teardown.

```bash
git rev-parse HEAD
bash tests/e2e/platform/status-091.sh
```

The [scenario](../tests/e2e/platform/status_091.py) uses one Argo and Terraform pair, a cluster-local artifact service and two child Stacks. It checks the plan digest and watches the accepted vote, delivery and claim independently. It patches only the application's managed ConfigMap, waits for the next Terraform drift plan, and uses the disposable runner's post-claim barrier to verify the child, parent and metrics while the resource is still changed. It then releases the barrier and verifies recovery without replacing the sibling. For a new run, record the commit, PASS lines and CLEANUP PASS. The command uses no cloud provider or external training cluster.
