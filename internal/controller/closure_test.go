package controller

import "testing"

func TestClosureEvidence(t *testing.T) {
	for _, v := range []struct {
		run          M
		reason, want string
	}{
		{M{"workflowUID": "w"}, "", "Active"},
		{M{"workflowUID": "w", "phase": "Blocked", "finishedAt": "2026-01-01T00:00:00Z"}, "", "Confirmed"},
		{M{"workflowUID": "w"}, "ExecutionMissing", "Unknown"},
		{M{"workflowUID": "w", "observationEndedAt": "2026-01-01T00:00:00Z", "reason": "OutcomeUncertain"}, "", "Unknown"},
	} {
		if got := closure(v.run, v.reason); got != v.want {
			t.Fatalf("got %s, want %s", got, v.want)
		}
		v.run["closure"] = v.want
		receipt := M{"finishedAt": v.run["finishedAt"]}
		requestClosure(v.run, receipt)
		if receipt["closure"] != v.want || v.want == "Unknown" && receipt["finishedAt"] != nil {
			t.Fatal(receipt)
		}
	}
}
