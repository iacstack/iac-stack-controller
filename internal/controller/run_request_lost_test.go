package controller

import (
	"context"
	"k8s.io/apimachinery/pkg/types"
	"testing"
)

func TestUnknownRequestClosurePreservesAcceptedEvidence(t *testing.T) {
	r, _ := demandFixture(t)
	submitIndividual(t, r, "a", nil)
	tick(t, r, 3)
	before := copyMap(obj(getIndividual(t, r, "a").Object["status"]))
	stack := getStack(t, r)
	delete(obj(stack.Object["status"]), "execution")
	if err := r.Status().Update(context.Background(), stack); err != nil {
		t.Fatal(err)
	}
	processIndividual(t, r, "a")
	after := obj(getIndividual(t, r, "a").Object["status"])
	if after["phase"] != "Blocked" || after["reason"] != "ExecutionBindingLost" || after["finishedAt"] != nil || after["acceptedAt"] != before["acceptedAt"] || !equal(after["workflow"], before["workflow"]) || after["intentHash"] != before["intentHash"] {
		t.Fatal("unknown closure erased or fabricated evidence", after)
	}
}

func TestLateAcceptedProjectionKeepsConcreteWorkflowUID(t *testing.T) {
	r, _ := demandFixture(t)
	submitIndividual(t, r, "a", nil)
	tick(t, r, 3)
	staleStack, staleRun := getStack(t, r).DeepCopy(), copyMap(getRun(t, r))
	workflow := current(t, r)
	workflow.SetUID(types.UID("known-workflow-uid"))
	if err := r.Update(context.Background(), workflow); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 2)
	if err := r.syncRunRequest(context.Background(), staleStack, staleRun); err != nil {
		t.Fatal(err)
	}
	if obj(obj(getIndividual(t, r, "a").Object["status"])["workflow"])["uid"] != "known-workflow-uid" {
		t.Fatal("late projection erased observed UID")
	}
}
