package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestExecutionCommandAliases(t *testing.T) {
	req := request()
	req.Intent.Outputs = []string{"count"}
	req.Intent.ExecutionData = []string{"DEMO_COUNT"}
	raw, err := json.Marshal(req)
	if err != nil {
		t.Fatal(err)
	}
	lookup := func(key string) (string, bool) {
		value, found := map[string]string{"INTENT": string(raw), "WORKFLOW": req.Workflow, "DEMO_COUNT": "007"}[key]
		return value, found
	}
	getenv := func(k string) string { value, _ := lookup(k); return value }
	testCases := []struct {
		command, grouped, flat, output string
		args, bad                      []string
	}{
		{"resolve", "binding", "execution-binding", "resolved-source",
			[]string{"--reference", "rev", "--binding", "bound"}, []string{"--reference", "rev"}},
		{"progress", "progress", "execution-progress", "execution-state",
			[]string{"--phase", "Waiting", "--drift-detected", "--detail", "example=ok"}, []string{"--phase", "Ready"}},
		{"result", "result", "execution-result", "execution-result",
			[]string{"--outcome", "Verified", "--collect-outputs", "--collect-execution-data"}, []string{"--outcome", "Ready"}},
	}
	for _, tc := range testCases {
		t.Run(tc.grouped, func(t *testing.T) {
			variants := [][]string{{tc.command}, {"execution", tc.grouped}, {tc.flat}}
			var reference []byte
			for i, variant := range variants {
				dir := t.TempDir()
				run := func(args []string, stdin string) (int, string) {
					var stdout, stderr bytes.Buffer
					cli := append([]string{"--output-dir", dir}, variant...)
					cli = append(cli, args...)
					code := runWithLookupEnv(context.Background(), cli, getenv, lookup, strings.NewReader(stdin), &stdout, &stderr)
					return code, stderr.String()
				}
				if code, msg := run(tc.bad, ""); code != exitInvalid {
					t.Fatalf("%v invalid flags: %d %s", variant, code, msg)
				}
				if _, err := os.Stat(filepath.Join(dir, tc.output)); !os.IsNotExist(err) {
					t.Fatalf("%v wrote invalid output", variant)
				}
				if code, msg := run(tc.args, `{"count":{"sensitive":false,"type":"number","value":3}}`); code != 0 {
					t.Fatalf("%v: %d %s", variant, code, msg)
				}
				body, err := os.ReadFile(filepath.Join(dir, tc.output))
				if err != nil {
					t.Fatal(err)
				}
				if i == 0 {
					reference = body
				} else if !bytes.Equal(reference, body) {
					t.Fatalf("%v changed envelope bytes", variant)
				}
			}
		})
	}
}

func TestExecutionGroupRejectsUnknownCommands(t *testing.T) {
	for _, args := range [][]string{{"execution"}, {"execution", "status"}, {"execution", "approval"}, {"execution", "binding", "--unknown"}} {
		var stdout, stderr bytes.Buffer
		dir := t.TempDir()
		code := run(context.Background(), append([]string{"--output-dir", dir}, args...), func(string) string { return "" }, strings.NewReader(""), &stdout, &stderr)
		if code != exitInvalid {
			t.Fatalf("%v returned %d", args, code)
		}
		entries, err := os.ReadDir(dir)
		if err != nil || len(entries) != 0 {
			t.Fatalf("unexpected output files")
		}
	}
	var stdout, stderr bytes.Buffer
	if code := run(context.Background(), []string{"execution", "--help"}, func(string) string { return "" }, strings.NewReader(""), &stdout, &stderr); code != 0 || !strings.Contains(stdout.String(), "execution binding") {
		t.Fatalf("missing grouped help")
	}
}
