package argo

import (
	"encoding/json"
	"reflect"
	"strings"
	"testing"
)

func TestExecutionBindingRegistryAlias(t *testing.T) {
	legacy := testConfig()
	wantSnapshot := legacy.Snapshot()
	for _, tc := range []struct {
		name, resolvedSource, executionBinding, wantError string
	}{
		{"legacy only", "source", "", ""},
		{"binding only", "", "source", ""},
		{"both identical", "source", "source", ""},
		{"both conflicting", "source", "other", "must name the same output"},
		{"neither", "", "", "workflow.parameters.output"},
		{"duplicate output name", "", "result", "workflow.parameters.output"},
		{"invalid DNS name", "", "Source", "workflow.parameters.output"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			config := legacy
			config.Parameters.Output.ResolvedSource = tc.resolvedSource
			config.Parameters.Output.ExecutionBinding = tc.executionBinding
			if err := config.Validate(); tc.wantError != "" {
				if err == nil || !strings.Contains(err.Error(), tc.wantError) {
					t.Fatalf("validation error = %v, expected %q", err, tc.wantError)
				}
				return
			} else if err != nil {
				t.Fatal(err)
			}
			if got := config.Snapshot(); !reflect.DeepEqual(got, wantSnapshot) {
				t.Fatalf("snapshot changed: got %#v, want %#v", got, wantSnapshot)
			}
		})
	}
}

func TestExecutionBindingUsesConfiguredArgoOutputWithoutChangingPayload(t *testing.T) {
	req := testRequest()
	label := "module-state-binding"
	raw, err := json.Marshal(M{
		"workflow": req.Workflow, "intentHash": req.IntentHash,
		"reference": "immutable-rev", "binding": "stable-destination",
	})
	if err != nil {
		t.Fatal(err)
	}
	names := testConfig().Parameters.Output
	names.ResolvedSource = ""
	names.ExecutionBinding = label
	w := WorkflowObject()
	w.Object["status"] = M{"phase": "Running", "outputs": M{"parameters": []any{
		M{"name": label, "value": string(raw)},
	}}}
	run := observe(w, names, req)
	if run.ContractError || run.Resolution == nil {
		t.Fatalf("existing output payload was not accepted under renamed label: %+v", run)
	}
}
