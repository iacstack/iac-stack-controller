package controller

import (
	"context"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	ctrl "sigs.k8s.io/controller-runtime"
)

const scheduledCheckPrefix = "drift-check-"

// The normal scheduler selects a single occurrence. The check controller
// owns the credential-free native execution, without an Apply reservation.
func (r *Reconciler) scheduleReadOnly(ctx context.Context, s *unstructured.Unstructured, run M, target desiredExecution, kind string, due time.Time) (ctrl.Result, error) {
	status := obj(s.Object["status"])
	record := M{"trigger": "DriftCheck", "triggerSchedule": kind, "scheduledFor": due.UTC().Format(time.RFC3339Nano), "baseWorkflowUID": run["workflowUID"]}
	block := func(reason string) (ctrl.Result, error) {
		record["phase"], record["reason"], record["closure"] = "Blocked", reason, "NotStarted"
		if status["driftObservation"] != nil {
			status["driftObservation"] = reduceDrift(s, "Check", "", "Unknown", "", "", r.clock())
		}
		status["check"], status["lastScheduledCheckTime"] = record, r.clock().Format(time.RFC3339Nano)
		return again(r.saveStatus(ctx, s))
	}
	if !conditionTrue(s, "Ready") && (run["result"] == "Ready" || run["result"] == "RunSucceeded") && run["closure"] == "Confirmed" {
		// A schedule edit increments generation. Restore the existing
		// verified observation before submitting a generation-pinned check.
		reason := str(run["reason"])
		if run["result"] == "RunSucceeded" {
			reason = str(obj(run["verifiedBase"])["reason"])
		}
		return again(r.report(ctx, s, "Ready", reason, str(run["workflow"]), M{}))
	}
	if !conditionTrue(s, "Ready") || run["closure"] != "Confirmed" || !ex.ValidOpaque(str(run["workflowUID"])) {
		return block("WaitingForReady")
	}
	caps := r.capabilities(target.alias, target.engine, declaredInputIntent(target.intent), s)
	if !yes(caps["check"]) {
		return block("UnsupportedIntegration")
	}
	resolved := obj(status["resolvedSource"])
	if !ex.ValidOpaque(str(resolved["reference"])) || !ex.ValidOpaque(str(resolved["binding"])) {
		return block("UnresolvedTarget")
	}
	// Existing explicit and dependency requests take precedence. Coalesce
	// this occurrence instead of building an unbounded periodic backlog.
	pending, err := r.checkQueue(ctx, s, nil)
	if err != nil {
		return done(err)
	}
	if pending > 0 {
		return block("QueueBusy")
	}

	spec := checkSpec(s, caps, nil)
	q := checkObject()
	q.SetNamespace(s.GetNamespace())
	q.SetName(scheduledCheckPrefix + intentDigest([]any{record, spec})[:48])
	q.Object["spec"] = spec
	if err := r.beforeEffect(ctx, s); err != nil {
		return done(err)
	}
	if err := r.Create(ctx, q); err != nil {
		// Never adopt a pre-created request, even with matching spec. If
		// CREATE or the following CAS is lost, this occurrence is skipped.
		if apierrors.IsAlreadyExists(err) {
			return block("CheckRequestConflict")
		}
		if apierrors.IsForbidden(err) {
			return block("CheckRequestForbidden")
		}
		return done(err)
	}
	if q.GetUID() == "" || !equal(q.Object["spec"], spec) {
		return block("CheckRequestConflict")
	}
	record["name"], record["uid"], record["phase"] = q.GetName(), string(q.GetUID()), "Reserved"
	record["resolutionHash"], record["acceptedAt"] = caps["resolutionHash"], r.stamp()
	record["eventID"] = intentDigest([]any{q.GetNamespace(), q.GetName(), spec})
	if r.Platform.Composition.Enabled {
		freezeParent(s, record)
	}
	status["check"] = record
	return again(r.writeStatus(ctx, s, true, nil))
}

// Only a current, independently verified result carries information about
// drift. Failure advances cadence but must not clear an existing diagnostic.
func (r *Reconciler) completeScheduledCheck(s *unstructured.Unstructured, next, run, caps M, q *unstructured.Unstructured) {
	record := obj(next["check"])
	if record["trigger"] != "DriftCheck" {
		return
	}
	next["lastScheduledCheckTime"] = r.clock().Format(time.RFC3339Nano)
	if record["phase"] != "Succeeded" {
		return
	}
	result := obj(q.Object["status"])
	if !ex.ReadOnlyDrift(s) || !yes(caps["check"]) || !equal(q.Object["spec"], checkSpec(s, caps, nil)) ||
		record["baseWorkflowUID"] != run["workflowUID"] || record["eventID"] != result["eventID"] ||
		record["closure"] != "Confirmed" || !ex.ValidOpaque(str(result["workflowUID"])) || str(record["finishedAt"]) == "" ||
		(record["reason"] != "ChangesDetected" && record["reason"] != "NoChanges") {
		record["phase"], record["reason"] = "Blocked", "StaleCheckEvidence"
		return
	}
	next["lastCheckTime"] = record["finishedAt"]
	next["driftPending"] = record["reason"] == "ChangesDetected"
	if yes(next["driftPending"]) {
		next["lastDriftTime"] = record["finishedAt"]
	}
}
