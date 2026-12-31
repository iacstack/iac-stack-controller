package controller

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/iacstack/iac-stack-controller/internal/catalog"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	core "k8s.io/api/core/v1"
	meta "k8s.io/apimachinery/pkg/apis/meta/v1"
)

func TestCatalogDAG(t *testing.T) {
	for _, tc := range []struct {
		n, edges int
		bad      string
		valid    bool
	}{
		{2, 1, "refs", true}, {2, 1, "missing", false}, {2, 0, "refs", false}, {2, 1, "refcollision", false}, {2, 1, "noclaim", false}, {1, 0, "", true}, {16, 64, "", true}, {17, 0, "", false}, {16, 65, "", false}, {2, 1, "cycle", false}, {2, 1, "collision", false}, {2, 1, "mutable", false}, {2, 1, "alias", false}, {2, 1, "destroy", false}, {2, 1, "unknown", false},
	} {
		t.Run(fmt.Sprintf("%d-%d-%s", tc.n, tc.edges, tc.bad), func(t *testing.T) {
			r, _ := fixture(t)
			root := t.TempDir()
			parent := CompositionObject()
			parent.SetUID("parent")
			parent.SetName("db")
			parent.SetNamespace(r.StackNamespace)
			ids, stacks := []any{}, []any{}
			edges := tc.edges
			for i := 0; i < tc.n; i++ {
				id := fmt.Sprintf("child-%d", i)
				ids = append(ids, id)
				source := M{"repository": "https://example.org/repo", "path": ".", "version": strings.Repeat("c", 40)}
				spec := M{"sourceRef": source, "workflowRef": M{"name": r.DefaultWorkflow}}
				var deps []any
				for j := 0; j < i && edges > 0; j++ {
					deps = append(deps, M{"name": ids[j]})
					edges--
				}
				if len(deps) > 0 {
					spec["dependsOn"] = deps
				}
				switch tc.bad {
				case "refs", "missing", "refcollision", "noclaim":
					r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Contract.ControllerClaim = tc.bad != "noclaim"
					if i == 0 && tc.bad != "missing" {
						spec["outputs"] = []any{"network"}
					}
					if i == 1 {
						spec["inputRefs"] = M{"vpc": M{"stack": "child-0", "output": "network"}}
						if tc.bad == "refcollision" {
							spec["inputs"] = M{"vpc": "fixed"}
						}
					}
				case "cycle":
					if i == 0 {
						spec["dependsOn"] = []any{M{"name": "child-1"}}
					}
				case "collision":
					spec["inputs"] = M{"size": "fixed"}
				case "mutable":
					source["version"] = "main"
				case "alias":
					spec["pipelineRef"] = spec["workflowRef"]
				case "destroy":
					spec["lifecycle"] = M{"destroy": true}
				case "unknown":
					spec["private"] = true
				}
				stacks = append(stacks, M{"id": id, "spec": spec, "bindings": []any{M{"input": "size", "parameter": "size"}}})
			}
			schema := M{"size": M{"type": "integer", "default": int64(2)}}
			raw := []byte(canonical(M{"apiVersion": "catalog.iacstack.io/v1", "version": "1.0.0", "name": "db", "parameters": schema, "stacks": stacks}))
			entry := CatalogEntry{Name: "db", Version: "1.0.0", Path: "catalog/db/1.0.0/template.yaml", Namespace: r.StackNamespace, Workflows: []string{r.DefaultWorkflow}, Visibility: []string{"public"}, Digest: catalog.Digest(raw)}
			ref := M{"name": "db", "version": "1.0.0", "digest": entry.Digest}
			parent.Object["spec"] = M{"templateRef": ref, "parameters": M{"size": int64(0)}}
			index := copyMap(ref)
			index["parameters"] = schema
			index["childIDs"] = ids
			cm := &core.ConfigMap{ObjectMeta: meta.ObjectMeta{Name: "public", Namespace: "platform"}, Data: map[string]string{"catalog.json": canonical(M{"schema": "iacstack.io/catalog/v1", "configRevision": "one", "entries": []any{index}})}}
			if err := r.Create(t.Context(), cm); err != nil {
				t.Fatal(err)
			}
			r.Platform.Namespace = "platform"
			r.Platform.Revision = "one"
			r.Platform.Composition.Sources = []CatalogSource{{Mode: "Mounted", Root: root, Commit: strings.Repeat("a", 40), Entries: []CatalogEntry{entry}}}
			file := filepath.Join(root, entry.Path)
			if err := os.MkdirAll(filepath.Dir(file), 0700); err != nil {
				t.Fatal(err)
			}
			if err := os.WriteFile(file, raw, 0600); err != nil {
				t.Fatal(err)
			}
			plan, reason := r.render(t.Context(), parent)
			if (plan != nil) != tc.valid {
				t.Fatal("render", reason)
			}
			if tc.valid && (len(plan.order) != tc.n || obj(plan.children["child-0"].spec["inputs"])["size"] != int64(0)) {
				t.Fatal("render changed parameters")
			}
		})
	}
}
