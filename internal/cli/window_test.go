package cli

import (
	"encoding/json"
	"strings"
	"testing"
	"time"
)

func TestOperationalEligibilityJSON(t *testing.T) {
	var s fleetStack
	x := &s.Status.Execution
	x.Integration.TemplateRef = "registered"
	if view := summarizeStatus(s, time.Now()); view.Execution.Engine != "argo" || view.Execution.Kind != "Workflow" {
		t.Fatal(view)
	}
	x.RetryBlockedReason = "NotTechnicalFailure"
	x.NextAllowedWindow = "2026-05-10T06:00:00Z"
	no := false
	x.RetryEligible = &no
	marshal := func() string {
		b, err := json.Marshal(summarizeStatus(s, time.Now()))
		if err != nil {
			t.Fatal(err)
		}
		return string(b)
	}
	out := marshal()
	for _, fragment := range []string{`"retryEligible":false`, `"retryBlockedReason":"NotTechnicalFailure"`, `"nextAllowedWindow":"2026-05-10T06:00:00Z"`} {
		if !strings.Contains(out, fragment) {
			t.Fatal(out)
		}
	}
	x.RetryEligible = nil
	x.NextAllowedWindow = ""
	x.RetryBlockedReason = "EvidenceUnavailable"
	if got := marshal(); strings.Contains(got, "retryEligible") || strings.Contains(got, "nextAllowedWindow") {
		t.Fatal(got)
	}
}
