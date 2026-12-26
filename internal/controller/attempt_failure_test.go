package controller

import "testing"

func TestAttemptPersistsBoundFailure(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 4)
	identifyWorkflow(t, r, "failed-workflow")
	w := current(t, r)
	id := w.GetName() + "-123"
	w.Object["status"] = M{"phase": "Failed", "nodes": M{
		id: M{"id": id, "type": "Pod", "phase": "Failed", "templateName": "validate", "outputs": M{"exitCode": "2"}, "message": "PRIVATE"},
	}}
	if err := r.Status().Update(t.Context(), w); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 2)
	run := getRun(t, r)
	if run["failedStep"] != "validate" || run["failedNodeID"] != id || run["failureWorkflowUID"] != "failed-workflow" || run["exitCode"] != int64(2) {
		t.Fatal("missing failure evidence")
	}
	change(t, r, "inputs", M{"message": "changed"})
	tick(t, r, 2)
	next := getRun(t, r)
	if next["workflow"] == run["workflow"] || next["failedStep"] != nil || next["failedNodeID"] != nil || next["exitCode"] != nil {
		t.Fatal("reused previous failure")
	}
}
