package controller

import (
	"bytes"
	"context"
	"os"
	"path/filepath"
	"testing"

	"github.com/iacstack/iac-stack-controller/internal/cli"
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	core "k8s.io/api/core/v1"
	"sigs.k8s.io/yaml"
)

// Resolve the actual CLI output via the native profile using only the fake API.
func TestGeneratedNativeProfiles(t *testing.T) {
	for _, engine := range []string{"argo", "tekton"} {
		for _, preset := range []string{"manual-approval", "direct-apply", "policy-gate"} {
			t.Run(engine+"/"+preset, func(t *testing.T) {
				ctx := context.Background()
				r, _ := fixture(t)
				p := NativeProfile{StackNamespace: r.StackNamespace, Namespace: "engine", Engine: engine, ServiceAccountName: "runner"}
				r.Native = map[string]NativeProfile{r.StackNamespace: p}
				r.NativeCache = r.Client
				dir := filepath.Join(t.TempDir(), "out")
				var log bytes.Buffer
				if cli.Run(ctx, []string{"generate", "workflow", "--engine", engine, "--service-account", p.ServiceAccountName, "--preset", preset, "--output", dir}, os.Getenv, &log, &log) != 0 {
					t.Fatal(log.String())
				}
				raw, err := os.ReadFile(filepath.Join(dir, "workflow.yaml"))
				if err != nil {
					t.Fatal(err)
				}
				doc := p.Object()
				if err = yaml.UnmarshalStrict(raw, &doc.Object); err != nil {
					t.Fatal(err)
				}
				if doc.GetNamespace() != "" {
					t.Fatal("fixed placement")
				}
				doc.SetUID("template")
				doc.SetNamespace(p.Namespace)
				sa := &core.ServiceAccount{}
				sa.Namespace, sa.Name, sa.UID = p.Namespace, p.ServiceAccountName, "runner-uid"
				if err = r.Create(ctx, sa); err != nil {
					t.Fatal(err)
				}
				if err = r.Create(ctx, doc); err != nil {
					t.Fatal(err)
				}
				_, adapter, err := r.resolveStackEngine(ctx, doc.GetName(), p.StackNamespace)
				if err != nil {
					t.Fatal(err)
				}
				req := ex.Request{}
				req.Workflow = "generated-run"
				req.Intent.Namespace, req.Intent.Stack, req.Intent.UID = p.StackNamespace, "example", "stack"
				if err = adapter.Create(ctx, req); err != nil {
					t.Fatal(err)
				}
				if _, err = r.RestoreNative(ctx, doc.GetName(), p.StackNamespace, adapter.Snapshot()); err != nil {
					t.Fatal(err)
				}
			})
		}
	}
}
