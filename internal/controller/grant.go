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

// Called only after re-observing the native execution, desired intent,
// dependencies, governance and frozen bindings. The same stack CAS which
// wins against cancellation accepts exactly one API-assigned claim UID.
func (r *Reconciler) authorize(ctx context.Context, o *unstructured.Unstructured, run, values M, a activeExecution) (ctrl.Result, error) {
	w, req := a.workflow, a.request
	now := r.clock()
	end := now.Add(time.Minute)
	var policy string
	if periodic(run) {
		rules := r.Windows.scoped(o.GetNamespace())
		if len(rules) > 0 {
			policy = intentDigest(rules)
			open, edge := rules.evaluate(now)
			run["windowPolicy"] = policy
			if !open || (!edge.IsZero() && !edge.After(now.Add(2*time.Second))) {
				return r.deferWindow(ctx, o, run, values)
			}
			if !edge.IsZero() && edge.Before(end) {
				end = edge
			}
		}
	}
	if w.Approval != nil {
		record := ApprovalObject()
		accepted := obj(run["acceptedApproval"])
		err := r.Reader.Get(ctx, client.ObjectKey{Namespace: o.GetNamespace(), Name: w.Approval.RecordName(req.Intent.UID)}, record)
		if err != nil && !apierrors.IsNotFound(err) {
			return done(err)
		}
		if err != nil || !record.GetDeletionTimestamp().IsZero() || string(record.GetUID()) != accepted["recordUID"] {
			delete(run, "authorization")
			delete(run, "grant")
			run["cancelling"] = true
			return again(r.report(ctx, o, "ReconcileBlocked", "DecisionChanged", req.Workflow, values))
		}
	}
	if w.Approval != nil && w.Approval.ExpiresAt.Before(end) {
		end = w.Approval.ExpiresAt
	}
	if !end.After(now.Add(2*time.Second)) || w.UID == "" {
		delete(run, "authorization")
		delete(run, "grant")
		run["cancelling"] = true
		return again(r.report(ctx, o, "ReconcileBlocked", "GrantExpired", req.Workflow, values))
	}
	spec := execengine.RequestSpec(req, w.UID)
	spec["authorization"] = w.Authorization
	grant := obj(run["grant"])
	until, _ := time.Parse(time.RFC3339Nano, str(grant["expiresAt"]))
	if grant["policy"] != policy || grant["token"] != w.Authorization || !until.After(now) || until.After(end) {
		expiry := end.Format(time.RFC3339Nano)
		grant = M{"token": w.Authorization, "policy": policy, "expiresAt": expiry, "id": intentDigest([]any{spec, policy, expiry, o.GetResourceVersion()})}
		run["authorization"], run["phase"], run["grant"] = w.Authorization, "AuthorizationRequested", grant
		return again(r.report(ctx, o, "Reconciling", "AuthorizationRequested", req.Workflow, values))
	}
	claim := execengine.Object("IaCStackClaim")
	err := r.Reader.Get(ctx, client.ObjectKey{Namespace: o.GetNamespace(), Name: "claim-" + req.Workflow}, claim)
	if apierrors.IsNotFound(err) {
		return ctrl.Result{RequeueAfter: until.Sub(now)}, nil
	}
	if err != nil {
		return done(err)
	}
	spec["grantID"] = grant["id"]
	now = r.clock()
	if periodic(run) && policy != "" {
		if open, _ := r.Windows.scoped(o.GetNamespace()).evaluate(now); !open {
			return r.deferWindow(ctx, o, run, values)
		}
	}
	if claim.GetUID() == "" || !claim.GetDeletionTimestamp().IsZero() || !equal(spec, claim.Object["spec"]) || !now.Add(2*time.Second).Before(until) {
		delete(run, "authorization")
		delete(run, "grant")
		run["cancelling"] = true
		return again(r.report(ctx, o, "ReconcileBlocked", "ClaimRejected", req.Workflow, values))
	}
	values["claim"] = M{"workflow": req.Workflow, "workflowUID": w.UID, "intentHash": req.IntentHash, "authorization": w.Authorization, "grantID": grant["id"], "uid": string(claim.GetUID()), "acceptedAt": now.Format(time.RFC3339Nano)}
	run["phase"] = "Applying"
	return done(r.report(ctx, o, "Reconciling", "Applying", req.Workflow, values))
}

func (r *Reconciler) deferWindow(ctx context.Context, o *unstructured.Unstructured, run, values M) (ctrl.Result, error) {
	delete(run, "authorization")
	delete(run, "grant")
	rules := r.Windows.scoped(o.GetNamespace())
	run["windowPolicy"] = intentDigest(rules)
	_, edge := rules.evaluate(r.clock())
	if at, _ := rules.nextOpen(edge); !at.IsZero() {
		run["nextAllowedWindow"] = at.UTC().Format(time.RFC3339)
	}
	run["cancelling"], run["windowDeferred"], run["drift"], run["phase"] = true, true, true, "Waiting"
	return again(r.report(ctx, o, "ExecutionWaiting", windowWait, str(run["workflow"]), values))
}
