package controller

import (
	"context"
	"strings"
	"testing"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	core "k8s.io/api/core/v1"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

func TestNativeProfileScope(t *testing.T) {
	leader := true
	p := NativeProfile{StackNamespace: "stacks", Namespace: "execution", ServiceAccountName: "runner"}
	c := Config{Controller: ControllerConfig{StackNamespace: "stacks", Workers: 1, LeaderElection: &leader}, NativeWorkflows: []NativeProfile{p}}
	if err := c.Validate(); err != nil {
		t.Fatal(err)
	}
	if name, m, err := c.Integrations(); err != nil || name != "" || len(m) != 0 {
		t.Fatal("unexpected implicit alias")
	}
	for _, modify := range []func(*Config){
		func(c *Config) { c.NativeWorkflows = append(c.NativeWorkflows, p) },
		func(c *Config) { c.NativeWorkflows[0].StackNamespace = "other" },
		func(c *Config) { c.NativeWorkflows[0].ServiceAccountName = "" },
		func(c *Config) { c.NativeWorkflows[0].Engine = "unknown" },
		func(c *Config) { c.DefaultWorkflow = "unregistered" },
	} {
		invalid := c
		invalid.NativeWorkflows = []NativeProfile{p}
		modify(&invalid)
		if invalid.Validate() == nil {
			t.Fatalf("accepted invalid native source %+v", invalid)
		}
	}
}

func TestNativeReferenceBoundBeforeAndAfterRestart(t *testing.T) {
	ctx := context.Background()
	for _, engine := range []string{"argo", "tekton"} {
		t.Run(engine, func(t *testing.T) {
			r, _ := fixture(t)
			p := NativeProfile{StackNamespace: r.StackNamespace, Namespace: "engine", Engine: engine, ServiceAccountName: "runner"}
			r.Native = map[string]NativeProfile{r.StackNamespace: p}
			r.NativeCache = r.Client
			resolve := func() (ex.Engine, error) {
				_, e, err := r.resolveStackEngine(ctx, "network", r.StackNamespace)
				return e, err
			}
			if _, err := resolve(); err == nil {
				t.Fatal("missing template accepted")
			}
			tmpl := p.Object()
			tmpl.SetNamespace(p.Namespace)
			tmpl.SetName("network")
			tmpl.SetUID("definition")
			spec := M{"serviceAccountName": "runner", "entrypoint": "plan", "arguments": M{"parameters": []any{M{"name": "intent"}}}, "templates": []any{M{"name": "plan", "container": M{"image": "fixture"}}}}
			if engine == "tekton" {
				tasks := []any{}
				for _, name := range []string{"plan", "apply"} {
					tasks = append(tasks, M{"name": name, "taskSpec": M{"steps": []any{M{"image": "fixture"}}}})
				}
				spec = M{"tasks": tasks}
			}
			tmpl.Object["spec"] = spec
			if err := r.Create(ctx, tmpl); err != nil {
				t.Fatal(err)
			}
			if _, err := resolve(); err == nil {
				t.Fatal("missing account accepted")
			}
			account := &core.ServiceAccount{}
			account.Name = p.ServiceAccountName
			account.Namespace = p.Namespace
			account.UID = "account"
			if err := r.Create(ctx, account); err != nil {
				t.Fatal(err)
			}
			a, err := resolve()
			if err != nil {
				t.Fatal(err)
			}
			if _, _, err := r.resolveStackEngine(ctx, "network", "other"); err == nil {
				t.Fatal("cross namespace")
			}
			if _, static, err := r.resolveStackEngine(ctx, r.DefaultWorkflow, r.StackNamespace); err != nil || static.Snapshot()["registration"] != nil {
				t.Fatal("static precedence")
			}
			saved := a.Snapshot()
			req := ex.Request{}
			req.Workflow = "run"
			req.Intent.Namespace = r.StackNamespace
			req.Intent.Stack = "sample"
			req.Intent.UID = "stack"
			if err := a.Create(ctx, req); err != nil {
				t.Fatal(err)
			}
			if engine == "argo" {
				wf := argo.WorkflowObject()
				if err := r.Get(ctx, client.ObjectKey{Namespace: p.Namespace, Name: req.Workflow}, wf); err != nil {
					t.Fatal(err)
				}
				if obj(wf.Object["spec"])["workflowTemplateRef"] != nil || wf.GetAnnotations()["iacstack.io/native-binding"] == "" {
					t.Fatal("mutable reference retained")
				}
			}
			if engine == "argo" {
				spec["entrypoint"] = "other"
			} else {
				pr := p.Object()
				pr.SetKind("PipelineRun")
				if err := r.Get(ctx, client.ObjectKey{Namespace: p.Namespace, Name: req.Workflow}, pr); err != nil {
					t.Fatal(err)
				}
				// The fake apiserver does not allocate UIDs.
				pr.SetUID("native-run")
				if err := r.Update(ctx, pr); err != nil {
					t.Fatal(err)
				}
				spec["description"] = "new revision"
			}
			tmpl.Object["spec"] = spec
			if err := r.Update(ctx, tmpl); err != nil {
				t.Fatal(err)
			}
			next, err := resolve()
			if err != nil || equal(saved, next.Snapshot()) {
				t.Fatalf("new template revision not observed: %v", err)
			}
			r.NativeCache = nil
			if _, err := resolve(); err == nil {
				t.Fatal("lost cache")
			}
			if err := r.Delete(ctx, tmpl); err != nil {
				t.Fatal(err)
			}
			restarted := &Reconciler{Native: r.Native, Reader: r.Reader, Client: r.Client, NativeCache: r.Client}
			restored, err := restarted.RestoreNative(ctx, "network", r.StackNamespace, saved)
			if err != nil || !equal(saved, restored.Snapshot()) {
				t.Fatal("lost pinned run", err)
			}
			if run, err := restored.Get(ctx, req); err != nil || run == nil || !run.Valid {
				t.Fatalf("run after template deletion: %v %+v", err, run)
			}
			if _, err := restarted.RestoreNative(ctx, "other", r.StackNamespace, saved); err == nil {
				t.Fatal("retargeted run")
			}
			if err := r.Delete(ctx, account); err != nil {
				t.Fatal(err)
			}
			account.ResourceVersion = ""
			account.UID = "replaced"
			if err := r.Create(ctx, account); err != nil {
				t.Fatal(err)
			}
			if _, err := restarted.RestoreNative(ctx, "network", r.StackNamespace, saved); err == nil {
				t.Fatal("recreated service account")
			}
		})
	}
}

func TestNativeArgoTrustBoundary(t *testing.T) {
	w := NativeProfile{ServiceAccountName: "runner"}.integration("lab", strings.Repeat("f", 64))
	for _, unsafe := range []M{{"serviceAccountName": "admin"}, {"templateRef": M{"name": "indirect"}}, {"podSpecPatch": "opaque"}} {
		spec := M{"serviceAccountName": "runner", "entrypoint": "main", "arguments": M{"parameters": []any{M{"name": "intent"}}}, "templates": []any{unsafe}}
		if argo.AllowedTemplate(spec, w.WorkflowConfig) {
			t.Fatal("unsafe native template")
		}
	}
}
