package argo_test

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"github.com/iacstack/iac-stack-controller/internal/cli"
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	"k8s.io/apimachinery/pkg/runtime"
	"sigs.k8s.io/controller-runtime/pkg/client/fake"
)

func TestOptionalAuthorizationContract(t *testing.T) {
	req := execution.Request{
		Identity: execution.Identity{Workflow: "test-run", IntentHash: strings.Repeat("a", 64)},
		Intent:   execution.Intent{UID: "uid", Stack: "stack", Namespace: "stacks", Operation: execution.Apply},
	}
	req.Intent.Generation = 1
	req.Intent.SourceRef = api.SourceRef{Repository: "repo", Path: "stack", Version: "latest"}
	req.Intent.Inputs = map[string]string{}
	names := argo.OutputParameters{State: "progress", Authorization: "authorization", Result: "result", ResolvedSource: "source"}
	intent, err := json.Marshal(req)
	if err != nil {
		t.Fatal(err)
	}
	dir := t.TempDir()
	emit := func(file string, args ...string) string {
		t.Helper()
		var stderr bytes.Buffer
		env := func(key string) string {
			return map[string]string{"INTENT": string(intent), "WORKFLOW": req.Workflow}[key]
		}
		if code := cli.Run(context.Background(), append([]string{"--output-dir", dir}, args...), env, io.Discard, &stderr); code != 0 {
			t.Fatalf("CLI retornou %d: %s", code, &stderr)
		}
		raw, err := os.ReadFile(filepath.Join(dir, file))
		if err != nil {
			t.Fatal(err)
		}
		return string(raw)
	}
	source := emit("resolved-source", "resolve", "--reference", "revision", "--binding", "destination")
	result := emit("execution-result", "result", "--outcome", "Verified")
	token := emit("authorization-request", "authorization", "request", "--token", "authorization")
	for _, tc := range []struct {
		name          string
		required      bool
		source, token string
		wantError     bool
	}{
		{"default requires authorization", true, source, "", true},
		{"disabled accepts verified", false, source, "", false},
		{"disabled still requires resolution", false, "", "", true},
		{"disabled rejects authorization request", false, source, token, true},
		{"enabled accepts valid request", true, source, token, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			ctx := context.Background()
			cl := fake.NewClientBuilder().WithScheme(runtime.NewScheme()).WithStatusSubresource(argo.WorkflowObject()).Build()
			adapter := &argo.Adapter{Reader: cl, Client: cl, Config: argo.WorkflowConfig{
				Namespace: "argo-workflows", TemplateRef: argo.TemplateRef{Name: "custom-workflow"}, ServiceAccountName: "executor",
				Contract:   argo.ContractConfig{Authorization: &tc.required},
				Parameters: argo.Parameters{Input: argo.InputParameters{Intent: "request-json"}, Output: names},
			}}
			if err := adapter.Create(ctx, req); err != nil {
				t.Fatal(err)
			}
			w, err := adapter.Raw(ctx, req.Workflow)
			if err != nil || w == nil {
				t.Fatalf("missing workflow: %v", err)
			}
			params := []any{argo.M{"name": names.Result, "value": result}}
			if tc.source != "" {
				params = append(params, argo.M{"name": names.ResolvedSource, "value": tc.source})
			}
			if tc.token != "" {
				params = append(params, argo.M{"name": names.Authorization, "value": tc.token})
			}
			w.Object["status"] = argo.M{"phase": "Succeeded", "outputs": argo.M{"parameters": params}}
			if err := cl.Status().Update(ctx, w); err != nil {
				t.Fatal(err)
			}
			out, err := adapter.Get(ctx, req)
			if err != nil || out == nil || !out.Valid {
				t.Fatalf("invalid workflow: %v", err)
			}
			if out.ContractError != tc.wantError || (!tc.wantError && out.Phase != execution.Succeeded) {
				t.Fatalf("unexpected result: %+v", out)
			}
		})
	}
}
