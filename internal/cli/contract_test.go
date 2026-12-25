package cli

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func TestContractOffline(t *testing.T) {
	dir := t.TempDir()
	bad := filepath.Join(dir, "bad.yaml")
	if err := os.WriteFile(bad, []byte("kind: Pipeline\nkind: Pipeline\n"), 0600); err != nil {
		t.Fatal(err)
	}
	for _, c := range []struct {
		path string
		code int
		opts []string
	}{
		{"../../examples/typed-inputs/argo.yaml", 0, []string{"--case", "C01"}},
		{"../../examples/typed-inputs/tekton.yaml", 0, []string{"--case", "C09"}},
		{"../../examples/typed-inputs/argo.yaml", 6, []string{"--case", "C09"}},
		{"../../examples/typed-inputs/tekton.yaml", 2, []string{"--case", "C31"}},
		{bad, 2, nil}, {bad, 2, []string{"--mode", "cluster"}},
		{"../../examples/typed-inputs/argo.yaml", 6, []string{"--mode", "cluster", "--namespace", "lab", "--context", "lab"}},
	} {
		var buf bytes.Buffer
		args := append([]string{"test", c.path, "--output", "json"}, c.opts...)
		if got := runContract(args, &buf, &buf); got != c.code || !json.Valid(buf.Bytes()) {
			t.Errorf("%s: %d %s", c.path, got, buf.String())
		}
	}
}

func TestReferenceCases(t *testing.T) {
	for _, e := range []string{"argo", "tekton"} {
		for _, c := range []string{"C06", "C08", "C14", "C19"} {
			var buf bytes.Buffer
			if runContract([]string{"test", "../../examples/typed-inputs/" + e + ".yaml", "--case", c, "--output", "json"}, &buf, &buf) != 0 || !bytes.Contains(buf.Bytes(), []byte("offline-reference")) {
				t.Fatal(buf.String())
			}
		}
	}
	if graph(map[string]any{"tasks": []any{map[string]any{"name": "a", "runAfter": []any{"b"}}, map[string]any{"name": "b", "runAfter": []any{"a"}}}}, "tekton") {
		t.Fatal("cycle")
	}
	if graph(map[string]any{"templates": []any{map[string]any{"name": "a", "steps": []any{[]any{map[string]any{"template": "absent"}}}}}}, "argo") {
		t.Fatal("missing template")
	}
}
