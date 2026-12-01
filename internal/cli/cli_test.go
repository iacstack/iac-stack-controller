package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"github.com/iacstack/iac-stack-controller/internal/execution"
)

func request() execution.Request {
	return execution.Request{
		Identity: execution.Identity{Workflow: "network-1", IntentHash: strings.Repeat("a", 64)},
		Intent: execution.Intent{
			Stack: "network", Namespace: "platform-system", UID: "test-uid", Generation: 2,
			SourceRef: api.SourceRef{Repository: "test-repo", Path: "network", Version: "latest"},
			Inputs:    map[string]string{"environment": "uat"},
			Operation: execution.Apply,
		},
	}
}

func TestCLITransport(t *testing.T) {
	req := request()
	raw, err := json.Marshal(req)
	if err != nil {
		t.Fatal(err)
	}
	input := filepath.Join(t.TempDir(), "intent.json")
	if err := os.WriteFile(input, raw, 0600); err != nil {
		t.Fatal(err)
	}
	getenv := func(key string) string {
		return map[string]string{"INTENT": "invalid fallback", "WORKFLOW": req.Workflow}[key]
	}
	var stdout, stderr bytes.Buffer
	dir := t.TempDir()
	run := func(args ...string) int {
		stdout.Reset()
		stderr.Reset()
		return Run(context.Background(), append([]string{"--intent-file", input, "--output-dir", dir}, args...), getenv, &stdout, &stderr)
	}
	if code := run("intent", "get", "sourceRef.repository"); code != 0 || stdout.String() != "test-repo\n" {
		t.Fatalf("intent get: %d, %s", code, &stderr)
	}
	if code := run("intent", "read"); code != 0 || !bytes.Equal(bytes.TrimSpace(stdout.Bytes()), raw) {
		t.Fatalf("intent read: %d, %s", code, &stderr)
	}
	for _, test := range []struct {
		file string
		args []string
		want any
	}{
		{"resolved-source", []string{"resolve", "--reference", "rev", "--binding", "bound"}, execution.ResolvedSource{Identity: req.Identity, Resolution: execution.Resolution{Reference: "rev", Binding: "bound"}}},
		{"execution-state", []string{"progress", "--phase", "Waiting", "--drift-detected", "--detail", "policyDecision=RequireApproval"}, execution.Progress{Identity: req.Identity, Phase: execution.Waiting, DriftDetected: true, Diagnostics: execution.Diagnostics{Details: map[string]string{"policyDecision": "RequireApproval"}}}},
		{"authorization-request", []string{"authorization", "request", "--token", "internal-token"}, execution.Authorization{Identity: req.Identity, Token: "internal-token"}},
		{"execution-result", []string{"result", "--outcome", "Verified", "--reason", "PlanVerified"}, execution.Result{Identity: req.Identity, Outcome: execution.Verified, Diagnostics: execution.Diagnostics{Reason: "PlanVerified"}}},
	} {
		t.Run(test.file, func(t *testing.T) {
			if code := run(test.args...); code != 0 {
				t.Fatalf("exit %d: %s", code, &stderr)
			}
			path := filepath.Join(dir, test.file)
			got, err := os.ReadFile(path)
			want, marshalErr := json.Marshal(test.want)
			info, statErr := os.Stat(path)
			if err != nil || marshalErr != nil || statErr != nil || !bytes.Equal(got, want) || info.Mode().Perm() != 0600 {
				t.Fatalf("arquivo fora do contrato: read=%v encode=%v stat=%v", err, marshalErr, statErr)
			}
		})
	}
	if code := run("result", "--outcome", "Verified", "--detail", "secret=value"); code != exitInvalid || strings.Contains(stderr.String(), "secret") {
		t.Fatalf("diagnóstico sensível: %d, %s", code, &stderr)
	}
	if code := run("intent", "get", "missing"); code != exitInvalid {
		t.Fatalf("campo ausente: %d", code)
	}
	message := strings.Repeat("<", 256)
	args := []string{"result", "--outcome", "Verified", "--message", message}
	for _, key := range []string{"one", "two", "three"} {
		args = append(args, "--detail", key+"="+strings.Repeat("<", 160))
	}
	if code := run(args...); code != exitInvalid || !strings.Contains(stderr.String(), "4 KiB") {
		t.Fatalf("envelope grande: %d, %s", code, &stderr)
	}
}

func TestInvalidIntent(t *testing.T) {
	raw, err := json.Marshal(request())
	if err != nil {
		t.Fatal(err)
	}
	for _, test := range []struct {
		raw, workflow string
	}{
		{"", ""},
		{string(raw), "other-workflow"},
		{strings.Replace(string(raw), "{", `{"workflow":"other",`, 1), "network-1"},
		{strings.Replace(string(raw), `"uat"`, "null", 1), "network-1"},
		{strings.Replace(string(raw), `"inputs"`, `"context"`, 1), "network-1"},
		{strings.Repeat(" ", execution.MaxRequestBytes) + string(raw), "network-1"},
	} {
		if _, err := execution.DecodeRequest([]byte(test.raw), test.workflow); err == nil {
			t.Fatal("intenção inválida aceita")
		}
	}
}
