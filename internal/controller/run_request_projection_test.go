package controller

import (
	"context"
	"testing"
	"time"
)

func TestLateRequestProjectionCannotReopenTerminalOrLoseNextRequest(t *testing.T) {
	r, _ := demandFixture(t)
	submitIndividual(t, r, "a", nil)
	submitIndividual(t, r, "b", nil)
	tick(t, r, 3)
	staleStack, staleRun := getStack(t, r).DeepCopy(), copyMap(getRun(t, r))
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 2)
	final := copyMap(obj(getIndividual(t, r, "a").Object["status"]))
	if final["phase"] != "Succeeded" || obj(getRun(t, r)["runRequest"])["name"] != "b" {
		t.Fatal(final, getRun(t, r))
	}
	if err := r.syncRunRequest(context.Background(), staleStack, staleRun); err != nil {
		t.Fatal(err)
	}
	processIndividual(t, r, "a")
	if !equal(final, obj(getIndividual(t, r, "a").Object["status"])) {
		t.Fatal("delayed projection overwrote authoritative terminal result")
	}
}

func TestLateProjectionCannotReplaceNewRetryWorkflow(t *testing.T) {
	r, _ := demandFixture(t)
	change(t, r, "reconciliation", M{"mode": "OnDemand", "retryPolicy": M{"strategy": "Fixed", "interval": "1s", "maxRetries": int64(1)}})
	tick(t, r, 2)
	submitIndividual(t, r, "a", M{"instance_id": "local-b"})
	tick(t, r, 3)
	staleStack, staleRun := getStack(t, r).DeepCopy(), copyMap(getRun(t, r))
	workflowStatus(t, r, "Failed", "", "", "")
	tick(t, r, 2)
	r.Now = func() time.Time { return fixed.Add(2 * time.Second) }
	tick(t, r, 3)
	current := copyMap(obj(getIndividual(t, r, "a").Object["status"]))
	if num(current["sequence"]) <= num(staleRun["sequence"]) {
		t.Fatal("fixture did not reserve a retry")
	}
	if err := r.syncRunRequest(context.Background(), staleStack, staleRun); err != nil {
		t.Fatal(err)
	}
	if !equal(current, obj(getIndividual(t, r, "a").Object["status"])) {
		t.Fatal("delayed projection redirected retry workflow")
	}
}
