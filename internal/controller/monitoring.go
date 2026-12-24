package controller

import "k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"

// DriftMonitoringConfigured is a read-only snapshot of declarative intent.
// Reuse the scheduler's own validation, regardless of suspension or status.
func DriftMonitoringConfigured(o *unstructured.Unstructured) (configured, known bool) {
	if !o.GetDeletionTimestamp().IsZero() {
		return false, false
	}
	intent, err := Intent(o)
	if err != nil {
		return false, false
	}
	spec, err := specOf(o)
	if err != nil {
		return false, false
	}
	rec := spec.Reconciliation
	fields := obj(obj(o.Object["spec"])["reconciliation"])
	for _, k := range []string{"mode", "driftCheckInterval", "driftCheckSchedule"} {
		if value, present := fields[k]; present && (value == nil || value == "") {
			return false, false
		}
	}
	drift, err := newDriftSchedule(rec.DriftCheckInterval, rec.DriftCheckSchedule)
	if err != nil {
		return false, false
	}
	return intent["operation"] == "apply" && !onDemand(o) && (drift.interval > 0 || drift.calendar != nil), true
}
