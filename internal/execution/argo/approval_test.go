package argo

import (
	"context"
	"encoding/json"
	"strings"
	"testing"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/runtime"
	"sigs.k8s.io/controller-runtime/pkg/client/fake"
)

func TestDeliverApprovalPatchesExactlyOneNode(t *testing.T) {
	ctx := context.Background()
	cl := fake.NewClientBuilder().WithScheme(runtime.NewScheme()).Build()
	a := &Adapter{Client: cl, Reader: cl, Config: testConfig()}
	a.Config.Parameters.Output.ApprovalRequest = "approval-request"
	req := testRequest()
	w, err := a.body(req)
	if err != nil {
		t.Fatal(err)
	}
	w.SetUID("origin-uid")
	now := time.Now().UTC().Truncate(time.Second)
	ann := execution.ApprovalRequest{Identity: req.Identity, PlanID: strings.Repeat("a", 64), Artifact: "approved-plan", ExpiresAt: now.Add(time.Hour), Required: []string{"chg"}}
	raw, _ := json.Marshal(ann)
	w.Object["status"] = M{
		"outputs": M{"parameters": []any{M{"name": "approval-request", "value": string(raw)}}},
		"nodes": M{
			"exact": M{"type": "Suspend", "phase": "Running", "inputs": M{"parameters": []any{M{"name": execution.ApprovalParameter, "value": string(raw)}}},
				"outputs": M{"parameters": []any{M{"name": "approval", "valueFrom": M{"supplied": M{}}}, M{"name": "chg", "valueFrom": M{"supplied": M{}}}}}},
			"same-display-name": M{"type": "Suspend", "phase": "Running"},
			"plan":              M{"type": "Pod", "phase": "Succeeded", "outputs": M{"artifacts": []any{M{"name": "approved-plan"}}}},
		},
	}
	if err := cl.Create(ctx, w); err != nil {
		t.Fatal(err)
	}
	g, expected, err := approvalGate(w, "approval-request", req)
	if err != nil || !expected || g == nil || g.ArtifactNodeID != "plan" {
		t.Fatalf("gate=%+v expected=%v err=%v", g, expected, err)
	}
	d := execution.ApprovalDecision{Stack: req.Intent.Stack, StackUID: req.Intent.UID, WorkflowUID: g.WorkflowUID, NodeID: g.NodeID, PlanID: g.PlanID,
		Decision: "Approve", Fields: map[string]string{"chg": "CHG123"}}
	if err := a.DeliverApproval(ctx, req, *g, d, g.ExpiresAt); err == nil {
		t.Fatal("expired approval accepted")
	}
	wrong := d
	wrong.NodeID = "same-display-name"
	if err := a.DeliverApproval(ctx, req, *g, wrong, now); err == nil {
		t.Fatal("wrong gate accepted")
	}
	if err := a.DeliverApproval(ctx, req, *g, d, now); err != nil {
		t.Fatal(err)
	}
	got, err := a.Raw(ctx, req.Workflow)
	if err != nil {
		t.Fatal(err)
	}
	finished, _, err := approvalGate(got, "approval-request", req)
	if err != nil || finished == nil || finished.Pending || finished.Delivered != "Approve" || !finished.DeliveredAt.Equal(now) {
		t.Fatalf("gate=%+v err=%v", finished, err)
	}
	if obj(obj(obj(got.Object["status"])["nodes"])["same-display-name"])["phase"] != "Running" {
		t.Fatal("changed unrelated gate")
	}
	if err := a.DeliverApproval(ctx, req, *g, d, now); err == nil {
		t.Fatal("duplicate delivery succeeded")
	}
}
