package main

import (
	"bytes"
	"context"
	"strings"
	"testing"
)

func TestEntrypoints(t *testing.T) {
	for _, tc := range []struct {
		binary string
		args   []string
		want   string
	}{
		{"bin/kubectl-iacstack", []string{"--help"}, "Usage: kubectl iacstack"},
		{"kubectl-iacstack", []string{"run", "--help"}, "--input-json KEY=JSON"},
		{"kubectl-iacstack.exe", []string{"version"}, "kubectl-iacstack " + version},
		{"iacstack", []string{"kubectl", "--version"}, "kubectl-iacstack " + version},
		{"iacstack", []string{"--help"}, "intent read"},
		{"kubectl-iacstack", []string{"generate", "workflow", "--help"}, "--policy-profile"},
		{"iacstack", []string{"generate", "workflow", "--help"}, "--scripts-revision"},
	} {
		var out, stderr bytes.Buffer
		if code := run(context.Background(), tc.binary, tc.args, &out, &stderr); code != 0 || !strings.Contains(out.String(), tc.want) {
			t.Errorf("%s %v returned %d, stdout=%q stderr=%q", tc.binary, tc.args, code, out.String(), stderr.String())
		}
	}
}

func TestPluginInvalidJSONNeverEchoesInput(t *testing.T) {
	var out, stderr bytes.Buffer
	code := run(context.Background(), "kubectl-iacstack", []string{"run", "stack", "--name", "event", "--input-json", "cfg=PRIVATE"}, &out, &stderr)
	if code != 2 || out.Len() != 0 || strings.Contains(stderr.String(), "PRIVATE") || !strings.Contains(stderr.String(), "--input-json") {
		t.Fatal("invalid override disclosed or submitted")
	}
}
