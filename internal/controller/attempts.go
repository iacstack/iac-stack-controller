package controller

import (
	"context"
	"github.com/iacstack/iac-stack-controller/internal/summary"
	"slices"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	execengine "github.com/iacstack/iac-stack-controller/internal/execution"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	ctrl "sigs.k8s.io/controller-runtime"
)

// attemptConditions are the current stack conditions shared by the active and idle paths.
type attemptConditions struct {
	changed      bool
	suspended    bool
	dependency   string
	manualRetry  bool
	requestRetry bool
	retry        M
}

type activeExecution struct {
	engine                execengine.Engine
	request               execengine.Request
	workflow              *execengine.Run
	applying              bool
	requiresAuthorization bool
}

// reconcileActiveExecution follows an attempt already reserved in stack status.
// It never reserves a second attempt.
func (r *Reconciler) reconcileActiveExecution(ctx context.Context, o *unstructured.Unstructured, run M, observed activeExecution, conditions attemptConditions) (ctrl.Result, error) {
	engine, request, w := observed.engine, observed.request, observed.workflow
	applying, requiresAuthorization := observed.applying, observed.requiresAuthorization
	canCancel := requiresAuthorization && !applying
	changed, suspended, manualRetry := conditions.changed, conditions.suspended, conditions.manualRetry
	eligible := conditions.dependency == ""
	switch {
	case w == nil:
		if yes(run["created"]) || yes(run["launchAttempted"]) || applying {
			// A claim and this status update compete on the same resourceVersion.
			if !canCancel && !manualRetry {
				return done(r.report(ctx, o, "Failed", "ExecutionMissing", "Confirme o encerramento do executor antes de solicitar retry.", M{}))
			}
			// Keep an accepted legacy claim bound until the acknowledged retry
			// atomically replaces the attempt and clears its receipt.
			if !applying {
				delete(run, "authorization")
			}
			run["observationEndedAt"], run["result"], run["reason"], run["phase"] = r.stamp(), "Failed", "ExecutionMissing", string(execengine.Failed)
			return again(r.report(ctx, o, "Failed", "ExecutionMissing", request.Workflow, M{"execution": run, "lastCheckTime": r.stamp()}))
		}
		if !eligible && !changed && !suspended && conditions.dependency != "OutputReferenceChanged" {
			run["dependencyInterrupted"] = true
		}
		if !changed && !suspended && eligible && !yes(run["cancelling"]) {
			if err := r.beforeEffect(ctx, o); err != nil {
				return done(err)
			}
			if !requiresAuthorization {
				// Write ahead before submitting: if submission is ambiguous or
				// the Workflow disappears, fail closed instead of replaying it.
				run["launchAttempted"] = true
				if err := r.report(ctx, o, "Reconciling", "Submitting", request.Workflow, M{"execution": run}); err != nil {
					return done(err)
				}
			}
			err := engine.Create(ctx, request)
			if apierrors.IsAlreadyExists(err) {
				return again(nil)
			}
			return again(err)
		}
	case !w.Phase.Terminal() && (changed || suspended || !eligible || yes(run["cancelling"])) && canCancel:
		if !yes(run["cancelling"]) {
			run["created"], run["cancelling"] = true, true
			if !eligible && !changed && !suspended && conditions.dependency != "OutputReferenceChanged" {
				run["dependencyInterrupted"] = true
			}
			delete(run, "authorization")
			return again(r.report(ctx, o, "ReconcilePending", "Cancelling", request.Workflow, M{"execution": run}))
		}
		return done(engine.Cancel(ctx, request))
	}

	contractError := w != nil && (w.ContractError || !resolutionCurrent(run, w))
	if w != nil && !w.Phase.Terminal() && contractError {
		if canCancel && !yes(run["cancelling"]) {
			run["created"], run["cancelling"], run["invalidContract"] = true, true, true
			delete(run, "authorization")
			return again(r.report(ctx, o, "ReconcileBlocked", "InvalidExecutionContract", request.Workflow, M{"execution": run}))
		}
		if canCancel {
			return done(engine.Cancel(ctx, request))
		}
		if !requiresAuthorization {
			run["invalidContract"] = true
			return done(r.report(ctx, o, "ReconcileBlocked", "InvalidExecutionContract", request.Workflow, M{"execution": run}))
		}
	}
	values := M{"execution": run, "result": diagnostics(w)}
	if w != nil {
		run["created"] = true
	}
	if w != nil && !contractError && w.Resolution != nil {
		resolved := M{"reference": w.Resolution.Reference, "binding": w.Resolution.Binding}
		run["resolvedSource"] = resolved
		if len(obj(run["runRequest"])) == 0 {
			values["resolvedSource"] = resolved
		}
	}
	if w != nil && !yes(run["drift"]) && !contractError && ((w.Progress != nil && w.Progress.DriftDetected) || (periodic(run) && (w.ApprovalExpected || w.Phase == execengine.AuthorizationRequested))) {
		run["drift"] = true
		if len(obj(run["runRequest"])) == 0 {
			values["lastDriftTime"] = r.stamp()
			if !changed && periodic(run) && w.Progress != nil && w.Progress.DriftDetected && w.UID == run["workflowUID"] && w.Resolution != nil {
				values["driftObservation"] = reduceDrift(o, "Reconcile", w.UID, "Detected", str(values["lastDriftTime"]), str(run["scheduledFor"]), r.clock())
			}
		}
		if !w.Phase.Terminal() {
			return again(r.report(ctx, o, "DriftDetected", "ExternalChange", request.Workflow, values))
		}
	}
	if w != nil && !w.Phase.Terminal() && !contractError && !changed && !suspended && eligible && !applying &&
		(w.ApprovalExpected || yes(run["approvalExpected"])) {
		if periodic(run) && w.Approval != nil && w.Approval.Pending && yes(obj(run["integration"])["controllerClaim"]) {
			if open, _ := r.Windows.scoped(o.GetNamespace()).evaluate(r.clock()); !open {
				return r.deferWindow(ctx, o, run, values)
			}
		}
		handled, result, err := r.reconcileApproval(ctx, o, run, engine, request, w)
		if handled {
			return result, err
		}
	}
	if w != nil && !w.Phase.Terminal() {
		phase, kind, reason := w.Phase, "Reconciling", "Running"
		switch {
		case applying:
			phase, reason = execengine.Applying, "Applying"
		case requiresAuthorization && !contractError && !changed && !suspended && eligible && w.Phase == execengine.AuthorizationRequested && w.Authorization != "" && canAuthorizeApproval(run, w):
			if yes(obj(run["integration"])["controllerClaim"]) {
				return r.authorize(ctx, o, run, values, observed)
			}
			run["authorization"] = w.Authorization
			phase, reason = execengine.AuthorizationRequested, "AuthorizationRequested"
		case phase == execengine.Waiting:
			delete(run, "authorization")
			kind, reason = "ExecutionWaiting", "Waiting"
		default:
			delete(run, "authorization")
		}
		run["phase"] = string(phase)
		return done(r.report(ctx, o, kind, reason, request.Workflow, values))
	}

	if w != nil && w.Result != nil && w.Result.Outcome == execengine.OutcomeBlocked {
		delete(run, "dependencyInterrupted")
	}
	kind, reason, phase := terminalResult(run, w, applying, contractError)
	if reason == "ExecutionFailed" && w != nil && w.Failure != nil && w.UID == run["workflowUID"] && w.Failure.ValidFor(w.UID) {
		run["failedStep"] = w.Failure.FailedStep
		run["failedNodeID"] = w.Failure.FailedNodeID
		run["failureWorkflowUID"] = w.UID
		if w.Failure.ExitCode != nil {
			run["exitCode"] = *w.Failure.ExitCode
		}
	}
	if yes(run["windowDeferred"]) && !applying && !contractError {
		kind, reason, phase = "ExecutionWaiting", windowWait, execengine.Waiting
	}
	kind, reason, phase = execengine.AfterClaim(applying, kind, reason, phase)
	if kind == "Ready" && reason == "Verified" && !changed && !suspended && eligible && len(obj(run["runRequest"])) == 0 {
		recordOutputEvidence(o, run, w, values)
	}
	resultKind := kind
	if len(obj(run["runRequest"])) > 0 && kind == "Ready" {
		run["requestResultReason"] = reason
		resultKind = "RunSucceeded"
		kind = "Idle"
		reason = "RunSucceeded"
	}
	run["finishedAt"], run["result"], run["reason"], run["phase"] = r.stamp(), resultKind, reason, string(phase)
	if reason == "OutcomeUncertain" || w == nil {
		run["observationEndedAt"] = run["finishedAt"]
		delete(run, "finishedAt")
	}
	if len(obj(run["runRequest"])) == 0 {
		values["lastCheckTime"] = r.stamp()
		if !changed && !suspended && eligible && kind == "Ready" && (reason == "Verified" || reason == "NoChanges") && w != nil && w.UID == run["workflowUID"] && w.Resolution != nil {
			values["driftObservation"] = reduceDrift(o, "Reconcile", w.UID, "InSync", str(values["lastCheckTime"]), "", r.clock())
		} else if kind != "Ready" && values["driftObservation"] == nil {
			values["driftObservation"] = reduceDrift(o, "Reconcile", str(run["workflowUID"]), "Unknown", "", "", r.clock())
		}
	}
	recordExecutionData(o, run, w, values, !changed, r.stamp())
	if len(obj(run["runRequest"])) == 0 {
		if kind == "Ready" && (reason == "Verified" || reason == "NoChanges") && closure(run, reason) == "Confirmed" {
			if len(obj(obj(run["intent"])["inputRefs"])) > 0 {
				values["lastEffectiveIntent"] = copyMap(obj(run["intent"]))
			} else {
				values["lastEffectiveIntent"] = nil
			}
		}
		if kind == "Destroyed" && reason == "Verified" && closure(run, reason) == "Confirmed" {
			values["lastEffectiveIntent"] = nil
		}
		recordPublicOutputs(o, run, w, values, kind, reason, !changed && !suspended && eligible, r.stamp())
		r.recordContract(o, run, values, w, kind, reason)
	}
	if changed {
		kind, reason = "ReconcilePending", "PreviousExecutionFinished"
	}
	return again(r.report(ctx, o, kind, reason, request.Workflow, values))
}

