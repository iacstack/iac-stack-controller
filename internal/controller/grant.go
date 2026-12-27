package controller

import (
	"context"
	"regexp"
	"time"

	execengine "github.com/iacstack/iac-stack-controller/internal/execution"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

var grantDigest = regexp.MustCompile("^[a-f0-9]{64}$")

type attemptGrant struct {
	id, token, policy string
	expires           time.Time
}

func readGrant(run M) (attemptGrant, bool) {
	raw := obj(run["grant"])
	expiry, err := time.Parse(time.RFC3339Nano, str(raw["expiresAt"]))
	policy, present := raw["policy"].(string) // Empty is valid without a window.
	g := attemptGrant{str(raw["id"]), str(raw["token"]), policy, expiry}
	return g, err == nil && !expiry.IsZero() && present && (policy == "" || grantDigest.MatchString(policy)) &&
		grantDigest.MatchString(g.id) && execengine.ValidOpaque(g.token) && g.token == run["authorization"]
}

type claimState uint8

const (
	claimAbsent claimState = iota
	claimAccepted
	claimInconsistent
)

// A damaged receipt cannot be treated as an unclaimed, cancellable attempt.
// After acceptance the deadline is checked against acceptance, not wall time.
func readClaim(status, run M) claimState {
	integration := obj(run["integration"])
	managed, valid := integration["controllerClaim"].(bool)
	if _, present := integration["controllerClaim"]; present && !valid {
		return claimInconsistent
	}
	if status["claim"] == nil {
		if managed && run["phase"] == string(execengine.Applying) {
			return claimInconsistent
		}
		return claimAbsent
	}
	claim := obj(status["claim"])
	token := str(run["authorization"])
	if token == "" || claim["authorization"] != token || str(run["workflow"]) == "" || claim["workflow"] != run["workflow"] ||
		str(run["intentHash"]) == "" || claim["intentHash"] != run["intentHash"] {
		return claimInconsistent
	}
	if !managed {
		// Legacy status CAS has only the workflow, hash and token.
		if claim["grantID"] != nil || claim["uid"] != nil || claim["workflowUID"] != nil {
			return claimInconsistent
		}
		return claimAccepted
	}
	g, valid := readGrant(run)
	accepted, err := time.Parse(time.RFC3339Nano, str(claim["acceptedAt"]))
	if !valid || err != nil || accepted.IsZero() || !accepted.Before(g.expires) || claim["grantID"] != g.id ||
		!execengine.ValidOpaque(str(claim["uid"])) || !execengine.ValidOpaque(str(claim["workflowUID"])) || claim["workflowUID"] != run["workflowUID"] {
		return claimInconsistent
	}
	return claimAccepted
}

func claimed(status, run M) bool {
	return readClaim(status, run) == claimAccepted
}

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
	if !w.GrantDeadline.IsZero() && w.GrantDeadline.Before(end) {
		end = w.GrantDeadline
	}
	if !end.After(now.Add(2*time.Second)) || w.UID == "" {
		delete(run, "authorization")
		delete(run, "grant")
		run["cancelling"] = true
		return again(r.report(ctx, o, "ReconcileBlocked", "GrantExpired", req.Workflow, values))
	}
	spec := execengine.RequestSpec(req, w.UID)
	spec["authorization"] = w.Authorization
	grant, valid := readGrant(run)
	if run["grant"] != nil && !valid {
		delete(run, "authorization")
		delete(run, "grant")
		run["cancelling"] = true
		return again(r.report(ctx, o, "ReconcileBlocked", "ClaimRejected", req.Workflow, values))
	}
	until := grant.expires
	if !valid || grant.policy != policy || grant.token != w.Authorization || !until.After(now) || until.After(end) {
		expiry := end.Format(time.RFC3339Nano)
		next := M{"token": w.Authorization, "policy": policy, "expiresAt": expiry, "id": intentDigest([]any{spec, policy, expiry, o.GetResourceVersion()})}
		run["authorization"], run["phase"], run["grant"] = w.Authorization, "AuthorizationRequested", next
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
	// The existing managed claim is the point where the current controller
	// must re-observe dependency bindings. Do not resolve new values into
	// this attempt or change its review. Kubernetes does not provide a
	// multi-object CAS; the snapshot is re-read before accepting the claim.
	if len(req.Intent.InputRefs) > 0 && req.Intent.Operation == execengine.Apply {
		spec, err := specOf(o)
		if err != nil {
			return done(err)
		}
		all := stackList()
		if err := r.listFor(ctx, "claim_input_refs", all, client.InNamespace(o.GetNamespace())); err != nil {
			return done(err)
		}
		declared, err := Intent(o)
		effective, resolveErr := materializeInputIntent(o, spec, declared, all.Items)
		if err != nil || resolveErr != nil || dependencyReason(all.Items, o, spec, "apply") != "" || !frozenReferenceInputsMatch(obj(run["intent"]), effective) {
			delete(run, "authorization")
			delete(run, "grant")
			run["cancelling"] = true
			return again(r.report(ctx, o, "ReconcileBlocked", "OutputReferenceChanged", req.Workflow, values))
		}
	}
	spec["grantID"] = grant.id
	now = r.clock()
	if periodic(run) && policy != "" {
		if open, _ := r.Windows.scoped(o.GetNamespace()).evaluate(now); !open {
			return r.deferWindow(ctx, o, run, values)
		}
	}
	if !execengine.ValidOpaque(string(claim.GetUID())) || !claim.GetDeletionTimestamp().IsZero() || !equal(spec, claim.Object["spec"]) || !now.Add(2*time.Second).Before(until) {
		delete(run, "authorization")
		delete(run, "grant")
		run["cancelling"] = true
		return again(r.report(ctx, o, "ReconcileBlocked", "ClaimRejected", req.Workflow, values))
	}
	values["claim"] = M{"workflow": req.Workflow, "workflowUID": w.UID, "intentHash": req.IntentHash, "authorization": w.Authorization, "grantID": grant.id, "uid": string(claim.GetUID()), "acceptedAt": now.Format(time.RFC3339Nano)}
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
