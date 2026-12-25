package cli

import (
	"encoding/json"
	"strings"
	"testing"
)

func TestStatusFailureEvidence(t *testing.T) {
	for _, tc := range []struct {
		engine, node, uid, step string
		show                    bool
	}{
		{"argo", "work-123", "wf-a", "validate", true},
		{"argo", "work-123", "wf-b", "validate", false},
		{"argo", "other-123", "wf-a", "validate", false},
		{"argo", "work-secret", "wf-a", "validate", false},
		{"argo", "work-123", "wf-a", "PRIVATE", false},
		{"tekton", "task-uid", "wf-a", "plan", true},
		{"tekton", "wrong-uid", "wf-a", "plan", false},
	} {
		var s fleetStack
		if err := json.Unmarshal([]byte(statusStack), &s); err != nil {
			t.Fatal(err)
		}
		x := &s.Status.Execution
		x.Phase, x.Integration.Engine = "Failed", tc.engine
		x.Children = map[string]string{"plan": "task-uid"}
		x.FailedStep, x.FailedNodeID, x.FailureWorkflowUID = tc.step, tc.node, tc.uid
		code := int64(5)
		x.ExitCode = &code
		data, err := json.Marshal(s)
		if err != nil {
			t.Fatal(err)
		}
		read := statusRead{stack: string(data)}
		table := queryStatus(t, "table", read)
		wire := queryStatus(t, "json", read)
		cmd := "logs stack -n team --node " + tc.node
		if strings.Contains(table, "kubectl iacstack "+cmd) != tc.show ||
			strings.Contains(wire, `"failedStep"`) != tc.show || strings.Contains(wire, `"exitCode":5`) != tc.show {
			t.Fatalf("unexpected failure projection for %+v", tc)
		}
		if tc.show {
			if _, err := parseOperatorOptions(strings.Fields(cmd)); err != nil {
				t.Fatal(err)
			}
		}
	}
}
