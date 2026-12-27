package controller

import (
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"testing"
)

func TestRecordExecutionDataCorrelated(t *testing.T) {
	_, o := fixture(t)
	obj(o.Object["spec"])["executionData"] = []any{"COUNT"}
	run := M{"workflowUID": "native-uid", "intent": M{"executionData": []any{"COUNT"}, "generation": o.GetGeneration()}, "sequence": int64(2), "finishedAt": fixed.Format("2006-01-02T15:04:05Z07:00")}
	w := &ex.Run{UID: "native-uid", Result: &ex.Result{Outcome: ex.NoChanges, ExecutionData: &ex.ExecutionDataReceipt{Version: "v1", State: ex.OutputValuesCollected, Values: M{"COUNT": int64(2)}}}}
	values := M{}
	recordExecutionData(o, run, w, values, true, str(run["finishedAt"]))
	if obj(values["executionData"])["COUNT"] != int64(2) {
		t.Fatal("missing attempt data")
	}
	o.Object["status"] = values
	run["sequence"] = int64(1)
	older := M{}
	recordExecutionData(o, run, w, older, true, str(run["finishedAt"]))
	if len(older) != 0 {
		t.Fatal("old attempt overwrote execution data")
	}
	w.UID = "another-uid"
	run["sequence"] = int64(3)
	recordExecutionData(o, run, w, older, true, str(run["finishedAt"]))
	if len(older) != 0 {
		t.Fatal("wrong execution identity accepted")
	}
}

func TestExecutionDataDeclarationDoesNotChangeDefinition(t *testing.T) {
	_, o := fixture(t)
	obj(o.Object["spec"])["executionData"] = []any{"OLD"}
	before, err := Intent(o)
	if err != nil {
		t.Fatal(err)
	}
	run := execution(before, M{}, "GitOps", 0)
	run["definitionDigest"] = ex.DefinitionDigest(o)
	oldHash := run["intentHash"]
	obj(o.Object["spec"])["executionData"] = []any{"NEW"}
	o.SetGeneration(o.GetGeneration() + 1)
	after, err := Intent(o)
	if err != nil {
		t.Fatal(err)
	}
	if !sameDefinition(o, after, run) {
		t.Fatal("executionData edit changed operational definition")
	}
	if arr(obj(run["intent"])["executionData"])[0] != "OLD" || run["intentHash"] != oldHash {
		t.Fatal("active attempt metadata or identity was mutated")
	}
	next := execution(after, run, "OnDemand", 0)
	if arr(obj(next["intent"])["executionData"])[0] != "NEW" {
		t.Fatal("new attempt did not receive current declaration")
	}
}

func TestMetadataEditDoesNotReserveAnotherContinuousAttempt(t *testing.T) {
	r, _ := fixture(t)
	change(t, r, "executionData", []any{"OLD"})
	tick(t, r, 4)
	identifyWorkflow(t, r, "metadata-workflow")
	original := copyMap(getRun(t, r))
	change(t, r, "executionData", []any{"NEW"})
	tick(t, r, 1)
	current := getRun(t, r)
	if current["sequence"] != original["sequence"] || current["intentHash"] != original["intentHash"] || arr(obj(current["intent"])["executionData"])[0] != "OLD" {
		t.Fatal("metadata edit interrupted active execution")
	}
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 3)
	if current := getRun(t, r); current["sequence"] != original["sequence"] {
		t.Fatal("metadata edit triggered new execution")
	}
	change(t, r, "inputs", M{"arbitrary-key": "changed"})
	tick(t, r, 2)
	current = getRun(t, r)
	if current["sequence"] == original["sequence"] || arr(obj(current["intent"])["executionData"])[0] != "NEW" {
		t.Fatal("normal next attempt did not capture new metadata")
	}
}
