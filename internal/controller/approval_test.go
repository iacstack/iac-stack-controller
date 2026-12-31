package controller

import (
	"context"
	"encoding/json"
	"strings"
	"testing"
	"time"

	execengine "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

func TestManagedApprovalResumesOnlyExactGate(t *testing.T) {
	t.Run("exact", func(t *testing.T) { testManagedGate(t, false, false) })
	t.Run("typed-change", func(t *testing.T) { testManagedGate(t, true, false) })
	t.Run("deletion", func(t *testing.T) { testManagedGate(t, false, true) })
}

func testManagedGate(t *testing.T, stale, deleting bool) {
	r, _ := fixture(t)
	change(t, r, "inputs", M{"enabled": false})
	a := r.Engines[r.DefaultWorkflow].(*argo.Adapter)
	a.Config.Parameters.Output.ApprovalRequest = "approval-request"
	if deleting {
		change(t, r, "lifecycle", M{"deletionPolicy": "Destroy"})
		tick(t, r, 1) // install finalizer before deletion
		if err := r.Delete(context.Background(), getStack(t, r)); err != nil {
			t.Fatal(err)
		}
	}
	tick(t, r, 4)
	ctx := context.Background()
	w := current(t, r)
	// The fake client does not allocate UIDs or support arbitrary status
	// patches on resources explicitly configured with a status subresource.
	// Argo's Workflow CRD uses a regular update/patch for workflow status.
	raw := w.DeepCopy()
	if err := r.Delete(ctx, w); err != nil {
		t.Fatal(err)
	}
	raw.SetResourceVersion("")
	raw.SetUID("workflow-uid")
	run := getRun(t, r)
	token := strings.Repeat("a", 64)
	req, err := requestFor(run)
	if err != nil {
		t.Fatal(err)
	}
	gate := execengine.ApprovalRequest{Identity: req.Identity, PlanID: token, Artifact: "review", ExpiresAt: fixed.Add(time.Hour), Required: []string{"chg"}}
	rawGate, _ := json.Marshal(gate)
	src, _ := json.Marshal(execengine.ResolvedSource{Identity: req.Identity, Resolution: execengine.Resolution{Reference: "immutable", Binding: "target"}})
	state, _ := json.Marshal(execengine.Progress{Identity: req.Identity, Phase: execengine.Waiting})
	raw.Object["status"] = M{"phase": "Running", "outputs": M{"parameters": []any{
		M{"name": a.Config.Parameters.Output.ResolvedSource, "value": string(src)},
		M{"name": a.Config.Parameters.Output.State, "value": string(state)},
		M{"name": "approval-request", "value": string(rawGate)},
	}}, "nodes": M{
		"plan-42": M{"type": "Pod", "phase": "Succeeded", "outputs": M{"artifacts": []any{M{"name": "review"}}}},
		"gate-42": M{"type": "Suspend", "phase": "Running", "inputs": M{"parameters": []any{M{"name": execengine.ApprovalParameter, "value": string(rawGate)}}},
			"outputs": M{"parameters": []any{M{"name": "approval", "valueFrom": M{"supplied": M{}}}, M{"name": "chg", "valueFrom": M{"supplied": M{}}}}}},
		"other": M{"type": "Suspend", "phase": "Running"},
	}}
	status := raw.Object["status"]
	if err := r.Create(ctx, raw); err != nil {
		t.Fatal(err)
	}
	raw.Object["status"] = status
	if err := r.Status().Update(ctx, raw); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 1)
	observed := getRun(t, r)
	if b := obj(observed["reviewBinding"]); b["state"] != "Current" || b["planID"] != token {
		t.Fatalf("binding: %v", b)
	}
	live := getStack(t, r)
	if view := obj(obj(live.Object["status"])["summary"]); view["approval"] != "Pending" || view["nextAction"] != "Review plan" {
		t.Fatal(view)
	}
	if !execengine.ReviewAvailable(live, observed, fixed) || execengine.ReviewAvailable(live, observed, fixed.Add(time.Hour)) {
		t.Fatal("review deadline")
	}
	if deleting {
		legacy := copyMap(observed)
		delete(legacy, "reviewBinding")
		if execengine.ReviewAvailable(live, legacy, fixed) {
			t.Fatal("deletion review allowed without a projected binding")
		}
		other := live.DeepCopy()
		other.SetDeletionTimestamp(nil)
		if execengine.ReviewAvailable(other, observed, fixed) {
			t.Fatal("teardown review on a stack without a deletion timestamp")
		}
		for label, edit := range map[string]func(M){
			"missing snapshot": func(o M) { delete(obj(o["status"]), "deletionIntent") },
			"changed snapshot": func(o M) { obj(obj(obj(o["status"])["deletionIntent"])["inputs"])["enabled"] = "false" },
			"retain":           func(o M) { obj(obj(o["spec"])["lifecycle"])["deletionPolicy"] = "Retain" },
			"suspended":        func(o M) { obj(o["spec"])["suspend"] = true },
		} {
			other := live.DeepCopy()
			edit(other.Object)
			if execengine.ReviewAvailable(other, observed, fixed) || execengine.ReviewBinding(other, observed, fixed)["state"] == "Current" {
				t.Fatalf("deletion review allowed with %s", label)
			}
		}
	} else {
		other := live.DeepCopy()
		other.SetDeletionTimestamp(&metav1.Time{Time: fixed})
		if execengine.ReviewAvailable(other, observed, fixed) || execengine.ReviewBinding(other, observed, fixed)["state"] == "Current" {
			t.Fatal("deletion preserved a pending apply review")
		}
	}
	live.SetUID("replacement")
	if execengine.ReviewAvailable(live, observed, fixed) {
		t.Fatal("wrong target")
	}
	approval := obj(observed["approval"])
	if approval["planID"] != token || approval["workflow"] != req.Workflow || approval["nodeID"] != "gate-42" || approval["artifactNodeID"] != "plan-42" || observed["approvalState"] != "Pending" {
		t.Fatal(observed)
	}
	app := ApprovalObject()
	app.SetName(str(approval["recordName"]))
	app.SetNamespace(r.StackNamespace)
	app.SetUID("approval-uid")
	app.Object["spec"] = M{"stack": name, "stackUID": req.Intent.UID, "workflowUID": "workflow-uid", "nodeID": "gate-42",
		"planID": strings.Repeat("b", 64), "decision": "Approve", "fields": M{"chg": "CHG001"}}
	if err := r.Create(ctx, app); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 1)
	if getRun(t, r)["approvalState"] != "InvalidDecision" {
		t.Fatal(getRun(t, r))
	}
	if err := r.Delete(ctx, app); err != nil {
		t.Fatal(err)
	}
	app.SetResourceVersion("")
	app.SetUID("valid-approval-uid")
	obj(app.Object["spec"])["planID"] = token
	if err := r.Create(ctx, app); err != nil {
		t.Fatal(err)
	}
	if stale {
		change(t, r, "inputs", M{"enabled": "false"})
		tick(t, r, 1)
		now := getRun(t, r)
		if now["approvalState"] == "Accepted" || now["acceptedApproval"] != nil || now["authorization"] != nil || obj(getStack(t, r).Object["status"])["claim"] != nil {
			t.Fatal("stale decision accepted after type-only edit")
		}
		if err := r.Get(ctx, client.ObjectKeyFromObject(raw), raw); err != nil {
			t.Fatal(err)
		}
		if obj(obj(obj(raw.Object["status"])["nodes"])["gate-42"])["phase"] == "Succeeded" {
			t.Fatal("stale gate resumed")
		}
		return
	}
	tick(t, r, 1)
	if view := obj(obj(getStack(t, r).Object["status"])["summary"]); view["approval"] != "Approved" || view["delivery"] != "Pending" || view["authorization"] != "NotRequested" || view["nextAction"] == "Review plan" {
		t.Fatal(view)
	}
	if getRun(t, r)["approvalState"] != "Accepted" || getRun(t, r)["authorization"] != nil {
		t.Fatal(getRun(t, r))
	}
	if err := r.Get(ctx, client.ObjectKeyFromObject(raw), raw); err != nil {
		t.Fatal(err)
	}
	if obj(obj(obj(raw.Object["status"])["nodes"])["other"])["phase"] != "Running" {
		t.Fatal("unrelated gate changed")
	}
}

func TestApprovalGrantRejectsResumeWithoutDecisionAndExpiredDelivery(t *testing.T) {
	id := strings.Repeat("a", 64)
	g := &execengine.ApprovalGate{ApprovalRequest: execengine.ApprovalRequest{PlanID: id, ExpiresAt: fixed.Add(time.Minute)},
		WorkflowUID: "uid", NodeID: "node", Delivered: "Approve", DeliveredAt: fixed, Pending: false}
	w := &execengine.Run{ApprovalExpected: true, Approval: g, Authorization: id}
	if canAuthorizeApproval(M{}, w) {
		t.Fatal("native resume bypassed the managed gate")
	}
	run := M{"acceptedApproval": M{"workflowUID": "uid", "nodeID": "node", "decision": "Approve", "planID": id}}
	if !canAuthorizeApproval(run, w) {
		t.Fatal("valid approval was rejected")
	}
	g.DeliveredAt = g.ExpiresAt
	if canAuthorizeApproval(run, w) {
		t.Fatal("expired delivery granted technical authorization")
	}
}
