package cli

import (
	"bytes"
	"context"
	"encoding/json"
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"os"
	"path/filepath"
	"testing"
)

func TestOutputValuesCLI(t *testing.T) {
	req := request()
	req.Intent.Outputs = []string{"count", "flag"}
	raw, err := json.Marshal(req)
	if err != nil {
		t.Fatal(err)
	}
	dir := t.TempDir()
	path := filepath.Join(dir, "values.json")
	if err := os.WriteFile(path, []byte(`{"count":3,"flag":false}`), 0600); err != nil {
		t.Fatal(err)
	}
	getenv := func(k string) string { return map[string]string{"INTENT": string(raw), "WORKFLOW": req.Workflow}[k] }
	var out, stderr bytes.Buffer
	run := func(path string) ex.Result {
		if code := Run(context.Background(), []string{"--output-dir", dir, "result", "--outcome", "Verified", "--output-values-file", path}, getenv, &out, &stderr); code != 0 {
			t.Fatalf("result exit %d", code)
		}
		got, err := os.ReadFile(filepath.Join(dir, "execution-result"))
		if err != nil {
			t.Fatal(err)
		}
		var result ex.Result
		if !ex.DecodeOutput(string(got), &result) {
			t.Fatal("result not decodable")
		}
		return result
	}
	result := run(path)
	if result.OutputValues == nil || result.OutputValues.State != ex.OutputValuesCollected || result.OutputValues.Values["count"] != int64(3) || result.OutputValues.Values["flag"] != false || result.Outputs != nil {
		t.Fatal("wrong receipt")
	}
	result = run(path + ".missing")
	if result.Outcome != ex.Verified || result.OutputValues == nil || result.OutputValues.State != ex.OutputValuesUnavailable || result.OutputValues.Values != nil {
		t.Fatal("failed collection altered core outcome")
	}
}

func TestCollectOutputsStdin(t *testing.T) {
	req := request()
	req.Intent.Outputs = []string{"count"}
	raw, err := json.Marshal(req)
	if err != nil {
		t.Fatal(err)
	}
	getenv := func(k string) string { return map[string]string{"INTENT": string(raw), "WORKFLOW": req.Workflow}[k] }
	dir := t.TempDir()
	var out, stderr bytes.Buffer
	input := bytes.NewBufferString(`{"count":{"sensitive":false,"type":"number","value":3},"private":{"sensitive":true,"type":"string","value":"synthetic-secret"}}`)
	if code := run(context.Background(), []string{"--output-dir", dir, "result", "--outcome", "Verified", "--collect-outputs"}, getenv, input, &out, &stderr); code != 0 {
		t.Fatalf("result exit %d", code)
	}
	got, err := os.ReadFile(filepath.Join(dir, "execution-result"))
	if err != nil {
		t.Fatal(err)
	}
	if bytes.Contains(got, []byte("synthetic-secret")) || bytes.Contains(stderr.Bytes(), []byte("synthetic-secret")) {
		t.Fatal("unselected data appeared in output")
	}
	var result ex.Result
	if !ex.DecodeOutput(string(got), &result) || result.OutputValues.Values["count"] != int64(3) {
		t.Fatal("declared value not collected")
	}
}

func TestOptionalCollectionWithoutOptInKeepsLegacyBytes(t *testing.T) {
	req := request()
	raw, err := json.Marshal(req)
	if err != nil {
		t.Fatal(err)
	}
	getenv := func(k string) string { return map[string]string{"INTENT": string(raw), "WORKFLOW": req.Workflow}[k] }
	dir := t.TempDir()
	var out, stderr bytes.Buffer
	runResult := func(extra ...string) []byte {
		args := append([]string{"--output-dir", dir, "result", "--outcome", "Verified"}, extra...)
		if code := run(context.Background(), args, getenv, bytes.NewBufferString("not parsed"), &out, &stderr); code != 0 {
			t.Fatalf("result exit %d", code)
		}
		value, err := os.ReadFile(filepath.Join(dir, "execution-result"))
		if err != nil {
			t.Fatal(err)
		}
		return value
	}
	if !bytes.Equal(runResult(), runResult("--collect-outputs", "--collect-execution-data")) {
		t.Fatal("legacy result changed without opt-in")
	}
}