type desiredExecution struct {
	intent      M
	engine      execengine.Engine
	alias       string
	drift       driftSchedule
	retryPolicy api.RetryPolicy
}

// scheduleNextAttempt selects and reserves an attempt when none is active.
// All triggers share the same execution identity and status update.
func (r *Reconciler) scheduleNextAttempt(ctx context.Context, o *unstructured.Unstructured, status, run M, target desiredExecution, conditions attemptConditions) (ctrl.Result, error) {
	intent, desiredEngine, desiredName := target.intent, target.engine, target.alias
	drift, retryPolicy := target.drift, target.retryPolicy
	changed, suspended, dependency, manualRetry := conditions.changed, conditions.suspended, conditions.dependency, conditions.manualRetry
	eligible := dependency == ""
	deleting := !o.GetDeletionTimestamp().IsZero()
	if intent["operation"] == "retain" {
		o.SetFinalizers(slices.DeleteFunc(o.GetFinalizers(), func(v string) bool { return v == finalizer }))
		return done(r.Update(ctx, o))
	}
	if suspended {
		return done(r.report(ctx, o, "ReconcilePending", "Suspended", "Novas execuções suspensas.", M{}))
	}
	if !eligible {
		return done(r.report(ctx, o, "ReconcilePending", dependency, "Verifique o grafo e o estado das stacks do namespace.", M{}))
	}
	// OnDemand admission/Idle is handled by reconcileRequestedAttempt before
	// this legacy scheduler; a frozen request retry follows this shared path.
	trigger := "GitOps"
	var reconcileRequest M
	var scheduleKind string
	var scheduledFor time.Time
	attempt := int64(0)
	if !changed {
		if deleting && run["result"] == "Destroyed" {
			o.SetFinalizers(slices.DeleteFunc(o.GetFinalizers(), func(v string) bool { return v == finalizer }))
			return done(r.Update(ctx, o))
		}
		// An earlier reconciliation may have hidden the terminal condition
		// after clearing lastEffectiveIntent. Intent validated the receipt.
		if intent["operation"] == string(execengine.Destroy) && len(obj(intent["inputRefs"])) > 0 &&
			run["result"] == "Destroyed" && status["lastEffectiveIntent"] == nil && !conditionTrue(o, "Destroyed") {
			return done(r.report(ctx, o, "Destroyed", "Verified", str(run["workflow"]), M{}))
		}
		finished, err := time.Parse(time.RFC3339, attemptEnd(run))
		if err != nil {
			return done(err)
		}
		switch {
		case run["reason"] == "OutcomeUncertain":
			return done(nil)
		case execengine.ReadOnlyDrift(o) && periodic(run) && run["result"] != "Ready":
			// A failed, interrupted or window-deferred mutable attempt cannot
			// become a retry under ReadOnly. Require fresh explicit governance.
			reconcileRequest, err = r.pendingReconcileRequest(ctx, o, status)
			if err != nil {
				return done(err)
			}
			if reconcileRequest == nil {
				delete(run, "nextRetryAt")
				return done(r.report(ctx, o, "ReconcileBlocked", "ReadOnlyDrift", "Verify the previous periodic attempt before requesting explicit reconciliation.", M{"execution": run}))
			}
			trigger = "OnDemand"
		case manualRetry && (run["result"] == "Failed" || run["result"] == "ReconcileBlocked"):
			trigger = "ManualRetry"
			if conditions.retry != nil {
				attempt = num(run["attempt"]) + 1
			}
		case run["reason"] == "Cancelled" && yes(run["dependencyInterrupted"]):
			trigger, attempt = "DependencyReady", num(run["attempt"])
		case run["result"] == "Ready" || run["reason"] == windowWait || (!conditions.requestRetry && preservesBase(run, claimed(status, run))):
			// An individual operation is not a fresh drift observation.
			if len(obj(run["runRequest"])) > 0 {
				if last, err := time.Parse(time.RFC3339, str(status["lastCheckTime"])); err == nil {
					finished = last
				}
			}
			if !deleting && intent["operation"] == string(execengine.Apply) {
				reconcileRequest, err = r.pendingReconcileRequest(ctx, o, status)
				if err != nil {
					return done(err)
				}
				if reconcileRequest != nil {
					trigger = "OnDemand"
					break
				}
			}
			now := r.clock()
			// Switching modes must not replay the occurrence just observed.
			if last, err := time.Parse(time.RFC3339Nano, str(status["lastScheduledCheckTime"])); err == nil && last.After(finished) {
				finished = last
			}
			due, wait := drift.driftDue(finished, now)
			if run["reason"] == windowWait && !due {
				if drift.calendar == nil && drift.interval == 0 {
					return done(r.report(ctx, o, "ReconcilePending", "MonitoringDisabled", "Periodic remediation is no longer scheduled.", M{}))
				}
				rules := r.Windows.scoped(o.GetNamespace())
				open, edge := rules.evaluate(now)
				if !open {
					at, wake := rules.nextOpen(edge)
					delete(run, "nextAllowedWindow")
					if !at.IsZero() {
						run["nextAllowedWindow"] = at.UTC().Format(time.RFC3339)
					}
					if wake.After(now) && (wait == 0 || wake.Sub(now) < wait) {
						wait = wake.Sub(now)
					}
					return ctrl.Result{RequeueAfter: wait}, r.report(ctx, o, "ExecutionWaiting", windowWait, str(run["workflow"]), M{"execution": run})
				}
				due = true
			}
			if !due {
				if run["result"] == "Failed" && (run["nextRetryAt"] != nil || num(status["observedGeneration"]) != o.GetGeneration()) {
					delete(run, "nextRetryAt")
					return ctrl.Result{RequeueAfter: wait}, r.report(ctx, o, "Failed", str(run["reason"]), str(run["workflow"]), M{"execution": run})
				}
				if run["result"] == "RunSucceeded" || (run["result"] == "Ready" && num(status["observedGeneration"]) != o.GetGeneration()) {
					reason := str(run["reason"])
					if run["result"] == "RunSucceeded" {
						reason = str(obj(run["verifiedBase"])["reason"])
					}
					return ctrl.Result{RequeueAfter: wait}, r.report(ctx, o, "Ready", reason, str(run["workflow"]), M{})
				}
				// A transient loss of parent readiness may have hidden an
				// unchanged, verified child. Restore its existing observation
				// after dependency validation, without starting a new Apply.
				if run["result"] == "Ready" && run["closure"] == "Confirmed" && equal(run["integration"], desiredEngine.Snapshot()) && conditionTrue(o, "ReconcilePending") {
					for _, v := range arr(status["conditions"]) {
						if c := obj(v); c["status"] == "True" && c["reason"] == "DependencyBlocked" {
							return ctrl.Result{RequeueAfter: wait}, r.report(ctx, o, "Ready", str(run["reason"]), str(run["workflow"]), M{})
						}
					}
				}
				// Backfill unchanged installations without scheduling work.
				if !equal(status["summary"], summary.Project(o, now)) {
					return ctrl.Result{RequeueAfter: wait}, r.saveStatus(ctx, o)
				}
				return ctrl.Result{RequeueAfter: wait}, nil
			}
			trigger = "DriftCheck"
			if drift.calendar != nil {
				scheduleKind, scheduledFor = "Cron", now.Truncate(minute)
			} else {
				scheduleKind, scheduledFor = "Interval", finished.Add(drift.interval)
			}
			if execengine.ReadOnlyDrift(o) {
				return r.scheduleReadOnly(ctx, o, run, target, scheduleKind, scheduledFor)
			}
		case run["result"] == "Failed":
			delay, err := retryDelay(retryPolicy, num(run["attempt"]))
			if err != nil {
				return done(err)
			}
			if delay == 0 || yes(run["automaticRetriesClosed"]) {
				run["automaticRetriesClosed"] = true
				delete(run, "nextRetryAt")
				return done(r.report(ctx, o, "Failed", "RetriesExhausted", "Novas tentativas exigem intervenção.", M{"execution": run}))
			}
			deadline := finished.Add(delay)
			if remaining := deadline.Sub(r.clock()); remaining > 0 {
				run["nextRetryAt"] = deadline.Format(time.RFC3339)
				err := r.report(ctx, o, "Failed", "RetryScheduled", str(run["workflow"]), M{"execution": run})
				return ctrl.Result{RequeueAfter: remaining}, err
			}
			trigger, attempt = "Retry", num(run["attempt"])+1
		default:
			return done(nil)
		}
	}
	if (trigger == "Retry" || trigger == "ManualRetry" || trigger == "DependencyReady") && len(obj(obj(run["intent"])["inputRefs"])) > 0 {
		frozen := obj(run["intent"])
		if !frozenReferenceInputsMatch(frozen, intent) {
			return done(r.report(ctx, o, "ReconcileBlocked", "OutputReferenceChanged", "Retry preserves the previous output reference snapshot.", M{}))
		}
		intent = copyMap(frozen)
	}
	next := scheduledEnvelope(intent, status, run, trigger, attempt, changed)
	next["definitionDigest"] = execengine.DefinitionDigest(o)
	if trigger == "ManualRetry" || trigger == "Retry" || trigger == "DependencyReady" {
		next["origin"] = origin(run)
		for _, k := range []string{"triggerSchedule", "scheduledFor"} {
			if v, ok := run[k]; ok {
				next[k] = v
			}
		}
		if !equal(run["integration"], desiredEngine.Snapshot()) && len(obj(run["integration"])) > 0 {
			return done(r.report(ctx, o, "ReconcileBlocked", "IntegrationChanged", "Restore the original integration before retry.", M{}))
		}
	}
	if periodic(next) && len(r.Windows.scoped(o.GetNamespace())) > 0 && !yes(desiredEngine.Snapshot()["controllerClaim"]) {
		return done(r.report(ctx, o, "ReconcileBlocked", "WindowHandshakeRequired", "Drift checks require controllerClaim.", M{}))
	}
	if !scheduledFor.IsZero() {
		next["triggerSchedule"] = scheduleKind
		next["scheduledFor"] = scheduledFor.UTC().Format(time.RFC3339Nano)
	}
	if conditions.retry != nil {
		next["retryRequest"] = conditions.retry
		next["delegated"] = true
	}
	if (trigger == "Retry" || trigger == "ManualRetry") && yes(run["delegated"]) {
		next["delegated"] = true
	}
	next["integration"] = desiredEngine.Snapshot()
	if desiredName != "" {
		next["workflowRef"] = desiredName
	}
	if r.Platform.Composition.Enabled && o.GetAnnotations()[ownerPrefix+"uid"] != "" && next["pinnedReference"] == nil {
		next["pinnedReference"] = obj(obj(next["intent"])["sourceRef"])["version"]
	}
	if _, err := reservationRequest(o, next); err != nil {
		values := M{}
		if trigger == "Retry" {
			// Close automatic retries without replacing the prior receipt.
			run["automaticRetriesClosed"] = true
			delete(run, "nextRetryAt")
			values["execution"] = run
		}
		return done(r.report(ctx, o, "ReconcileBlocked", envelopeReason(err), envelopeMessage(err), values))
	}
	values := M{"execution": next, "claim": nil, "result": M{}}
	if status["driftObservation"] != nil && (changed || run["integration"] != nil && !equal(run["integration"], next["integration"])) {
		values["driftObservation"] = reduceDrift(o, "Reconcile", "", "Unknown", "", "", r.clock())
	}
	if reconcileRequest != nil {
		// Acknowledge the request in the same CAS as the next attempt.
		// Losing this write cannot lose the request; restarting after it
		// keeps the attempt and never consumes that sequence twice.
		reconcileRequest["workflow"] = next["workflow"]
		reconcileRequest["acceptedAt"] = r.stamp()
		values["lastReconcileRequest"] = reconcileRequest
	}
	return again(r.report(ctx, o, "Reconciling", "Scheduling", str(next["workflow"]), values))
}

