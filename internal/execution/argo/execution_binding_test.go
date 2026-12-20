package argo

import (
	"encoding/json"
	"reflect"
	"strings"
	"testing"

	"github.com/iacstack/iac-stack-controller/internal/execution"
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

func TestRenamedOutputsPreserveWorkflowContract(t *testing.T) {
	legacy := testConfig()
	legacy.Parameters.Output.ApprovalRequest = "review"
	modern := legacy
	modern.Parameters.Output = OutputParameters{
		ExecutionProgress: "progress", AuthorizationRequest: "authorization",
		ExecutionResult: "result", ExecutionBinding: "source", ApprovalRequest: "review",
	}
	if err := modern.Validate(); err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(modern.Snapshot(), legacy.Snapshot()) {
		t.Fatal("modern registry labels changed the persisted attempt snapshot")
	}
	for _, tc := range []struct {
		name string
		edit func(*OutputParameters)
	}{
		{"executionProgress", func(p *OutputParameters) { p.State = "conflict" }},
		{"authorizationRequest", func(p *OutputParameters) { p.Authorization = "conflict" }},
		{"executionResult", func(p *OutputParameters) { p.Result = "conflict" }},
	} {
		t.Run(tc.name, func(t *testing.T) {
			conflict := modern
			tc.edit(&conflict.Parameters.Output)
			if err := conflict.Validate(); err == nil || !strings.Contains(err.Error(), tc.name) {
				t.Fatalf("expected a conflict for %s, got %v", tc.name, err)
			}
		})
	}
	withoutProgress := modern
	withoutProgress.Parameters.Output.ExecutionProgress = ""
	if err := withoutProgress.Validate(); err == nil {
		t.Fatal("approvalRequest must still require progress")
	}

	req := testRequest()
	param := func(name string, fields M) M {
		t.Helper()
		fields["workflow"], fields["intentHash"] = req.Workflow, req.IntentHash
		raw, err := json.Marshal(fields)
		if err != nil {
			t.Fatal(err)
		}
		return M{"name": name, "value": string(raw)}
	}
	w := WorkflowObject()
	binding := param("module-state", M{"reference": "immutable-rev", "binding": "stable-destination"})
	token := param("mutation-grant", M{"token": "opaque-token"})
	names := OutputParameters{ExecutionBinding: "module-state", ExecutionProgress: "runner-progress",
		AuthorizationRequest: "mutation-grant", ExecutionResult: "runner-result"}
	w.Object["status"] = M{"phase": "Running", "outputs": M{"parameters": []any{
		binding, param("runner-progress", M{"phase": "Waiting"}), token,
	}}}
	if got := observe(w, names, req); got.ContractError || got.Phase != execution.AuthorizationRequested || got.Progress == nil {
		t.Fatalf("expected authorization request and progress: %+v", got)
	}
	w.Object["status"] = M{"phase": "Succeeded", "outputs": M{"parameters": []any{
		binding, token, param("runner-result", M{"outcome": "Verified"}),
	}}}
	if got := observe(w, names, req); got.ContractError || got.Phase != execution.Succeeded || got.Resolution == nil {
		t.Fatalf("expected a verified outcome: %+v", got)
	}
}
