package controller

import (
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"strings"
	"testing"
)

func TestGranularContract(t *testing.T) {
	r, parent := fixture(t)
	r.Platform.OutputContracts.Enabled = true
	obj(parent.Object["spec"])["outputs"] = []any{"a", "b"}
	child := parent.DeepCopy()
	child.SetName("consumer")
	child.SetUID("target")
	edge := M{"name": parent.GetName(), "checkOnOutputChange": true, "checkOutputKeys": []any{"a"}}
	obj(child.Object["spec"])["dependsOn"] = []any{edge}
	d, err := Intent(parent)
	if err != nil {
		t.Fatal(err)
	}
	run := execution(d, M{}, "GitOps", 0)
	run["workflowUID"], run["workflowRef"], run["reason"], run["closure"] = "native", r.DefaultWorkflow, "Verified", "Confirmed"
	st := M{"execution": run, "conditions": []any{M{"type": "Ready", "status": "True", "observedGeneration": int64(1)}}}
	parent.Object["status"] = st
	w := &ex.Run{UID: "native", Resolution: &ex.Resolution{Binding: "stable", Reference: "rev"}}
	emit := func(n int64, a, b any) {
		run["sequence"] = n
		pub := M{"state": "Fresh", "uid": string(parent.GetUID()), "workflowUID": "native", "generation": int64(1), "sequence": n, "intentHash": run["intentHash"], "revision": parent.GetAnnotations()[revision]}
		values := M{"outputPublication": pub, "outputs": M{"a": a, "b": b}}
		r.recordContract(parent, run, values, w, "Ready", "Verified")
		st["outputContractV2"] = values["outputContractV2"]
		if strings.Contains(canonical(st["outputContractV2"]), "CANARY") {
			t.Fatal("leaked value")
		}
	}
	expect := func(verdict, version string, supported bool) {
		t.Helper()
		row, event := evaluateEdge(parent, child, supported)
		if row["assessment"] != verdict || str(event["version"]) != version {
			t.Fatalf("wanted %s %s, got %v %v", verdict, version, row, event)
		}
	}
	emit(1, int64(1), true)
	expect("Baseline", "", true)
	emit(2, float64(1), false)
	st["outputEvidence"] = M{"changed": true, "version": "v1", "sequence": int64(2), "workflowUID": "native", "sha256": strings.Repeat("a", 64)}
	expect("Unchanged", "", true)
	emit(3, "CANARY", false)
	expect("TypeChanged", "v2", true)
	expect("UnsupportedProfile", "", false)
	obj(st["outputEvidence"])["sequence"] = int64(3)
	expect("UnsupportedProfile", "v1", false)
	edge["checkOutputKeys"] = []any{"c"}
	expect("Unknown", "v1", true)
	delete(edge, "checkOutputKeys")
	expect("Unknown", "v1", true)
	edge["checkOutputKeys"] = []any{"a"}
	emit(4, "CANARY-2", false)
	expect("Affected", "v2", true)
	w.Resolution.Binding = "changed"
	emit(5, "other", true)
	expect("Baseline", "", true)
	parent.SetUID("other")
	expect("Unknown", "", true)
}
