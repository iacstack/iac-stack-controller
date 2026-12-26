package controller

import (
	"context"
	"time"

	execengine "github.com/iacstack/iac-stack-controller/internal/execution"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

func retryObject() *unstructured.Unstructured { return execengine.Object("IaCStackRetryRequest") }

// Only project status here. Attempt reservation belongs to the stack queue.
type retryProjection struct{ r *Reconciler }

func (p retryProjection) Reconcile(ctx context.Context, k ctrl.Request) (ctrl.Result, error) {
	r := p.r
	q := retryObject()
	if err := r.Reader.Get(ctx, k.NamespacedName, q); err != nil {
		return done(client.IgnoreNotFound(err))
	}
	if obj(q.Object["status"])["phase"] != nil {
		return done(nil)
	}
	s := stackObject()
	spec := obj(q.Object["spec"])
	err := r.Reader.Get(ctx, client.ObjectKey{Namespace: k.Namespace, Name: str(obj(spec["stackRef"])["name"])}, s)
	if err != nil && !apierrors.IsNotFound(err) {
		return done(err)
	}
	run := obj(obj(s.Object["status"])["execution"])
	if obj(run["retryRequest"])["uid"] == string(q.GetUID()) {
		return done(r.syncRetry(ctx, s, run))
	}
	if err != nil || q.GetName() != "retry-"+str(run["workflow"]) || run["reason"] != "ExecutionFailed" || !equal(spec, execengine.RetrySpec(run)) {
		return done(r.rejectRequest(ctx, q, "Rejected", "StaleAttempt"))
	}
	return done(nil)
}

func (r *Reconciler) syncRetry(ctx context.Context, s *unstructured.Unstructured, run M) error {
	ref := obj(run["retryRequest"])
	if len(ref) == 0 {
		return nil
	}
	q := retryObject()
	if err := r.Reader.Get(ctx, client.ObjectKey{Namespace: s.GetNamespace(), Name: str(ref["name"])}, q); err != nil {
		return client.IgnoreNotFound(err)
	}
	if ref["uid"] != string(q.GetUID()) || requestTerminal(str(obj(q.Object["status"])["phase"])) {
		return nil
	}
	status := M{"phase": "Accepted", "reason": "Reserved", "acceptedAt": ref["acceptedAt"], "workflow": run["workflow"], "attempt": run["attempt"], "sequence": run["sequence"]}
	if run["workflowUID"] != nil {
		status["workflowUID"] = run["workflowUID"]
		status["phase"] = "Running"
		status["reason"] = run["phase"]
	}
	if attemptEnd(run) != "" {
		status["finishedAt"], status["reason"] = run["finishedAt"], run["reason"]
		switch run["result"] {
		case "RunSucceeded", "Ready", "Destroyed":
			status["phase"] = "Succeeded"
		case "Failed":
			status["phase"] = "Failed"
		default:
			status["phase"] = "Blocked"
		}
	}
	requestClosure(run, status)
	return r.requestStatus(ctx, q, status)
}

// retryBlock is the single eligibility predicate for the public projection
// and for admission. Empty means eligible at this observation only.
func (r *Reconciler) retryBlock(ctx context.Context, s *unstructured.Unstructured, run M, target desiredExecution, c attemptConditions) (string, error) {
	switch {
	case len(run) == 0:
		return "NoExecution", nil
	case attemptEnd(run) == "":
		return "ExecutionActive", nil
	case run["reason"] == "OutcomeUncertain":
		return "OutcomeUncertain", nil
	case run["reason"] == "ExecutionMissing":
		return "ExecutionMissing", nil
	case run["reason"] != "ExecutionFailed" || run["result"] != "Failed":
		return "NotTechnicalFailure", nil
	case periodic(run) && execengine.ReadOnlyDrift(s):
		return "ReadOnlyDrift", nil
	case c.suspended:
		return "Suspended", nil
	case c.dependency != "":
		return c.dependency, nil
	case !s.GetDeletionTimestamp().IsZero():
		return "StackDeleting", nil
	case num(obj(run["intent"])["generation"]) != s.GetGeneration() || c.changed || intentDigest(run["intent"]) != run["intentHash"]:
		return "StaleAttempt", nil
	case target.engine == nil || !equal(run["integration"], target.engine.Snapshot()) || !equal(run["workflowRef"], target.alias):
		return "IntegrationChanged", nil
	case str(run["workflowUID"]) == "" || run["closure"] != "Confirmed":
		return "ExecutionUnconfirmed", nil
	case len(obj(obj(s.Object["status"])["claim"])) > 0:
		return "ClaimRecorded", nil
	case !authorizationRequired(obj(run["integration"])):
		return "AuthorizationRequired", nil
	case yes(run["invalidExecution"]) || yes(run["invalidContract"]) || yes(run["cancelling"]):
		return "InvalidExecution", nil
	case run["approvalState"] == "Expired" || obj(run["acceptedApproval"])["decision"] == "Reject":
		return "ApprovalClosed", nil
	case periodic(run) && len(r.Windows.scoped(s.GetNamespace())) > 0 && !yes(target.engine.Snapshot()["controllerClaim"]):
		return "WindowHandshakeRequired", nil
	}
	resolved := obj(run["resolvedSource"])
	if fallback(str(resolved["reference"]), str(run["pinnedReference"])) == "" || fallback(str(resolved["binding"]), str(run["binding"])) == "" {
		return "UnresolvedTarget", nil
	}
	req, err := requestFor(run)
	if err != nil {
		return "InvalidExecution", nil
	}
	next := scheduledEnvelope(obj(run["intent"]), obj(s.Object["status"]), run, "ManualRetry", num(run["attempt"])+1, false)
	if _, err := reservationRequest(s, next); err != nil {
		return envelopeReason(err), nil
	}
	w, err := target.engine.Get(ctx, req)
	if err != nil {
		return "EvidenceUnavailable", err
	}
	if w == nil || !w.Valid || w.UID != run["workflowUID"] || w.ContractError || w.Phase != execengine.Failed || !resolutionCurrent(run, w) {
		return "ExecutionUnconfirmed", nil
	}
	return "", nil
}

func projectRetry(run M, reason string) {
	delete(run, "retryBlockedReason")
	run["retryEligible"] = reason == ""
	if reason != "" {
		run["retryBlockedReason"] = reason
	}
	if reason == "EvidenceUnavailable" {
		delete(run, "retryEligible")
	}
}

func (r *Reconciler) delegatedRetry(ctx context.Context, s *unstructured.Unstructured, run M, target desiredExecution, c attemptConditions) (M, error) {
	if run["reason"] != "ExecutionFailed" {
		return nil, nil
	}
	block, err := r.retryBlock(ctx, s, run, target, c)
	projectRetry(run, block)
	if err != nil {
		return nil, err
	}
	q := retryObject()
	if err := r.Reader.Get(ctx, client.ObjectKey{Namespace: s.GetNamespace(), Name: "retry-" + str(run["workflow"])}, q); err != nil {
		return nil, client.IgnoreNotFound(err)
	}
	if obj(q.Object["status"])["phase"] != nil || q.GetUID() == "" || !q.GetDeletionTimestamp().IsZero() {
		if block == "" {
			projectRetry(run, "RetryRequestExists")
		}
		return nil, nil
	}
	finished, parseErr := time.Parse(time.RFC3339Nano, str(run["finishedAt"]))
	if parseErr != nil || (!q.GetCreationTimestamp().Time.IsZero() && q.GetCreationTimestamp().Time.Before(finished.Truncate(time.Second))) || !equal(q.Object["spec"], execengine.RetrySpec(run)) {
		block = "StaleAttempt"
	}
	if !q.GetCreationTimestamp().Time.IsZero() && !r.clock().Before(q.GetCreationTimestamp().Add(24*time.Hour)) {
		block = "RequestExpired"
	}
	if block != "" {
		projectRetry(run, block)
		return nil, r.rejectRequest(ctx, q, "Rejected", block)
	}
	return M{"name": q.GetName(), "uid": string(q.GetUID()), "acceptedAt": r.stamp()}, nil
}
