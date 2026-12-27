package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestExplicitExecutionDataCLI(t *testing.T) {
	req := request()
	req.Intent.ExecutionData = []string{"MODE", "COUNT", "ABSENT"}
	raw, err := json.Marshal(req)
	if err != nil {
		t.Fatal(err)
	}
	vars := map[string]string{"INTENT": string(raw), "WORKFLOW": req.Workflow, "MODE": "", "COUNT": "007", "UNDECLARED": "not-read"}
	calls := map[string]bool{}
	lookup := func(key string) (string, bool) { calls[key] = true; value, ok := vars[key]; return value, ok }
	dir := t.TempDir()
	var out, stderr bytes.Buffer
	run := func(flags ...string) ex.Result {
		args := append([]string{"--output-dir", dir, "result", "--outcome", "NoChanges"}, flags...)
		if code := RunWithLookupEnv(context.Background(), args, lookup, &out, &stderr); code != 0 {
			t.Fatalf("exit %d", code)
		}
		got, err := os.ReadFile(filepath.Join(dir, "execution-result"))
		if err != nil {
			t.Fatal(err)
		}
		var result ex.Result
		if !ex.DecodeOutput(string(got), &result) {
			t.Fatal("invalid result")
		}
		return result
	}
	result := run()
	if result.ExecutionData != nil || calls["MODE"] || calls["COUNT"] {
		t.Fatal("implicit collection")
	}
	result = run("--collect-execution-data")
	if result.ExecutionData == nil || result.ExecutionData.Values["MODE"] != "" || result.ExecutionData.Values["COUNT"] != "007" || calls["UNDECLARED"] {
		t.Fatal("incorrect collection")
	}
	if _, present := result.ExecutionData.Values["ABSENT"]; present {
		t.Fatal("unset value became present")
	}
	vars["MODE"] = "false"
	vars["COUNT"] = "7"
	result = run("--collect-execution-data", "--execution-data-json")
	if result.ExecutionData.Values["MODE"] != false || result.ExecutionData.Values["COUNT"] != int64(7) {
		t.Fatal("incorrect typed collection")
	}
}

func TestCombinedOutputAndExecutionDataBudget(t *testing.T) {
	req := request()
	req.Intent.Outputs = []string{"values"}
	vars := map[string]string{}
	for i := 0; i < 7; i++ {
		key := fmt.Sprintf("COUNT_%d", i)
		req.Intent.ExecutionData = append(req.Intent.ExecutionData, key)
		vars[key] = strings.Repeat("x", 250)
	}
	raw, err := json.Marshal(req)
	if err != nil {
		t.Fatal(err)
	}
	vars["INTENT"], vars["WORKFLOW"] = string(raw), req.Workflow
	lookup := func(k string) (string, bool) { v, ok := vars[k]; return v, ok }
	getenv := func(k string) string { v, _ := lookup(k); return v }
	selected := make([]string, 7)
	for i := range selected {
		selected[i] = strings.Repeat("y", 250)
	}
	input, err := json.Marshal(map[string]any{"values": map[string]any{"type": []any{"list", "string"}, "sensitive": false, "value": selected}})
	if err != nil {
		t.Fatal(err)
	}
	var out, stderr bytes.Buffer
	dir := t.TempDir()
	args := []string{"--output-dir", dir, "result", "--outcome", "Verified", "--collect-outputs", "--collect-execution-data", "--message", strings.Repeat("a", 250), "--detail", "one=" + strings.Repeat("b", 150), "--detail", "two=" + strings.Repeat("c", 150)}
	if code := runWithLookupEnv(context.Background(), args, getenv, lookup, bytes.NewReader(input), &out, &stderr); code != 0 {
		t.Fatalf("exit %d", code)
	}
	data, err := os.ReadFile(filepath.Join(dir, "execution-result"))
	if err != nil {
		t.Fatal(err)
	}
	var result ex.Result
	if len(data) > ex.MaxOutputBytes || !ex.DecodeOutput(string(data), &result) || result.Outcome != ex.Verified || result.OutputValues.State != ex.OutputValuesCollected || result.ExecutionData.State != ex.OutputValuesUnavailable {
		t.Fatal("combined optional collection changed verified outcome or exceeded result budget")
	}
}
