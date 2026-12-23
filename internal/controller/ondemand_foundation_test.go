package controller

import (
	"context"
	"testing"

	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
)

func TestOnDemandFoundationNeverStartsOnCreateOrEdit(t *testing.T) {
	r, original := fixture(t)
	obj(original.Object["spec"])["reconciliation"] = M{"mode": "OnDemand"}
	if err := r.Update(context.Background(), original); err != nil {
		t.Fatal(err)
	}
	assertIdle := func() {
		t.Helper()
		tick(t, r, 4)
		if run := getRun(t, r); len(run) != 0 {
			t.Fatal("OnDemand reserved an implicit execution", run)
		}
		if reason(t, r) != "OnDemandIdle" {
			t.Fatal("not idle", reason(t, r))
		}
		workflows := &unstructured.UnstructuredList{}
		workflows.SetAPIVersion("argoproj.io/v1alpha1")
		workflows.SetKind("WorkflowList")
		if err := r.List(context.Background(), workflows); err != nil {
			t.Fatal(err)
		}
		if len(workflows.Items) != 0 {
			t.Fatal("OnDemand created workflows", len(workflows.Items))
		}
	}
	assertIdle()
	changed := getStack(t, r)
	changed.SetGeneration(changed.GetGeneration() + 1)
	obj(obj(changed.Object["spec"])["inputs"])["arbitrary-key"] = "new-value"
	if err := r.Update(context.Background(), changed); err != nil {
		t.Fatal(err)
	}
	assertIdle()
}
