package controller

import (
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
)

// Informational only: no caller uses this status for decisions, eligibility,
// execution inputs, approval or authorization.
func recordExecutionData(o *unstructured.Unstructured, run M, w *ex.Run, values M, current bool, stamp string) {
	s, err := specOf(o)
	if err != nil || len(s.ExecutionData) == 0 || !current || closure(run, "") != "Confirmed" || w == nil || w.UID != run["workflowUID"] || w.Result == nil {
		return
	}
	old := obj(obj(o.Object["status"])["executionDataPublication"])
	if num(old["sequence"]) >= num(run["sequence"]) {
		return
	}
	receipt := w.Result.ExecutionData
	frozen := obj(run["intent"])
	names := []string{}
	for _, value := range arr(frozen["executionData"]) {
		if name, ok := value.(string); ok {
			names = append(names, name)
		} else {
			return
		}
	}
	if ex.ValidateExecutionDataReceipt(names, receipt) != nil {
		return
	}
	values["executionDataPublication"] = M{"state": receipt.State, "version": "v1", "uid": string(o.GetUID()), "generation": frozen["generation"], "revision": frozen["revisionAnnotation"], "intentHash": run["intentHash"], "workflowUID": w.UID, "sequence": run["sequence"], "observedAt": stamp}
	if receipt.State != ex.OutputValuesCollected {
		values["executionData"] = nil
		return
	}
	data := receipt.Values
	if data == nil {
		data = M{}
	}
	values["executionData"] = copyMap(data)
}
func projectExecutionData(o *unstructured.Unstructured, status M) {
	s, err := specOf(o)
	if err != nil || len(s.ExecutionData) == 0 || ex.ValidateExecutionDataNames(s.ExecutionData) != nil {
		delete(status, "executionData")
		delete(status, "executionDataPublication")
		return
	}
	data := obj(status["executionData"])
	publication := obj(status["executionDataPublication"])
	if publication["uid"] != string(o.GetUID()) {
		delete(status, "executionData")
		delete(status, "executionDataPublication")
		return
	}
	selected := M{}
	for _, key := range s.ExecutionData {
		if value, ok := data[key]; ok {
			selected[key] = value
		}
	}
	if data != nil {
		status["executionData"] = selected
	}
}
