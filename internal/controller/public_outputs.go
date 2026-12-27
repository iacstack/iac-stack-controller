package controller

import (
	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
)

func recordPublicOutputs(o *unstructured.Unstructured, run M, w *ex.Run, values M, kind, reason string, eligible bool, stamp string) {
	s, err := specOf(o)
	if err != nil || len(s.Outputs) == 0 {
		return
	}
	if kind == "Destroyed" && reason == "Verified" && closure(run, reason) == "Confirmed" {
		values["outputs"] = nil
		values["outputPublication"] = nil
		return
	}
	old := obj(obj(o.Object["status"])["outputPublication"])
	publication := copyMap(old)
	if len(publication) == 0 || len(obj(obj(o.Object["status"])["outputs"])) == 0 {
		publication = M{"state": "Unavailable"}
	} else {
		publication["state"] = "Stale"
	}
	if eligible && kind == "Ready" && (reason == "Verified" || reason == "NoChanges") &&
		closure(run, reason) == "Confirmed" && w != nil && w.Result != nil && w.Resolution != nil &&
		w.UID == run["workflowUID"] && ex.ValidateOutputValuesReceipt(s.Outputs, w.Result.OutputValues) == nil &&
		w.Result.OutputValues.State == ex.OutputValuesCollected {
		selected := w.Result.OutputValues.Values
		values["outputs"] = copyMap(selected)
		publication = M{
			"state": "Fresh", "version": "v1", "uid": string(o.GetUID()), "generation": obj(run["intent"])["generation"],
			"revision": obj(run["intent"])["revisionAnnotation"], "definitionDigest": run["definitionDigest"], "intentHash": run["intentHash"],
			"sequence": run["sequence"], "workflowUID": w.UID, "sha256": intentDigest(selected), "observedAt": stamp,
		}
	}
	values["outputPublication"] = publication
}

// Projection is conservative on declaration changes. Never leak unselected
// values through the public status, even when a new attempt is still pending.
func projectPublicOutputs(o *unstructured.Unstructured, status M) {
	s, err := specOf(o)
	if err != nil || len(s.Outputs) == 0 || api.ValidateOutputNames(s.Outputs) != nil {
		delete(status, "outputs")
		delete(status, "outputPublication")
		return
	}
	raw := obj(status["outputs"])
	publication := obj(status["outputPublication"])
	if len(publication) == 0 {
		return
	}
	selected := M{}
	for _, n := range s.Outputs {
		if v, ok := raw[n]; ok {
			selected[n] = v
		}
	}
	if len(selected) > 0 {
		status["outputs"] = selected
	} else {
		delete(status, "outputs")
	}
	if pubState := str(publication["state"]); pubState == "Fresh" && (len(selected) != len(s.Outputs) || publication["uid"] != string(o.GetUID()) || !currentOutputDefinition(o, publication)) {
		publication["state"] = "Stale"
	}
	status["outputPublication"] = publication
}

// An operational-only edit (including executionData) may advance generation
// without invalidating the actual base result. Preserve the original provenance
// and compare the same protected definition digest used by attempt identity.
func currentOutputDefinition(o *unstructured.Unstructured, publication M) bool {
	if publication["revision"] != o.GetAnnotations()[revision] {
		return false
	}
	if publication["generation"] == o.GetGeneration() {
		return true
	}
	digest := str(publication["definitionDigest"])
	return num(publication["generation"]) > 0 && num(publication["generation"]) < o.GetGeneration() && digest != "" && digest == ex.DefinitionDigest(o)
}
