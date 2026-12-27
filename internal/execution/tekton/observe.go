package tekton

import (
	"context"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
)

func State(o *Object) string {
	if o == nil {
		return ""
	}
	state := ""
	for _, v := range arr(obj(o.Object["status"])["conditions"]) {
		if obj(v)["type"] == "Succeeded" {
			if state != "" {
				return "Invalid"
			}
			state = str(obj(v)["status"])
			if state != "True" && state != "False" && state != "Unknown" {
				return "Invalid"
			}
		}
	}
	return state
}
func results(o *Object, required ...string) map[string]string {
	out := map[string]string{}
	for _, v := range arr(obj(o.Object["status"])["results"]) {
		k, value := str(obj(v)["name"]), str(obj(v)["value"])
		if _, ok := out[k]; ok || k == "" {
			return nil
		}
		out[k] = value
	}
	for _, k := range required {
		if out[k] == "" {
			return nil
		}
	}
	return out
}

type signal struct {
	ex.Identity
	UID string `json:"uid"`
	ex.Resolution
	Decision      string                   `json:"decision"`
	Drift         bool                     `json:"drift,omitempty"`
	PlanID        string                   `json:"planID,omitempty"`
	ReviewDigest  string                   `json:"reviewDigest,omitempty"`
	SecretUID     string                   `json:"secretUID,omitempty"`
	Approval      *ex.ApprovalRequest      `json:"approval,omitempty"`
	OutputValues  *ex.OutputValues         `json:"outputValues,omitempty"`
	ExecutionData *ex.ExecutionDataReceipt `json:"executionData,omitempty"`
}

func (a *Adapter) Get(ctx context.Context, req ex.Request) (*ex.Run, error) {
	pr, err := a.parent(ctx, req)
	if err != nil || pr == nil {
		return nil, err
	}
	if !a.valid(pr, req) {
		return &ex.Run{}, nil
	}
	children, err := Children(ctx, a.Reader, pr, req.Children)
	if err != nil {
		return nil, err
	}
	run, gate := a.observe(req, pr, children)
	if run.Phase == ex.Failed && !run.ContractError {
		run.Failure = failedTask(run.UID, children)
	}
	return publicObservation(run, gate), nil
}

// Children has already verified the controlling owner and pinned TaskRun UID.
// One terminated step can be identified without guessing a container.
func failedTask(uid string, children map[string]*Object) *ex.StepFailure {
	var failure *ex.StepFailure
	for role, task := range children {
		if State(task) != "False" {
			continue
		}
		if failure != nil || (role != "plan" && role != "apply") || task.GetKind() != "TaskRun" {
			return nil
		}
		status := obj(task.Object["status"])
		steps := arr(status["steps"])
		if len(steps) != 1 || str(obj(steps[0])["name"]) == "" || obj(steps[0])["container"] != "step-"+str(obj(steps[0])["name"]) || str(status["podName"]) == "" {
			return nil
		}
		terminated := obj(obj(steps[0])["terminated"])
		code, ok := terminated["exitCode"].(int64)
		if !ok {
			return nil
		}
		failure = &ex.StepFailure{FailedStep: role, FailedNodeID: string(task.GetUID()), FailureWorkflowUID: uid, ExitCode: &code}
		if !failure.ValidFor(uid) {
			return nil
		}
	}
	return failure
}

func publicObservation(run *ex.Run, gate *Object) *ex.Run {
	// The CustomRun controller must acknowledge the gate before exposing a
	// decision. The CLI and DeliverApproval both require an initialized gate.
	if gate != nil && run.Approval != nil && run.Approval.Pending && State(gate) != "Unknown" {
		run.Approval = nil
	}
	return run
}