// Include every wire field before measuring the next identity. Manual retry
// eligibility and the reservation CAS use this same construction.
func scheduledEnvelope(intent, status, run M, trigger string, attempt int64, changed bool) M {
	next := execution(intent, run, trigger, attempt)
	if (trigger == "Retry" || trigger == "ManualRetry") && len(obj(run["runRequest"])) > 0 {
		next["verifiedBase"] = run["verifiedBase"]
		next["runRequest"], next["baseIntent"], next["requestAcceptedAt"] = copyMap(obj(run["runRequest"])), copyMap(obj(run["baseIntent"])), run["requestAcceptedAt"]
	}
	resolved := obj(status["resolvedSource"])
	if binding := str(resolved["binding"]); binding != "" {
		next["binding"] = binding
	}
	if !changed {
		if b := fallback(str(obj(run["resolvedSource"])["binding"]), str(run["binding"])); b != "" {
			next["binding"] = b
		}
		ref := str(obj(run["resolvedSource"])["reference"])
		if ref == "" {
			ref = str(run["pinnedReference"])
		}
		if ref != "" {
			next["pinnedReference"] = ref
		}
	} else if intent["operation"] == string(execengine.Destroy) {
		if ref := str(resolved["reference"]); ref != "" {
			next["pinnedReference"] = ref
		}
	}
	return next
}
