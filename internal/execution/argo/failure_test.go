package argo

import (
	"testing"

	"k8s.io/apimachinery/pkg/runtime"
	"sigs.k8s.io/controller-runtime/pkg/client/fake"
)

func TestFailedPodEvidence(t *testing.T) {
	a := &Adapter{Config: testConfig()}
	req := testRequest()
	w, err := a.body(req)
	if err != nil {
		t.Fatal(err)
	}
	w.SetUID("workflow-uid")
	pod := M{"id": "test-run-123", "type": "Pod", "phase": "Failed", "templateName": "validate",
		"displayName": "PRIVATE", "message": "exit code 99", "outputs": M{"exitCode": "2"}}
	nodes := M{"test-run-123": pod, "test-run": M{"type": "Steps", "phase": "Failed"}}
	w.Object["status"] = M{"phase": "Failed", "nodes": nodes}
	a.Reader = fake.NewClientBuilder().WithScheme(runtime.NewScheme()).WithObjects(w).Build()
	run, err := a.Get(t.Context(), req)
	if err != nil || run.Failure == nil || run.Failure.FailedStep != "validate" ||
		run.Failure.FailedNodeID != "test-run-123" || run.Failure.FailureWorkflowUID != "workflow-uid" ||
		run.Failure.ExitCode == nil || *run.Failure.ExitCode != 2 {
		t.Fatalf("missing native evidence: %v %+v", err, run)
	}
	req.NativeUID = "different"
	if got, err := a.Get(t.Context(), req); err != nil || got.Failure != nil {
		t.Fatal("projected a replacement execution")
	}
	delete(pod, "outputs")
	if got := failedPod(w); got == nil || got.ExitCode != nil {
		t.Fatal("derived an exit code from native message")
	}
	for _, private := range []string{"PRIVATE", "mutate"} {
		pod["templateName"] = private
		pod["outputs"] = M{"exitCode": "1"}
		if failedPod(w) != nil {
			t.Fatal("accepted an arbitrary name")
		}
	}
	pod["templateName"] = "validate"
	nodes["test-run-789"] = M{"type": "Retry", "phase": "Succeeded"}
	if failedPod(w) != nil {
		t.Fatal("selected a recovered retry")
	}
	delete(nodes, "test-run-789")
	nodes["test-run-456"] = M{"id": "test-run-456", "type": "Pod", "phase": "Error", "templateName": "plan"}
	if failedPod(w) != nil {
		t.Fatal("chose one of two failed pods")
	}
}
