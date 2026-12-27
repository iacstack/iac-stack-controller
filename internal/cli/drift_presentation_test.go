package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"strings"
	"testing"
	"time"
)

func driftFixture(condition, reason string, extras map[string]any, execFields map[string]any) string {
	status := map[string]any{
		"conditions": []any{
			map[string]any{"type": condition, "status": "True", "reason": reason, "observedGeneration": 1},
			map[string]any{"type": "DriftDetected", "status": "False", "reason": "ExternalChange", "observedGeneration": 1},
		},
		"execution": execFields,
	}
	for key, val := range extras {
		status[key] = val
	}
	data, _ := json.Marshal(map[string]any{
		"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStack",
		"metadata": map[string]any{"namespace": "team", "name": "stack", "uid": "stack-uid", "generation": 1},
		"status":   status,
	})
	return string(data)
}

func confirmedObservation(state, source, uid string, generation int) map[string]any {
	return map[string]any{"version": "v1", "stackUID": "stack-uid", "observedGeneration": generation,
		"state": state, "source": source, "reason": "Confirmed", "evidenceUID": uid, "lastObservedAt": "2026-01-01T00:01:00Z"}
}
func displayFields(table string) map[string]string {
	fields := map[string]string{}
	for _, line := range strings.Split(table, "\n") {
		parts := strings.Fields(line)
		if len(parts) > 1 {
			fields[parts[0]] = strings.Join(parts[1:], " ")
		}
	}
	return fields
}

func TestStatusDisplaysExecutionAndDriftIndependently(t *testing.T) {
	waiting := map[string]any{"workflow": "work", "workflowUID": "wf-a", "intent": map[string]any{"uid": "stack-uid"},
		"sequence": int64(8), "integration": map[string]any{"namespace": "argo"},
		"phase": "Waiting", "approvalState": "Pending", "approval": map[string]any{"pending": true}, "drift": true}
	ready := map[string]any{"workflow": "work", "workflowUID": "wf-a", "intent": map[string]any{"uid": "stack-uid"},
		"sequence": int64(8), "integration": map[string]any{"namespace": "argo"},
		"phase": "Succeeded", "closure": "Confirmed", "finishedAt": "2026-01-01T00:01:00Z", "reason": "Verified", "drift": true}
	inSync := confirmedObservation("InSync", "Reconcile", "wf-a", 1)
	for _, tc := range []struct {
		name, condition, reason, wantExecution, wantDrift string
		extra, run                                        map[string]any
	}{
		{"waiting after drift condition false", "ExecutionWaiting", "Waiting", "Awaiting approval", "Outstanding", map[string]any{"driftPending": true, "driftObservation": confirmedObservation("Detected", "Reconcile", "wf-a", 1)}, waiting},
		{"confirmed convergence", "Ready", "Verified", "Ready", "InSync", map[string]any{"driftPending": false, "driftObservation": inSync}, ready},
		{"historical false condition and no observation", "Ready", "Verified", "Ready", "Unknown", map[string]any{}, ready},
		{"false pending alone is unknown", "Ready", "Verified", "Ready", "Unknown", map[string]any{"driftPending": false}, ready},
		{"malformed optional observation remains readable", "Ready", "Verified", "Ready", "Unknown", map[string]any{"driftPending": false, "driftObservation": "invalid"}, ready},
		{"true pending overrides an inconsistent InSync", "Ready", "Verified", "Ready", "Outstanding", map[string]any{"driftPending": true, "driftObservation": inSync}, ready},
		{"explicit Detected is outstanding despite false pending", "Ready", "Verified", "Ready", "Outstanding", map[string]any{"driftPending": false, "driftObservation": confirmedObservation("Detected", "Reconcile", "wf-a", 1)}, ready},
		{"stale generation", "Ready", "Verified", "Ready", "Unknown", map[string]any{"driftPending": false, "driftObservation": confirmedObservation("InSync", "Reconcile", "wf-a", 2)}, ready},
		{"wrong receipt", "Ready", "Verified", "Ready", "Unknown", map[string]any{"driftObservation": confirmedObservation("InSync", "Reconcile", "old-wf", 1)}, ready},
		{"current check proves convergence", "Ready", "Verified", "Ready", "InSync", map[string]any{"driftPending": false, "driftObservation": confirmedObservation("InSync", "Check", "check-a", 1), "check": map[string]any{"uid": "check-a", "workflowUID": "check-native", "phase": "Succeeded", "reason": "NoChanges", "closure": "Confirmed", "finishedAt": "2026-01-01T00:01:00Z"}}, ready},
		{"active drift flag is still outstanding", "ExecutionWaiting", "Waiting", "Awaiting approval", "Outstanding", map[string]any{"driftPending": false, "driftObservation": inSync}, waiting},
		{"running new attempt cannot assert InSync", "Reconciling", "Running", "Running", "Unknown", map[string]any{"driftPending": false, "driftObservation": inSync}, map[string]any{"workflow": "new", "workflowUID": "new-wf", "phase": "Running"}},
		{"individual drift not promoted to base", "ExecutionWaiting", "Waiting", "Awaiting approval", "Unknown", map[string]any{"driftPending": false}, map[string]any{"workflow": "individual", "phase": "Waiting", "drift": true, "approvalState": "Pending", "approval": map[string]any{"pending": true}, "runRequest": map[string]any{"name": "request"}}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			read := statusRead{stack: driftFixture(tc.condition, tc.reason, tc.extra, tc.run)}
			table := queryStatus(t, "table", read)
			fields := displayFields(table)
			if fields["EXECUTION"] != tc.wantExecution || fields["DRIFT"] != tc.wantDrift {
				t.Fatalf("display: %v", fields)
			}
			wire := queryStatus(t, "json", read)
			var got map[string]any
			if err := json.Unmarshal([]byte(wire), &got); err != nil {
				t.Fatal(err)
			}
			if _, ok := got["executionDisplay"]; ok {
				t.Fatal("human projection leaked into JSON")
			}
			if _, ok := got["driftDisplay"]; ok {
				t.Fatal("human projection leaked into JSON")
			}
			if _, ok := got["driftObservation"]; ok {
				t.Fatal("existing JSON contract unexpectedly expanded")
			}
		})
	}
}

func TestFleetTableShowsBothPresentationColumns(t *testing.T) {
	opt, err := parseFleetOptions([]string{"-A"})
	if err != nil {
		t.Fatal(err)
	}
	kube := func(_ context.Context, _ io.Reader, out io.Writer, _ ...string) error {
		_, err := io.WriteString(out, fleetFixture)
		return err
	}
	var out bytes.Buffer
	if err := runFleetList(t.Context(), opt, kube, &out, time.Now()); err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(out.String(), "DRIFT_PENDING\tWORKFLOW\tEXECUTION\tDRIFT") ||
		!strings.Contains(out.String(), "argo/wf-proxy\tAwaiting approval\tOutstanding") {
		t.Fatal(out.String())
	}
}
