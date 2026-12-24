package controller

import (
	"context"
	"testing"

	execengine "github.com/iacstack/iac-stack-controller/internal/execution"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

func TestDelegatedRetry(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 3)
	w := current(t, r)
	w.SetUID("previous-uid")
	if err := r.Update(context.Background(), w); err != nil {
		t.Fatal(err)
	}
	workflowStatus(t, r, "Failed", "Running", "", "")
	tick(t, r, 2)
	old := getRun(t, r)
	if old["retryEligible"] != true || old["retryBlockedReason"] != nil {
		t.Fatal(old)
	}
	q := retryObject()
	q.SetName("retry-" + str(old["workflow"]))
	q.SetNamespace(r.StackNamespace)
	q.SetUID("request-uid")
	q.Object["spec"] = execengine.RetrySpec(old)
	if err := r.Create(context.Background(), q); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 3)
	run := getRun(t, r)
	if run["trigger"] != "ManualRetry" || run["origin"] != "GitOps" || run["sequence"] != int64(2) || run["binding"] != "destination-01" || run["pinnedReference"] != "immutable-rev" || !equal(run["intent"], old["intent"]) {
		t.Fatal(run)
	}
	if err := r.Get(context.Background(), client.ObjectKeyFromObject(q), q); err != nil || obj(q.Object["status"])["phase"] != "Accepted" {
		t.Fatal(q, err)
	}
}

func TestRetryProjectionRechecked(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 3)
	w := current(t, r)
	w.SetUID("exec")
	if err := r.Update(context.Background(), w); err != nil {
		t.Fatal(err)
	}
	workflowStatus(t, r, "Failed", "Running", "", "")
	tick(t, r, 2)
	previous := getRun(t, r)
	if previous["retryEligible"] != true {
		t.Fatal(previous)
	}
	q := retryObject()
	q.SetName("retry-" + str(previous["workflow"]))
	q.SetNamespace(r.StackNamespace)
	q.SetUID("retry")
	q.Object["spec"] = execengine.RetrySpec(previous)
	if err := r.Create(context.Background(), q); err != nil {
		t.Fatal(err)
	}
	if err := r.Delete(context.Background(), w); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 2)
	x := getRun(t, r)
	if x["retryEligible"] != false || x["retryBlockedReason"] != "ExecutionUnconfirmed" || x["workflow"] != previous["workflow"] {
		t.Fatal(x)
	}
	if err := r.Get(context.Background(), client.ObjectKeyFromObject(q), q); err != nil || obj(q.Object["status"])["reason"] != "ExecutionUnconfirmed" {
		t.Fatal(q, err)
	}
	projectRetry(x, "EvidenceUnavailable")
	if _, present := x["retryEligible"]; present {
		t.Fatal("unknown projected as a boolean")
	}
}
