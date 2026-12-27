package controller

import (
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"testing"
)

func TestRecordPublicOutputs(t *testing.T) {
	_, o := fixture(t)
	obj(o.Object["spec"])["outputs"] = []any{"vpc_id", "enabled"}
	run := M{"workflowUID": "native-uid", "intentHash": "hash", "intent": M{"generation": o.GetGeneration(), "revisionAnnotation": o.GetAnnotations()[revision]}, "definitionDigest": ex.DefinitionDigest(o), "sequence": int64(1), "finishedAt": fixed.Format("2006-01-02T15:04:05Z07:00")}
	w := &ex.Run{UID: "native-uid", Resolution: &ex.Resolution{Reference: "revision", Binding: "binding"}, Result: &ex.Result{Outcome: ex.Verified, OutputValues: &ex.OutputValues{Version: "v1", State: ex.OutputValuesCollected, Values: M{"vpc_id": "vpc-example", "enabled": false}}}}
	values := M{}
	recordPublicOutputs(o, run, w, values, "Ready", "Verified", true, str(run["finishedAt"]))
	if obj(values["outputPublication"])["state"] != "Fresh" || obj(values["outputs"])["enabled"] != false {
		t.Fatal("publication not fresh")
	}
	o.Object["status"] = values
	values = M{}
	w.Result.OutputValues = &ex.OutputValues{Version: "v1", State: ex.OutputValuesUnavailable}
	recordPublicOutputs(o, run, w, values, "Ready", "NoChanges", true, str(run["finishedAt"]))
	if obj(values["outputPublication"])["state"] != "Stale" || values["outputs"] != nil {
		t.Fatal("failed collection replaced existing value")
	}
	obj(o.Object["spec"])["outputs"] = []any{"enabled"}
	projectPublicOutputs(o, obj(o.Object["status"]))
	if _, ok := obj(obj(o.Object["status"])["outputs"])["vpc_id"]; ok {
		t.Fatal("unselected output retained")
	}
	values = M{}
	recordPublicOutputs(o, run, w, values, "Destroyed", "Verified", true, str(run["finishedAt"]))
	if _, ok := values["outputs"]; !ok || values["outputs"] != nil {
		t.Fatal("confirmed destroy did not clear")
	}
}

func TestOutputPublicationSurvivesMetadataOnlyEdit(t *testing.T) {
	_, o := fixture(t)
	obj(o.Object["spec"])["outputs"] = []any{"vpc_id"}
	obj(o.Object["spec"])["executionData"] = []any{"OLD"}
	data := M{"vpc_id": "vpc-example"}
	generation := o.GetGeneration()
	publication := M{"state": "Fresh", "generation": generation, "uid": string(o.GetUID()), "revision": o.GetAnnotations()[revision], "definitionDigest": ex.DefinitionDigest(o), "sha256": intentDigest(data)}
	status := M{"outputs": data, "outputPublication": publication}
	obj(o.Object["spec"])["executionData"] = []any{"NEW"}
	o.SetGeneration(generation + 1)
	projectPublicOutputs(o, status)
	if publication["state"] != "Fresh" || publication["generation"] != generation || !currentOutputDefinition(o, publication) {
		t.Fatal("metadata-only edit invalidated output provenance")
	}
	obj(o.Object["spec"])["inputs"] = M{"arbitrary-key": "new"}
	o.SetGeneration(generation + 2)
	projectPublicOutputs(o, status)
	if publication["state"] != "Stale" {
		t.Fatal("changed business intent did not invalidate")
	}
}
