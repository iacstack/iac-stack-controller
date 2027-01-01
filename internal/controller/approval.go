package controller

import (
	"context"
	"encoding/json"
	"fmt"
	"time"

	beta "github.com/iacstack/iac-stack-controller/api/v1beta1"
	execengine "github.com/iacstack/iac-stack-controller/internal/execution"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

func ApprovalObject() *unstructured.Unstructured {
	o := &unstructured.Unstructured{}
	o.SetGroupVersionKind(beta.GroupVersion.WithKind("IaCStackApproval"))
	return o
}

// reconcileApproval only runs for a current, valid execution. Reservation and
// technical authorization use the same Stack resourceVersion boundary.
func (r *Reconciler) reconcileApproval(ctx context.Context, stack *unstructured.Unstructured, run M,
	engine execengine.Engine, req execengine.Request, w *execengine.Run) (bool, ctrl.Result, error) {
	gate := w.Approval
	now := r.clock()
	if w.ApprovalExpected {
		run["approvalExpected"] = true
	}
	if gate == nil {
		return false, ctrl.Result{}, nil
	}
	wire, err := json.Marshal(gate)
	if err != nil {
		return true, ctrl.Result{}, err
	}
	var public M
	if err := json.Unmarshal(wire, &public); err != nil {
		return true, ctrl.Result{}, err
	}
	name := gate.RecordName(req.Intent.UID)
	public["recordName"] = name
	if prev := obj(run["approval"]); len(prev) > 0 && (prev["preview"] != nil || gate.Preview != nil) {
		old := copyMap(prev)
		fresh := copyMap(public)
		delete(old, "pending")
		delete(fresh, "pending")
		if !equal(old, fresh) {
			run["invalidContract"] = true
			run["cancelling"] = true
			delete(run, "authorization")
			return true, ctrl.Result{Requeue: true}, r.report(ctx, stack, "ReconcileBlocked", "InvalidExecutionContract", "Review binding changed.", M{"execution": run})
		}
	}
	run["approval"] = public
	if !gate.Pending {
		switch {
		case matchesApproval(run, gate, gate.Delivered):
			run["approvalState"] = "Delivered"
			if !gate.DeliveredAt.IsZero() {
				run["approvalDeliveredAt"] = gate.DeliveredAt.UTC().Format(time.RFC3339Nano)
			}
		case !now.Before(gate.ExpiresAt):
			run["approvalState"] = "Expired"
		default:
			run["approvalState"] = "Closed"
		}
		return false, ctrl.Result{}, nil
	}
	if !now.Before(gate.ExpiresAt) {
		run["approvalState"] = "Expired"
		return false, ctrl.Result{}, nil // The native gate defaults to Reject.
	}

	readAgain := ctrl.Result{RequeueAfter: min(gate.ExpiresAt.Sub(now), 3*time.Second)}
	if readAgain.RequeueAfter <= 0 {
		readAgain.RequeueAfter = time.Second
	}
	wait := func(reason, message string) (bool, ctrl.Result, error) {
		return true, readAgain, r.report(ctx, stack, "ExecutionWaiting", reason, message, M{"execution": run})
	}
	run["phase"] = string(execengine.Waiting)
	delete(run, "authorization")
	record := ApprovalObject()
	err = r.Reader.Get(ctx, client.ObjectKey{Namespace: stack.GetNamespace(), Name: name}, record)
	if apierrors.IsNotFound(err) {
		run["approvalState"] = "Pending"
		return wait("Waiting", "Human decision required for the recorded plan.")
	}
	if err != nil {
		return true, ctrl.Result{}, err
	}

	var d execengine.ApprovalDecision
	if err := runtime.DefaultUnstructuredConverter.FromUnstructured(obj(record.Object["spec"]), &d); err != nil ||
		!d.ValidFor(*gate, req) || record.GetUID() == "" || !record.GetDeletionTimestamp().IsZero() {
		run["approvalState"] = "InvalidDecision"
		return wait("Waiting", "Decision does not match the pending gate or required fields.")
	}
	accepted := obj(run["acceptedApproval"])
	if len(accepted) == 0 {
		run["acceptedApproval"] = M{"recordUID": string(record.GetUID()), "recordName": name, "planID": d.PlanID,
			"nodeID": d.NodeID, "workflowUID": d.WorkflowUID, "decision": d.Decision}
		if gate.Preview != nil {
			obj(run["acceptedApproval"])["reviewDigest"] = gate.Preview.Digest
		}
		run["approvalState"] = "Accepted"
		return wait("Waiting", "Decision recorded. Delivering it to the workflow.")
	}
	if !matchesApproval(run, gate, d.Decision) || accepted["recordUID"] != string(record.GetUID()) {
		run["approvalState"] = "DecisionChanged"
		return wait("Waiting", "The original decision was replaced. A new plan is required.")
	}
	adapter, ok := engine.(execengine.ApprovalEngine)
	if !ok {
		return true, ctrl.Result{}, fmt.Errorf("configured integration cannot deliver approval")
	}
	// Reconciliation rechecks the stack's current intent before entering this
	// method. Delivery rechecks the Workflow and uses atomic patch tests. If a
	// stack change races with delivery, the existing technical claim still
	// rejects a stale generation before Apply.
	live := stackObject()
	if err = r.Reader.Get(ctx, client.ObjectKeyFromObject(stack), live); err != nil {
		return true, ctrl.Result{}, err
	}
	now = r.clock()
	if live.GetResourceVersion() != stack.GetResourceVersion() || live.GetUID() != stack.GetUID() || execengine.ReviewBinding(live, run, now)["state"] != "Current" {
		return true, readAgain, nil
	}
	err = adapter.DeliverApproval(ctx, req, *gate, d, now)
	return true, readAgain, err
}

func matchesApproval(run M, gate *execengine.ApprovalGate, decision string) bool {
	a := obj(run["acceptedApproval"])
	return gate != nil && (gate.Preview == nil && a["reviewDigest"] == nil || gate.Preview != nil && gate.Preview.Digest == a["reviewDigest"]) && a["workflowUID"] == gate.WorkflowUID && a["nodeID"] == gate.NodeID &&
		a["planID"] == gate.PlanID && a["decision"] == decision
}

func canAuthorizeApproval(run M, w *execengine.Run) bool {
	if !w.ApprovalExpected && !yes(run["approvalExpected"]) {
		return true
	}
	return matchesApproval(run, w.Approval, "Approve") && !w.Approval.Pending &&
		w.Approval.Delivered == "Approve" && !w.Approval.DeliveredAt.IsZero() &&
		w.Approval.DeliveredAt.Before(w.Approval.ExpiresAt) && w.Approval.PlanID == w.Authorization
}
