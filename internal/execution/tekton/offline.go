package tekton

import (
	"encoding/json"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
)

// SimulatePlan exercises the observation boundary without a client or an engine.
// Parent admission, ownership and native execution require separate evidence.
func SimulatePlan(spec M, req ex.Request) bool {
	parent, plan := Native("PipelineRun"), Native("TaskRun")
	parent.SetUID("synthetic")
	plan.SetUID("synthetic-plan")
	parent.Object["spec"] = M{"pipelineSpec": spec}
	plan.Object["spec"] = M{"serviceAccountName": "synthetic"}
	roles, ok := EvidenceTaskNames(parent)
	if !ok || roles["plan"] == "" {
		return false
	}
	s := signal{Identity: req.Identity, UID: string(parent.GetUID()), Decision: "NoChanges",
		Resolution: ex.Resolution{Reference: req.PinnedReference, Binding: req.Binding}}
	raw, err := json.Marshal(s)
	if err != nil {
		return false
	}
	success := []any{M{"type": "Succeeded", "status": "True"}}
	parent.Object["status"] = M{"conditions": success}
	values := []any{M{"name": "signal", "value": string(raw)}, M{"name": "decision", "value": s.Decision},
		M{"name": "plan-id", "value": "none"}, M{"name": "aux", "value": []any{"sample"}}}
	plan.Object["status"] = M{"conditions": success, "results": values}
	a := Adapter{}
	a.Account = "synthetic"
	children := map[string]*Object{"plan": plan}
	run, _ := a.observe(req, parent, children)
	if run.ContractError || run.Phase != ex.Succeeded || run.Result == nil || run.Result.Outcome != ex.NoChanges || run.Result.Identity != req.Identity {
		return false
	}
	plan.Object["status"] = M{"conditions": success, "results": append(values, values[0])}
	duplicate, _ := a.observe(req, parent, children)
	return duplicate.ContractError && duplicate.Result == nil
}

// LocalApprovalRef identifies the built-in CustomRun. External references need native evidence.
func LocalApprovalRef(ref M) bool { return custom(ref) }
