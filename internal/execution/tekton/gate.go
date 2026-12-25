package tekton

import (
	"context"
	"fmt"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"
)

func validTimeout(spec M) bool {
	if spec["timeout"] == nil {
		return true
	}
	d, err := time.ParseDuration(str(spec["timeout"]))
	return err == nil && d > 0
}

// The adapter creates a PipelineRun with a finite pipeline timeout. Use
// creation as a conservative lower bound when Tekton has no startTime yet.
func parentDeadline(pr *Object) time.Time {
	start := pr.GetCreationTimestamp().Time
	if t, err := time.Parse(time.RFC3339Nano, str(obj(pr.Object["status"])["startTime"])); err == nil {
		start = t
	}
	limits := obj(obj(pr.Object["spec"])["timeouts"])
	end := start.Add(26 * time.Hour)
	for _, key := range []string{"pipeline", "tasks"} {
		if limits[key] == nil {
			continue
		}
		d, err := time.ParseDuration(str(limits[key]))
		if err != nil || d <= 0 {
			return start
		}
		if t := start.Add(d); t.Before(end) {
			end = t
		}
	}
	return end
}

func deadline(pr, gate *Object, expiry time.Time) time.Time {
	if !pr.GetCreationTimestamp().Time.IsZero() {
		if t := parentDeadline(pr); t.Before(expiry) {
			expiry = t
		}
	}
	if d, err := time.ParseDuration(str(obj(gate.Object["spec"])["timeout"])); err == nil && d > 0 {
		t := gate.GetCreationTimestamp().Add(d)
		if t.Before(expiry) {
			return t
		}
	}
	return expiry
}

func (a *Adapter) update(ctx context.Context, gate *Object, state, reason, plan string, now time.Time) error {
	if State(gate) == "True" || State(gate) == "False" {
		return nil
	}
	stamp := now.UTC().Format(time.RFC3339Nano)
	status := obj(gate.Object["status"])
	if status == nil {
		status = M{}
	}
	if status["startTime"] == nil {
		status["startTime"] = stamp
	}
	status["conditions"] = []any{M{"type": "Succeeded", "status": state, "reason": reason, "lastTransitionTime": stamp}}
	if state != "Unknown" {
		status["completionTime"] = stamp
		status["results"] = []any{M{"name": "decision", "value": reason}, M{"name": "plan-id", "value": plan}, M{"name": "delivered-at", "value": stamp}}
	}
	gate.Object["status"] = status
	// The apiserver checks UID and resourceVersion on this status PUT.
	return a.Status().Update(ctx, gate)
}

// Compare the frozen unstructured intent without rounding integers via float64.
func matchesGateIntent(intent ex.Intent, frozen any) bool {
	current, err := runtime.DefaultUnstructuredConverter.ToUnstructured(&intent)
	return err == nil && wire(current) == wire(frozen)
}

// GateReconciler handles lifecycle independently of human delivery. The
// manager also routes custom run events to the stack for authorization.
type GateReconciler struct {
	Reader  client.Reader
	Resolve func(string, string) (*Adapter, error)
	Restore func(context.Context, string, string, M) (*Adapter, error)
	Watches func(string) bool
}

