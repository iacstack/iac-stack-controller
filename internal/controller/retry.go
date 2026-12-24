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
	if run["finishedAt"] != nil {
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
	return r.requestStatus(ctx, q, status)
}

func (r *Reconciler) delegatedRetry(ctx context.Context, s *unstructured.Unstructured, run M, target desiredExecution, c attemptConditions) (M, error) {
	if run["reason"] != "ExecutionFailed" {
		return nil, nil
	}
	q := retryObject()
	if err := r.Reader.Get(ctx, client.ObjectKey{Namespace: s.GetNamespace(), Name: "retry-" + str(run["workflow"])}, q); err != nil {
		return nil, client.IgnoreNotFound(err)
	}
	if obj(q.Object["status"])["phase"] != nil || q.GetUID() == "" || !q.GetDeletionTimestamp().IsZero() {
		return nil, nil
	}
	reject := func(reason string) (M, error) { return nil, r.rejectRequest(ctx, q, "Rejected", reason) }
	if !equal(q.Object["spec"], execengine.RetrySpec(run)) || str(run["workflowUID"]) == "" || c.changed || !equal(run["integration"], target.engine.Snapshot()) || !equal(run["workflowRef"], target.alias) || intentDigest(run["intent"]) != run["intentHash"] {
		return reject("StaleAttempt")
	}
	if c.suspended || c.dependency != "" || !s.GetDeletionTimestamp().IsZero() || !r.clock().Before(q.GetCreationTimestamp().Add(24*time.Hour)) && !q.GetCreationTimestamp().Time.IsZero() {
		return reject("StackUnavailable")
	}
	if run["result"] != "Failed" || str(run["finishedAt"]) == "" || len(obj(obj(s.Object["status"])["claim"])) > 0 || !authorizationRequired(obj(run["integration"])) || yes(run["invalidExecution"]) || yes(run["invalidContract"]) || yes(run["cancelling"]) || run["approvalState"] == "Expired" || obj(run["acceptedApproval"])["decision"] == "Reject" {
		return reject("UnsafeRetry")
	}
	if periodic(run) && len(r.Windows.scoped(s.GetNamespace())) > 0 && !yes(target.engine.Snapshot()["controllerClaim"]) {
		return reject("WindowHandshakeRequired")
	}
	// Do not turn an unpinned branch or a newly selected destination into a retry.
	resolved := obj(run["resolvedSource"])
	if fallback(str(resolved["reference"]), str(run["pinnedReference"])) == "" || fallback(str(resolved["binding"]), str(run["binding"])) == "" {
		return reject("UnresolvedTarget")
	}
	req, err := requestFor(run)
	if err != nil {
		return nil, err
	}
	w, err := target.engine.Get(ctx, req)
	if err != nil {
		return nil, err
	}
	if w == nil || !w.Valid || w.UID != run["workflowUID"] || w.ContractError || w.Phase != execengine.Failed || !resolutionCurrent(run, w) {
		return reject("ExecutionUnconfirmed")
	}
	return M{"name": q.GetName(), "uid": string(q.GetUID()), "acceptedAt": r.stamp()}, nil
}
