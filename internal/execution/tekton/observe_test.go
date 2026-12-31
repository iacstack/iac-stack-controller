package tekton

import (
	"strings"
	"testing"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/types"
)

func TestIntermediateGate(t *testing.T) {
	req := ex.Request{Identity: ex.Identity{Workflow: "job", IntentHash: strings.Repeat("a", 64)}}
	a := Adapter{Config: Config{Account: "runner"}}
	native := func(kind, uid, state string) *Object {
		o := Native(kind)
		o.SetUID(types.UID(uid))
		o.Object["spec"] = M{"serviceAccountName": "runner"}
		o.Object["status"] = M{"conditions": []any{M{"type": "Succeeded", "status": state}}}
		return o
	}
	pr, plan, gate := native("PipelineRun", "parent", "Unknown"), native("TaskRun", "plan", "True"), native("CustomRun", "gate", "Unknown")
	id := strings.Repeat("b", 64)
	request := ex.ApprovalRequest{Identity: req.Identity, PlanID: id, Artifact: "plan", ExpiresAt: time.Now().Add(time.Hour)}
	s := signal{Identity: req.Identity, UID: "parent", Resolution: ex.Resolution{Reference: "immutable", Binding: "target"}, Decision: "RequireApproval", PlanID: id, ReviewDigest: id, SecretUID: "private", Approval: &request}
	obj(plan.Object["status"])["results"] = []any{M{"name": "decision", "value": "RequireApproval"}, M{"name": "plan-id", "value": id}, M{"name": "signal", "value": wire(s)}}
	spec := obj(gate.Object["spec"])
	spec["customRef"] = M{"apiVersion": gateVersion, "kind": gateKind}
	spec["params"] = []any{M{"name": "plan-id", "value": id}}
	children := map[string]*Object{"plan": plan, "approval": gate}
	signalRow := obj(obj(plan.Object["status"])["results"].([]any)[2])
	for _, n := range []int{2699, 2700, 2701} {
		signalRow["value"] = wire(s) + strings.Repeat(" ", n-len(wire(s)))
		x, _ := a.observe(req, pr, children)
		if x.ContractError != (n > 2700) {
			t.Fatal("plan signal", n, x.ContractError)
		}
	}
	signalRow["value"] = wire(s)
	w, _ := a.observe(req, pr, children)
	if w.ContractError || w.Phase != ex.Waiting || !w.Approval.Pending || w.Authorization != "" {
		t.Fatal(w)
	}
	if publicObservation(w, gate).Approval == nil {
		t.Fatal("initialized gate was hidden")
	}
	delete(obj(gate.Object["status"]), "conditions")
	if got := publicObservation(a.observe(req, pr, children)); got.Approval != nil || got.Authorization != "" {
		t.Fatal("gate was exposed before acknowledgement")
	}
	obj(gate.Object["status"])["conditions"] = []any{M{"type": "Succeeded", "status": "True"}}
	if got, _ := a.observe(req, pr, children); !got.ContractError {
		t.Fatal("native success without delivery accepted")
	}
	obj(gate.Object["status"])["results"] = []any{M{"name": "decision", "value": "Approve"}, M{"name": "plan-id", "value": id}, M{"name": "delivered-at", "value": time.Now().Format(time.RFC3339Nano)}}
	if got, _ := a.observe(req, pr, children); got.Authorization != id || got.Phase != ex.AuthorizationRequested {
		t.Fatal(got)
	}
	obj(pr.Object["status"])["conditions"] = []any{M{"type": "Succeeded", "status": "True"}}
	if got, _ := a.observe(req, pr, children); !got.ContractError {
		t.Fatal("native success without verification")
	}
}
func TestRejectUnsafeTopology(t *testing.T) {
	plan := M{"name": "plan", "taskSpec": M{"steps": []any{M{"name": "run"}}}}
	apply := M{"name": "apply", "taskSpec": plan["taskSpec"]}
	s := M{"tasks": []any{plan, apply}}
	if !safePipeline(s) {
		t.Fatal("safe profile")
	}
	apply["retries"] = int64(1)
	if safePipeline(s) {
		t.Fatal("retry")
	}
	delete(apply, "retries")
	s["finally"] = []any{apply}
	if safePipeline(s) {
		t.Fatal("finally")
	}
}
