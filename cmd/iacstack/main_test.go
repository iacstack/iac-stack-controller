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
		{"kubectl-iacstack.exe", []string{"version"}, "kubectl-iacstack " + version},
		{"iacstack", []string{"kubectl", "--version"}, "kubectl-iacstack " + version},
		{"iacstack", []string{"--help"}, "intent read"},
	} {
		var out, stderr bytes.Buffer
		if code := run(context.Background(), tc.binary, tc.args, &out, &stderr); code != 0 || !strings.Contains(out.String(), tc.want) {
			t.Errorf("%s %v returned %d, stdout=%q stderr=%q", tc.binary, tc.args, code, out.String(), stderr.String())
		}
	}
}