func (a *Adapter) observe(req ex.Request, pr *Object, children map[string]*Object) (*ex.Run, *Object) {
	uid := string(pr.GetUID())
	run := &ex.Run{Valid: true, UID: uid, Phase: ex.Running, Children: M{}}
	native := State(pr)
	terminal := native == "True" || native == "False"
	bad := func() (*ex.Run, *Object) {
		run.ContractError = true
		if terminal {
			run.Phase = ex.Blocked
		}
		return run, nil
	}
	layout, _ := pipelineRoles(pr) // Get and gate paths already checked the pinned parent.
	if children == nil || native == "Invalid" {
		return bad()
	}
	for role, child := range children {
		spec := obj(child.Object["spec"])
		if role != "approval" && (spec["taskRef"] != nil || spec["retries"] != nil && wire(spec["retries"]) != "0") {
			return bad()
		}
		if spec["serviceAccountName"] != a.Account || State(child) == "Invalid" || len(arr(obj(child.Object["status"])["retriesStatus"])) > 0 {
			return bad()
		}
		run.Children[role] = string(child.GetUID())
	}
	plan, gate, apply := children["plan"], children["approval"], children["apply"]
	cancelled := str(obj(pr.Object["spec"])["status"]) != "" || !pr.GetDeletionTimestamp().IsZero()
	if native == "False" {
		run.Phase = ex.Failed
		if cancelled {
			run.Phase = ex.Cancelled
		}
	}
	if State(plan) != "True" {
		if native == "True" || gate != nil || apply != nil {
			return bad()
		}
		return run, nil
	}
	data := results(plan, "signal", "decision", "plan-id")
	var s signal
	if len(data["signal"]) > 2700 || !ex.DecodeOutput(data["signal"], &s) || s.Identity != req.Identity || s.UID != uid || !req.AcceptsResolution(s.Resolution) || data["decision"] != s.Decision {
		return bad()
	}
	run.Resolution = &s.Resolution
	run.Progress = &ex.Progress{Identity: req.Identity, Phase: ex.Running, DriftDetected: s.Drift}
	if s.Decision == "Deny" || s.Decision == "NoChanges" {
		if gate != nil || apply != nil || s.Approval != nil || s.PlanID != "" || s.Decision == "NoChanges" && req.Intent.Operation != ex.Apply || s.ReviewDigest != "" || s.SecretUID != "" || data["plan-id"] != "none" {
			return bad()
		}
		if terminal && cancelled {
			run.Phase = ex.Cancelled
		}
		if terminal && !cancelled {
			if s.Decision == "Deny" {
				run.Phase = ex.Blocked
				run.Result = &ex.Result{Identity: req.Identity, Outcome: ex.OutcomeBlocked, ExecutionData: s.ExecutionData}
			} else if native == "True" {
				run.Phase = ex.Succeeded
				run.Result = &ex.Result{Identity: req.Identity, Outcome: ex.NoChanges, OutputValues: s.OutputValues, ExecutionData: s.ExecutionData}
			}
		}
		return run, nil
	}
	if !digest.MatchString(s.PlanID) || !digest.MatchString(s.ReviewDigest) || !ex.ValidOpaque(s.SecretUID) || data["plan-id"] != s.PlanID {
		return bad()
	}
	if layout.explicit {
		if layout.byRole["apply"] == "" {
			return bad()
		}
		if apply != nil {
			p, ok := taskParams(obj(apply.Object["spec"])["params"])
			if !ok || p["plan-id"] != s.PlanID {
				return bad()
			}
		}
	}
	run.Review = M{"uid": s.SecretUID, "digest": s.ReviewDigest, "planID": s.PlanID, "taskUID": string(plan.GetUID())}
	switch s.Decision {
	case "RequireApproval":
		run.ApprovalExpected = true
		if layout.explicit && layout.byRole["approval"] == "" {
			return bad()
		}
		if s.Approval == nil || !s.Approval.Valid(req.Identity) || s.Approval.PlanID != s.PlanID || s.Approval.Artifact != "plan" {
			return bad()
		}
		if p := s.Approval.Preview; a.ReviewDigest && p == nil || p != nil && (p.WorkflowUID != uid || p.Digest != s.ReviewDigest) {
			return bad()
		}
		if gate == nil {
			if native == "True" || apply != nil {
				return bad()
			}
			return run, nil
		}
		spec := obj(gate.Object["spec"])
		p, ok := taskParams(spec["params"])
		expected := M{"plan-id": s.PlanID}
		if layout.explicit {
			expected[roleParam] = "v1.approval"
		}
		if !ok || !custom(obj(spec["customRef"])) || spec["customSpec"] != nil || wire(p) != wire(expected) || retries(spec) {
			return bad()
		}
		g := &ex.ApprovalGate{ApprovalRequest: *s.Approval, WorkflowUID: uid, NodeID: string(gate.GetUID()), ArtifactNodeID: string(plan.GetUID())}
		run.Approval = g
		switch State(gate) {
		case "True":
			delivery := results(gate, "plan-id", "decision", "delivered-at")
			g.DeliveredAt, _ = time.Parse(time.RFC3339Nano, delivery["delivered-at"])
			if delivery["plan-id"] != s.PlanID || delivery["decision"] != "Approve" || g.DeliveredAt.IsZero() || !g.DeliveredAt.Before(deadline(pr, gate, g.ExpiresAt)) || str(spec["status"]) != "" {
				return bad()
			}
			g.Delivered = "Approve"
			run.GrantDeadline = deadline(pr, gate, g.ExpiresAt)
		case "False":
			if apply != nil || native == "True" {
				return bad()
			}
			if terminal {
				run.Phase = ex.Blocked
			}
			return run, gate
		default:
			if apply != nil || native == "True" {
				return bad()
			}
			g.Pending = !cancelled && str(spec["status"]) == ""
			if !terminal {
				run.Phase = ex.Waiting
			}
			return run, gate
		}
	case "Allow":
		if gate != nil || s.Approval != nil {
			return bad()
		}
	default:
		return bad()
	}
	if cancelled {
		if terminal {
			run.Phase = ex.Cancelled
		}
		return run, gate
	}
	if layout.explicit && apply == nil {
		if native == "True" {
			return bad()
		}
		return run, gate // No grant while auxiliary tasks or a branch are still deciding.
	}
	run.Authorization = s.PlanID
	if !terminal {
		if layout.explicit && (native != "Unknown" || State(apply) != "Unknown" || str(obj(apply.Object["spec"])["status"]) != "") {
			return run, gate
		}
		if run.GrantDeadline.IsZero() && !pr.GetCreationTimestamp().Time.IsZero() {
			run.GrantDeadline = parentDeadline(pr)
		}
		run.Phase = ex.AuthorizationRequested
		return run, gate
	}
	if native == "True" {
		var result ex.Result
		if State(apply) != "True" || !ex.DecodeOutput(results(apply, "result")["result"], &result) || result.Identity != req.Identity || result.Outcome != ex.Verified || !ex.ValidDiagnostics(result.Diagnostics) {
			return bad()
		}
		run.Phase = ex.Succeeded
		run.Result = &result
	}
	return run, gate
}
