// Package readonly builds only the credential-free Check protocol. No
// execution.Request, apply template, pipeline, approval or claim is reused.
package readonly

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"k8s.io/apimachinery/pkg/api/equality"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	"github.com/iacstack/iac-stack-controller/internal/execution/tekton"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

type M = map[string]any

func obj(v any) M      { m, _ := v.(M); return m }
func arr(v any) []any  { a, _ := v.([]any); return a }
func str(v any) string { s, _ := v.(string); return s }

type Attempt struct {
	Name, Namespace, Engine, Account, Executor, Image string
	Stack, StackNS, StackUID, RequestUID, EventID     string
	Spec, Resolution                                  M
}

func (a Attempt) Object() *unstructured.Unstructured {
	if a.Engine == "tekton" {
		return tekton.Native("PipelineRun")
	}
	return argo.WorkflowObject()
}

func (a Attempt) Body() *unstructured.Unstructured {
	o := a.Object()
	o.SetNamespace(a.Namespace)
	o.SetName(a.Name)
	o.SetAnnotations(map[string]string{"iacstack.io/check-uid": a.RequestUID, "iacstack.io/event": a.EventID, "iacstack.io/stack": a.Stack, "iacstack.io/namespace": a.StackNS, "iacstack.io/stack-name": a.Stack})
	o.SetLabels(map[string]string{"iacstack.io/workflow": "iacstack", "iacstack.io/stack-namespace": a.StackNS, "iacstack.io/stack-uid": a.StackUID})
	payload, _ := json.Marshal(M{"version": "v1", "requestUID": a.RequestUID, "eventID": a.EventID, "spec": a.Spec, "resolvedSource": a.Resolution})
	uid, path := "{{workflow.uid}}", "/tmp/check-result"
	if a.Engine == "tekton" {
		uid = "$(params.run-uid)"
		path = "$(results.check.path)"
	}
	container := M{"image": a.Image, "command": []any{"/iacstack-check"}, "env": []any{
		M{"name": "IACSTACK_CHECK", "value": base64.StdEncoding.EncodeToString(payload)}, M{"name": "IACSTACK_WORKFLOW_UID", "value": uid}, M{"name": "CHECK_RESULT", "value": path}},
		"securityContext": M{"runAsNonRoot": true, "allowPrivilegeEscalation": false, "capabilities": M{"drop": []any{"ALL"}}, "seccompProfile": M{"type": "RuntimeDefault"}}}
	if a.Engine == "tekton" {
		container["name"] = "check"
		task := M{"name": "check", "params": []any{M{"name": "run-uid", "value": "$(context.pipelineRun.uid)"}},
			"taskSpec": M{"params": []any{M{"name": "run-uid", "type": "string"}}, "results": []any{M{"name": "check", "type": "string"}}, "steps": []any{container}}}
		o.Object["spec"] = M{"pipelineSpec": M{"tasks": []any{task}}, "timeouts": M{"pipeline": "5m0s"}, "taskRunTemplate": M{"serviceAccountName": a.Account, "podTemplate": M{"automountServiceAccountToken": false}}}
	} else {
		template := M{"name": "check", "container": container, "outputs": M{"parameters": []any{M{"name": "check", "globalName": "check", "valueFrom": M{"path": path}}}}}
		o.Object["spec"] = M{"entrypoint": "check", "templates": []any{template}, "serviceAccountName": a.Account, "automountServiceAccountToken": false, "executor": M{"serviceAccountName": a.Executor}, "activeDeadlineSeconds": int64(300)}
	}
	return o
}

type Result struct {
	RequestUID  string `json:"requestUID"`
	EventID     string `json:"eventID"`
	WorkflowUID string `json:"workflowUID"`
	Outcome     string `json:"outcome"`
}

func (a Attempt) Observe(ctx context.Context, r client.Reader, o *unstructured.Unstructured) (string, string, error) {
	invalid := func() (string, string, error) { return "Blocked", "InvalidCheckEvidence", nil }
	if o.GetUID() == "" || o.GetAnnotations()["iacstack.io/check-uid"] != a.RequestUID || o.GetAnnotations()["iacstack.io/event"] != a.EventID || !o.GetDeletionTimestamp().IsZero() {
		return "Blocked", "ExecutionIdentityMismatch", nil
	}
	status, spec := obj(o.Object["status"]), obj(o.Object["spec"])
	if !equality.Semantic.DeepDerivative(a.Body().Object["spec"], spec) {
		return invalid()
	}
	var outputs []any
	if a.Engine == "tekton" {
		template := obj(spec["taskRunTemplate"])
		if template["serviceAccountName"] != a.Account || obj(template["podTemplate"])["automountServiceAccountToken"] != false || spec["pipelineRef"] != nil || len(arr(spec["taskRunSpecs"])) != 0 {
			return invalid()
		}
		switch tekton.State(o) {
		case "False":
			return "Failed", "CheckFailed", nil
		case "True":
		default:
			return "Running", "Checking", nil
		}
		refs := arr(status["childReferences"])
		if len(refs) != 1 || obj(refs[0])["pipelineTaskName"] != "check" || obj(refs[0])["kind"] != "TaskRun" {
			return invalid()
		}
		child := tekton.Native("TaskRun")
		if err := r.Get(ctx, client.ObjectKey{Namespace: a.Namespace, Name: str(obj(refs[0])["name"])}, child); err != nil {
			return "Blocked", "ExecutionIdentityMismatch", client.IgnoreNotFound(err)
		}
		if !tekton.Owned(child, o) || tekton.State(child) != "True" || obj(child.Object["spec"])["serviceAccountName"] != a.Account {
			return invalid()
		}
		outputs = arr(obj(child.Object["status"])["results"])
	} else {
		if spec["serviceAccountName"] != a.Account || spec["automountServiceAccountToken"] != false || obj(spec["executor"])["serviceAccountName"] != a.Executor || spec["entrypoint"] != "check" || len(arr(spec["templates"])) != 1 {
			return invalid()
		}
		switch status["phase"] {
		case "Failed", "Error":
			return "Failed", "CheckFailed", nil
		case "Succeeded":
		default:
			return "Running", "Checking", nil
		}
		outputs = arr(obj(status["outputs"])["parameters"])
	}
	var result Result
	if len(outputs) != 1 || obj(outputs[0])["name"] != "check" || !ex.DecodeOutput(str(obj(outputs[0])["value"]), &result) || result.RequestUID != a.RequestUID || result.EventID != a.EventID || result.WorkflowUID != string(o.GetUID()) || (result.Outcome != "NoChanges" && result.Outcome != "ChangesDetected") {
		return invalid()
	}
	return "Succeeded", result.Outcome, nil
}
