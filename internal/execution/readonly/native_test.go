package readonly

import (
	"context"
	"encoding/json"
	"github.com/iacstack/iac-stack-controller/internal/execution/tekton"
	"k8s.io/apimachinery/pkg/runtime"
	"sigs.k8s.io/controller-runtime/pkg/client/fake"
	"strings"
	"testing"
)

func TestIsolatedNativeEvidence(t *testing.T) {
	for _, engine := range []string{"argo", "tekton"} {
		a := Attempt{Engine: engine, Image: "pinned", Account: "reader", Executor: "executor", Name: "check", Namespace: "exec", RequestUID: "request", EventID: "event", Spec: M{"revisionAnnotation": "{{untrusted}}$(params.inject)"}}
		native := a.Body()
		native.SetUID("execution")
		raw, _ := json.Marshal(native)
		for _, forbidden := range []string{"apply", "untrusted", "params.inject", "secretKeyRef", "workspaces", "finally", "retries", "workflowTemplateRef", "pipelineRef"} {
			if strings.Contains(string(raw), forbidden) {
				t.Fatal(engine, forbidden)
			}
		}
		result := M{"name": "check", "value": `{"requestUID":"request","eventID":"event","workflowUID":"execution","outcome":"ChangesDetected"}`}
		client := fake.NewClientBuilder().WithScheme(runtime.NewScheme())
		if engine == "argo" {
			native.Object["status"] = M{"phase": "Succeeded", "outputs": M{"parameters": []any{result}}}
		} else {
			cond := []any{M{"type": "Succeeded", "status": "True"}}
			native.Object["status"] = M{"conditions": cond, "childReferences": []any{M{"kind": "TaskRun", "name": "child", "pipelineTaskName": "check"}}}
			child := tekton.Native("TaskRun")
			child.SetUID("child-uid")
			child.SetName("child")
			child.SetNamespace("exec")
			obj(child.Object["metadata"])["ownerReferences"] = []any{M{"controller": true, "kind": "PipelineRun", "apiVersion": "tekton.dev/v1", "name": "check", "uid": "execution"}}
			child.Object["spec"] = M{"serviceAccountName": "reader"}
			child.Object["status"] = M{"conditions": cond, "results": []any{result}}
			client.WithObjects(child)
		}
		cl := client.Build()
		phase, outcome, err := a.Observe(context.Background(), cl, native)
		if err != nil || phase != "Succeeded" || outcome != "ChangesDetected" {
			t.Fatal(engine, phase, outcome, err)
		}
		native.SetUID("replacement")
		if phase, _, _ := a.Observe(context.Background(), cl, native); phase != "Blocked" {
			t.Fatal("accepted mismatched run")
		}
		native.SetUID("execution")
		a.Image = "another"
		if phase, _, _ := a.Observe(context.Background(), cl, native); phase != "Blocked" {
			t.Fatal("accepted mismatched image")
		}
	}
}
