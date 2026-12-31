package controller

import "testing"

func TestCurrentExecutionThroughReconciler(t *testing.T) {
	r, _ := fixture(t)
	r.Platform.OutputContracts.Enabled = true
	tick(t, r, 5)
	w := current(t, r)
	w.SetUID("native")
	if err := r.Update(t.Context(), w); err != nil {
		t.Fatal(err)
	}
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 4)
	st := obj(getStack(t, r).Object["status"])
	if st["executionHistory"] != nil || obj(st["execution"])["closure"] != "Confirmed" || obj(st["execution"])["historyRecorded"] != nil {
		t.Fatal("lost current closure or accumulated history")
	}
}
