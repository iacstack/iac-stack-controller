package tekton

import "testing"

func TestFailedTaskEvidence(t *testing.T) {
	task := Native("TaskRun")
	task.SetUID("task-uid")
	step := M{"name": "main", "container": "step-main", "terminated": M{"exitCode": int64(5), "message": "PRIVATE"}}
	status := M{"conditions": []any{M{"type": "Succeeded", "status": "False"}}, "podName": "runner", "steps": []any{step}}
	task.Object["status"] = status
	children := map[string]*Object{"apply": task}
	got := failedTask("parent", children)
	if got == nil || got.FailedStep != "apply" || got.FailedNodeID != "task-uid" ||
		got.FailureWorkflowUID != "parent" || got.ExitCode == nil || *got.ExitCode != 5 {
		t.Fatalf("missing native evidence: %+v", got)
	}
	children["plan"] = task
	if failedTask("parent", children) != nil {
		t.Fatal("ambiguous task failure")
	}
	delete(children, "plan")
	status["steps"] = []any{step, step}
	if failedTask("parent", children) != nil {
		t.Fatal("ambiguous step failure")
	}
	status["steps"] = []any{step}
	delete(step, "terminated")
	if failedTask("parent", children) != nil {
		t.Fatal("missing termination evidence")
	}
}
