package controller

import (
	"context"
	"k8s.io/apimachinery/pkg/types"
	"testing"
)

func TestReplacementWorkflowCannotCompleteAnObservedRequest(t *testing.T) {
	r, _ := demandFixture(t)
	submitIndividual(t, r, "a", nil)
	tick(t, r, 3)
	original := current(t, r)
	original.SetUID(types.UID("workflow-uid-old"))
	if err := r.Update(context.Background(), original); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 1)
	if getRun(t, r)["workflowUID"] != "workflow-uid-old" {
		t.Fatal("fixture did not observe concrete identity")
	}
	replacement := current(t, r).DeepCopy()
	if err := r.Delete(context.Background(), original); err != nil {
		t.Fatal(err)
	}
	replacement.SetResourceVersion("")
	replacement.SetUID(types.UID("workflow-uid-new"))
	if err := r.Create(context.Background(), replacement); err != nil {
		t.Fatal(err)
	}
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 3)
	if getRun(t, r)["workflowUID"] != "workflow-uid-old" || str(getRun(t, r)["finishedAt"]) != "" || reason(t, r) != "InvalidExecution" || individualPhase(t, r, "a") != "Blocked" {
		t.Fatal("replacement output consumed as original request result", getRun(t, r), getIndividual(t, r, "a"))
	}
	if getRun(t, r)["authorization"] != nil {
		t.Fatal("replacement retained authorization")
	}
}