func (g GateReconciler) Reconcile(ctx context.Context, key reconcile.Request) (reconcile.Result, error) {
	gate := Native("CustomRun")
	if err := g.Reader.Get(ctx, key.NamespacedName, gate); err != nil {
		return reconcile.Result{}, client.IgnoreNotFound(err)
	}
	owner := metav1.GetControllerOf(gate)
	if owner == nil || owner.Kind != "PipelineRun" || !custom(obj(obj(gate.Object["spec"])["customRef"])) || State(gate) == "True" || State(gate) == "False" {
		return reconcile.Result{}, nil
	}
	pr := Native("PipelineRun")
	if err := g.Reader.Get(ctx, client.ObjectKey{Namespace: key.Namespace, Name: owner.Name}, pr); err != nil {
		return reconcile.Result{}, client.IgnoreNotFound(err)
	}
	ns, name := pr.GetAnnotations()["iacstack.io/namespace"], pr.GetAnnotations()["iacstack.io/stack"]
	if !g.Watches(ns) || name == "" || !Owned(gate, pr) {
		return reconcile.Result{}, nil
	}
	stack := ex.Object("IaCStack")
	if err := g.Reader.Get(ctx, client.ObjectKey{Namespace: ns, Name: name}, stack); err != nil {
		return reconcile.Result{}, client.IgnoreNotFound(err)
	}
	x := obj(obj(stack.Object["status"])["execution"])
	if x["workflow"] != pr.GetName() || string(stack.GetUID()) != pr.GetAnnotations()["iacstack.io/uid"] || x["finishedAt"] != nil {
		return reconcile.Result{}, nil
	}
	if x["workflowUID"] != string(pr.GetUID()) {
		return reconcile.Result{RequeueAfter: 10 * time.Second}, nil
	}
	var a *Adapter
	var err error
	if g.Restore != nil && obj(x["integration"])["registration"] != nil {
		a, err = g.Restore(ctx, str(x["workflowRef"]), ns, obj(x["integration"]))
	} else {
		a, err = g.Resolve(str(x["workflowRef"]), ns)
	}
	if err != nil || a == nil || a.Namespace != key.Namespace || wire(x["integration"]) != wire(a.Snapshot()) {
		return reconcile.Result{}, nil
	}
	p := arr(obj(pr.Object["spec"])["params"])
	if len(p) != 1 {
		return reconcile.Result{}, nil
	}
	req, err := ex.DecodeRequest([]byte(str(obj(p[0])["value"])), pr.GetName())
	if err != nil || !matchesGateIntent(req.Intent, x["intent"]) || req.IntentHash != x["intentHash"] || !a.valid(pr, req) {
		return reconcile.Result{}, nil
	}
	children, err := Children(ctx, g.Reader, pr, obj(x["children"]))
	if err != nil {
		return reconcile.Result{}, err
	}
	w, current := a.observe(req, pr, children)
	if current == nil || current.GetUID() != gate.GetUID() || w.Approval == nil || w.ContractError {
		return reconcile.Result{RequeueAfter: 15 * time.Second}, nil
	}
	now := time.Now().UTC()
	end := deadline(pr, current, w.Approval.ExpiresAt)
	switch {
	case !w.Approval.Pending || x["cancelling"] == true:
		return reconcile.Result{}, a.update(ctx, current, "False", "CustomRunCancelled", w.Approval.PlanID, now)
	case !now.Before(end):
		return reconcile.Result{}, a.update(ctx, current, "False", "CustomRunTimeout", w.Approval.PlanID, now)
	case State(current) == "":
		return reconcile.Result{}, a.update(ctx, current, "Unknown", "AwaitingDecision", w.Approval.PlanID, now)
	}
	return reconcile.Result{RequeueAfter: end.Sub(now)}, nil
}

func (a *Adapter) DeliverApproval(ctx context.Context, req ex.Request, expected ex.ApprovalGate, d ex.ApprovalDecision, _ time.Time) error {
	mismatch := fmt.Errorf("approval no longer bound to the pending CustomRun")
	pr, err := a.parent(ctx, req)
	if err != nil {
		return err
	}
	if pr == nil || !a.valid(pr, req) || req.NativeUID != expected.WorkflowUID {
		return mismatch
	}
	children, err := Children(ctx, a.Reader, pr, req.Children)
	if err != nil {
		return err
	}
	w, gate := a.observe(req, pr, children)
	if gate == nil || w.ContractError || w.Phase != ex.Waiting || w.Approval == nil || !w.Approval.Pending || wire(w.Approval) != wire(expected) || !d.ValidFor(expected, req) {
		return mismatch
	}
	if State(gate) != "Unknown" || req.Children["approval"] != string(gate.GetUID()) || req.Children["plan"] != expected.ArtifactNodeID {
		return mismatch
	}
	now := time.Now().UTC()
	if !now.Before(deadline(pr, gate, expected.ExpiresAt)) {
		return mismatch
	}
	state := "False"
	if d.Decision == "Approve" {
		state = "True"
	}
	return a.update(ctx, gate, state, d.Decision, d.PlanID, now)
}
