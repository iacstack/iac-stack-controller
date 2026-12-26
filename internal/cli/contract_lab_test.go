package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"strings"
	"testing"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	meta "k8s.io/apimachinery/pkg/apis/meta/v1"
	u "k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime"
	"k8s.io/apimachinery/pkg/types"
	"k8s.io/client-go/dynamic"
	"k8s.io/client-go/dynamic/fake"
	kt "k8s.io/client-go/testing"
)

func TestClusterLabEntry(t *testing.T) {
	for _, engine := range []string{"argo", "tekton"} {
		for _, variant := range []string{"ok", "lost", "wrong", "cleanup", "different-scope", "no-opt-in", "unsupported"} {
			t.Run(engine+"/"+variant, func(t *testing.T) {
				cl := fake.NewSimpleDynamicClient(runtime.NewScheme())
				scope := &u.Unstructured{}
				scope.SetAPIVersion("v1")
				scope.SetKind("Namespace")
				scope.SetName("iacstack-lab")
				scope.SetUID("scope")
				scope.SetLabels(map[string]string{labMarker: "v1"})
				scope.SetAnnotations(map[string]string{"iacstack.io/" + engine + "-lab-image": "local/test@sha256:" + strings.Repeat("a", 64)})
				if err := cl.Tracker().Create(labResources["namespace"], scope, ""); err != nil {
					t.Fatal(err)
				}
				creates := 0
				cl.PrependReactor("create", labResources[engine].Resource, func(a kt.Action) (bool, runtime.Object, error) {
					creates++
					run := a.(kt.CreateAction).GetObject().(*u.Unstructured).DeepCopy()
					run.SetUID(types.UID("run"))
					req := labRequest("iacstack-lab", run.GetLabels()[labMarker])
					if variant == "wrong" {
						req.Binding = "other"
					}
					str := func(v any) string { b, _ := json.Marshal(v); return string(b) }
					pair := func(k, v string) ex.Data { return ex.Data{"name": k, "value": v} }
					resolution := ex.Resolution{Reference: labModule, Binding: req.Binding}
					if engine == "argo" {
						run.Object["status"] = ex.Data{"phase": "Succeeded", "outputs": ex.Data{"parameters": []any{
							pair("execution-binding", str(ex.ResolvedSource{Identity: req.Identity, Resolution: resolution})),
							pair("execution-result", str(ex.Result{Identity: req.Identity, Outcome: ex.NoChanges})),
						}}}
					} else {
						yes := []any{ex.Data{"type": "Succeeded", "status": "True"}}
						run.Object["status"] = ex.Data{"conditions": yes, "childReferences": []any{ex.Data{"name": "child", "kind": "TaskRun", "pipelineTaskName": "preview"}}}
						child := &u.Unstructured{}
						child.SetAPIVersion("tekton.dev/v1")
						child.SetKind("TaskRun")
						child.SetName("child")
						child.SetNamespace(run.GetNamespace())
						child.SetUID("task")
						child.SetOwnerReferences([]meta.OwnerReference{*meta.NewControllerRef(run, run.GroupVersionKind())})
						signal := ex.Data{"workflow": req.Workflow, "intentHash": req.IntentHash, "reference": labModule, "binding": req.Binding, "uid": "run", "decision": "NoChanges"}
						child.Object["status"] = ex.Data{"conditions": yes, "results": []any{pair("decision", "NoChanges"), pair("signal", str(signal)), pair("plan-id", "none")}}
						if e := cl.Tracker().Create(labResources["tasks"], child, run.GetNamespace()); e != nil {
							t.Fatal(e)
						}
					}
					if e := cl.Tracker().Create(labResources[engine], run, run.GetNamespace()); e != nil {
						t.Fatal(e)
					}
					if variant == "lost" {
						return true, nil, context.DeadlineExceeded
					}
					return true, run, nil
				})
				if variant == "cleanup" {
					cl.PrependReactor("delete", "*", func(kt.Action) (bool, runtime.Object, error) { return true, nil, errors.New("denied") })
				}
				args := []string{"test", "../../examples/typed-inputs/" + engine + ".yaml", "--output", "json", "--mode", "cluster", "--namespace", "iacstack-lab", "--context", "kind-iacstack-local", "--lab-config", "local", "--lab-uid", "scope"}
				if variant == "different-scope" {
					args[len(args)-1] = "other"
				}
				if variant != "no-opt-in" {
					args = append(args, "--execute-lab")
				}
				if variant == "unsupported" {
					args = append(args, "--case", "C25")
				}
				var buf bytes.Buffer
				got := contractCommand(context.Background(), args, &buf, &buf, func(string, string) (dynamic.Interface, error) { return cl, nil })
				var rec ex.Data
				if err := json.Unmarshal(buf.Bytes(), &rec); err != nil {
					t.Fatal(err)
				}
				want, n := 6, 1
				if variant == "ok" || variant == "lost" {
					want = 0
				}
				if variant == "no-opt-in" || variant == "unsupported" || variant == "different-scope" {
					n = 0
				}
				if got != want || creates != n || n == 1 && variant != "cleanup" && rec["cleanup"] != "confirmed" || variant == "cleanup" && rec["reason"] != "CleanupUnconfirmed" {
					t.Fatal(got, creates, buf.String())
				}
			})
		}
	}
}
