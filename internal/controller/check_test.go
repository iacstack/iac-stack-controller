package controller

import (
	"context"
	"strings"
	"testing"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

func TestVerifiedOutputDispatch(t *testing.T) {
	ctx := context.Background()
	r, parent := fixture(t)
	child := parent.DeepCopy()
	child.SetName("consumer")
	child.SetUID("child-uid")
	child.SetResourceVersion("")
	obj(child.Object["spec"])["dependsOn"] = []any{M{"name": name, "checkOnOutputChange": true}}
	if err := r.Create(ctx, child); err != nil {
		t.Fatal(err)
	}
	d, _ := Intent(parent)
	run := execution(d, M{}, "GitOps", 0)
	run["workflowUID"], run["workflowRef"], run["reason"], run["closure"] = "native", r.DefaultWorkflow, "Verified", "Confirmed"
	status := M{"execution": run, "conditions": []any{M{"type": "Ready", "status": "True", "observedGeneration": int64(1)}}}
	parent.Object["status"] = status
	outputs := &ex.OutputEvidence{Version: "v1", SHA256: strings.Repeat("a", 64), WorkflowUID: "native"}
	w := &ex.Run{UID: "native", Result: &ex.Result{Outcome: ex.Verified, Outputs: outputs}, Resolution: &ex.Resolution{Binding: "stable"}}
	recordOutputEvidence(parent, run, w, status)
	if sourceEvent(parent) != nil {
		t.Fatal("first observation dispatched")
	}
	recordOutputEvidence(parent, run, w, status)
	if sourceEvent(parent) != nil {
		t.Fatal("same digest dispatched")
	}
	outputs.SHA256 = strings.Repeat("b", 64)
	w.Result.Outcome = ex.NoChanges
	recordOutputEvidence(parent, run, w, status)
	if sourceEvent(parent) != nil {
		t.Fatal("NoChanges dispatched")
	}
	w.Result.Outcome = ex.Verified
	outputs.WorkflowUID = "foreign"
	recordOutputEvidence(parent, run, w, status)
	if sourceEvent(parent) != nil {
		t.Fatal("replacement dispatched")
	}
	outputs.WorkflowUID = "native"
	run["sequence"] = int64(2)
	recordOutputEvidence(parent, run, w, status)
	source := sourceEvent(parent)
	if source == nil {
		t.Fatal("verified change was lost")
	}
	for i := 0; i < 2; i++ {
		ev := copyMap(obj(status["outputEvidence"]))
		if err := r.dispatch(ctx, parent, ev); err != nil || yes(ev["dispatchPending"]) {
			t.Fatalf("dispatch %v %v", ev, err)
		}
	}
	q := checkObject()
	if err := r.Get(ctx, client.ObjectKey{Name: eventName(source, "child-uid"), Namespace: r.StackNamespace}, q); err != nil {
		t.Fatal(err)
	}
	spec := obj(q.Object["spec"])
	if !equal(source, spec["upstream"]) || spec["operation"] != "Check" || obj(spec["stackRef"])["uid"] != "child-uid" || strings.Contains(canonical(spec), "arbitrary-value") {
		t.Fatal(spec)
	}
	parent.SetGeneration(2)
	if sourceEvent(parent) != nil {
		t.Fatal("stale source was accepted")
	}
}

func TestCheckReservationAndUnsafeIdentity(t *testing.T) {
	r, _ := fixture(t)
	ctx := context.Background()
	tick(t, r, 3)
	w := current(t, r)
	w.SetUID("native")
	if err := r.Update(ctx, w); err != nil {
		t.Fatal(err)
	}
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 2)
	before := getRun(t, r)
	if err := r.report(ctx, getStack(t, r), "ReconcilePending", "DependencyBlocked", "parent updating", M{}); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 1)
	if !conditionTrue(getStack(t, r), "Ready") || !equal(before, getRun(t, r)) {
		t.Fatal("unchanged child remained blocked or was replayed")
	}
	r.Checks = map[string]CheckProfile{r.DefaultWorkflow: {Account: "read-only", AccountUID: "pinned", Image: "runner@sha256:" + strings.Repeat("a", 64), Executor: "executor"}}
	tick(t, r, 1)
	s := getStack(t, r)
	caps := obj(obj(s.Object["status"])["capabilities"])
	if caps["check"] != true || caps["engine"] != "argo" || caps["serviceAccountName"] != nil {
		t.Fatal(caps)
	}
	q := checkObject()
	q.SetName("manual")
	q.SetNamespace(r.StackNamespace)
	q.SetGeneration(1)
	q.SetUID("request")
	q.Object["spec"] = checkSpec(s, caps, nil)
	if err := r.Create(ctx, q); err != nil {
		t.Fatal(err)
	}
	c := checkReconciler{r}
	step := func() {
		if _, err := c.Reconcile(ctx, ctrl.Request{NamespacedName: client.ObjectKeyFromObject(q)}); err != nil {
			t.Fatal(err)
		}
		if err := r.Get(ctx, client.ObjectKeyFromObject(q), q); err != nil {
			t.Fatal(err)
		}
	}
	step()
	if obj(obj(getStack(t, r).Object["status"])["check"])["phase"] != "Reserved" {
		t.Fatalf("%v %v", q, before)
	}
	tick(t, r, 1)
	step()
	if obj(q.Object["status"])["reason"] != "UnsafeCheckIdentity" {
		t.Fatal(q)
	}
	tick(t, r, 2)
	if !equal(before, getRun(t, r)) {
		t.Fatal("check replaced normal attempt")
	}
}
func TestUnsupportedAndStaleCheck(t *testing.T) {
	for _, reason := range []string{"UnsupportedIntegration", "StaleTarget", "Expired"} {
		r, s := fixture(t)
		d, _ := Intent(s)
		if reason != "UnsupportedIntegration" {
			r.Checks = map[string]CheckProfile{r.DefaultWorkflow: {}}
		}
		q := checkObject()
		q.SetName("manual")
		q.SetNamespace(r.StackNamespace)
		q.SetGeneration(1)
		q.SetUID("request")
		spec := checkSpec(s, r.capabilities(r.DefaultWorkflow, r.Engines[r.DefaultWorkflow], d, s), nil)
		if reason == "StaleTarget" {
			obj(spec["stackRef"])["uid"] = "old"
		}
		ts := q.GetCreationTimestamp()
		ts.Time = fixed.Add(-25 * time.Hour)
		q.SetCreationTimestamp(ts)
		q.Object["spec"] = spec
		ctx := context.Background()
		if err := r.Create(ctx, q); err != nil {
			t.Fatal(err)
		}
		key := client.ObjectKeyFromObject(q)
		if _, err := (checkReconciler{r}).Reconcile(ctx, ctrl.Request{NamespacedName: key}); err != nil {
			t.Fatal(err)
		}
		saved := &unstructured.Unstructured{}
		saved.SetGroupVersionKind(q.GroupVersionKind())
		if err := r.Get(ctx, key, saved); err != nil || obj(saved.Object["status"])["reason"] != reason {
			t.Fatalf("%s: %v %v", reason, saved, err)
		}
	}
}
