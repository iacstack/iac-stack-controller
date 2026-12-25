package controller

import (
	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime"
	"time"
)

// Reduce only at the existing stack status CAS. Generation changes conservatively
// restart coverage, including an edit to the cadence itself.
func reduceDrift(s *unstructured.Unstructured, source, uid, state, at, slot string, now time.Time) M {
	old := obj(obj(s.Object["status"])["driftObservation"])
	prev, _ := time.Parse(time.RFC3339Nano, str(old["lastObservedAt"]))
	end, e := time.Parse(time.RFC3339Nano, at)
	same := old["stackUID"] == string(s.GetUID()) && old["observedGeneration"] == s.GetGeneration() && old["version"] == "v1"
	if same && (old["evidenceUID"] == uid && old["state"] == state || e == nil && !end.After(prev)) {
		return old
	}
	out := M{"version": "v1", "stackUID": string(s.GetUID()), "observedGeneration": s.GetGeneration(), "state": "Unknown", "reason": "EvidenceGap", "continuity": false}
	if e != nil || end.After(now) || uid == "" || state == "Unknown" {
		if same {
			for _, k := range []string{"source", "evidenceUID", "firstDetectedAt", "lastObservedAt"} {
				if old[k] != nil {
					out[k] = old[k]
				}
			}
		}
		return out
	}
	out["source"], out["evidenceUID"], out["lastObservedAt"] = source, uid, end.UTC().Format(time.RFC3339Nano)
	out["state"], out["reason"] = state, "Confirmed"
	if state != "Detected" {
		return out
	}
	out["firstDetectedAt"] = out["lastObservedAt"]
	if source != "Check" || !same || old["state"] != "Detected" || old["source"] != source || prev.IsZero() {
		return out
	}
	first, err := time.Parse(time.RFC3339Nano, str(old["firstDetectedAt"]))
	if err != nil || first.After(prev) {
		return out
	}
	var spec api.StackSpec
	if runtime.DefaultUnstructuredConverter.FromUnstructured(obj(s.Object["spec"]), &spec) != nil {
		return out
	}
	rec := spec.Reconciliation
	schedule, err := newDriftSchedule(rec.DriftCheckInterval, rec.DriftCheckSchedule)
	due, err2 := time.Parse(time.RFC3339Nano, slot)
	if err != nil || err2 != nil || due.After(end) {
		return out
	}
	next := prev.Add(schedule.interval)
	if schedule.calendar != nil {
		next = schedule.calendar.Next(prev)
	}
	if schedule.interval > 0 && !end.Before(due.Add(schedule.interval)) {
		return out
	}
	if schedule.calendar != nil && !end.Before(schedule.calendar.Next(due)) {
		return out
	}
	if next.After(prev) && due.Equal(next) {
		out["firstDetectedAt"], out["continuity"] = old["firstDetectedAt"], true
	}
	return out
}

func (r *Reconciler) observeCheck(s, q *unstructured.Unstructured, next, run, caps M) {
	record := obj(next["check"])
	result := obj(q.Object["status"])
	spec := obj(q.Object["spec"])
	state := "Unknown"
	if yes(caps["check"]) && equal(spec, checkSpec(s, caps, obj(spec["upstream"]))) && record["phase"] == "Succeeded" && record["closure"] == "Confirmed" &&
		record["eventID"] == result["eventID"] && record["baseWorkflowUID"] == run["workflowUID"] && record["resolutionHash"] == caps["resolutionHash"] && str(record["workflowUID"]) != "" && str(run["workflowUID"]) != "" && str(record["resolutionHash"]) != "" && record["uid"] == string(q.GetUID()) {
		switch record["reason"] {
		case "ChangesDetected":
			state = "Detected"
		case "NoChanges":
			state = "InSync"
		}
	}

	next["driftObservation"] = reduceDrift(s, "Check", str(record["uid"]), state, str(record["finishedAt"]), str(record["scheduledFor"]), r.clock())
}
