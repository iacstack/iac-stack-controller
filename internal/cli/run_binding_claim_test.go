package cli

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"strings"
	"testing"

	"github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime"
	"k8s.io/apimachinery/pkg/types"
)

func TestIndividualRequestClaimBindsFrozenBaseAndRequestUID(t *testing.T) {
	req := request()
	req.Intent.Inputs["typed"] = map[string]any{"count": int64(9007199254740991), "flags": []any{true, 0.75}}
	base, err := runtime.DefaultUnstructuredConverter.ToUnstructured(&req.Intent)
	if err != nil {
		t.Fatal(err)
	}
	wire, _ := json.Marshal(base)
	req.Intent.RunRequest = &execution.RunRequestBinding{Name: "operation-a", UID: "request-uid-a", BaseIntentHash: fmt.Sprintf("%x", sha256.Sum256(wire)), OverridesHash: strings.Repeat("c", 64)}
	intent, _ := runtime.DefaultUnstructuredConverter.ToUnstructured(&req.Intent)
	binding, _ := runtime.DefaultUnstructuredConverter.ToUnstructured(req.Intent.RunRequest)
	stack := &unstructured.Unstructured{}
	stack.SetName(req.Intent.Stack)
	stack.SetNamespace(req.Intent.Namespace)
	stack.SetUID(types.UID(req.Intent.UID))
	stack.SetGeneration(req.Intent.Generation)
	stack.SetResourceVersion("3")
	stack.SetAnnotations(map[string]string{"iacstack.io/revision": req.Intent.RevisionAnnotation})
	stack.Object["spec"] = map[string]any{}
	stack.Object["status"] = map[string]any{"execution": map[string]any{"workflow": req.Workflow, "intentHash": req.IntentHash, "intent": intent, "baseIntent": base, "runRequest": binding, "phase": "AuthorizationRequested", "workflowUID": "workflow-uid-a", "authorization": "plan-token"}}
	if ok, err := claimable(stack, req, intent, "plan-token", "workflow-uid-a"); !ok || err != nil {
		t.Fatalf("valid request rejected: %v", err)
	}
	if ok, err := claimable(stack, req, intent, "plan-token"); ok || err != errClaimRejected {
		t.Fatal("missing concrete workflow UID accepted")
	}
	if ok, err := claimable(stack, req, intent, "plan-token", "workflow-uid-b"); ok || err != errClaimRejected {
		t.Fatal("replacement workflow UID accepted")
	}
	changed := stack.DeepCopy()
	_ = unstructured.SetNestedField(changed.Object, "9007199254740991", "status", "execution", "intent", "inputs", "typed", "count")
	if ok, err := claimable(changed, req, intent, "plan-token", "workflow-uid-a"); ok || err != errClaimRejected {
		t.Fatal("claim accepted number changed to text")
	}
	changed = stack.DeepCopy()
	_ = unstructured.SetNestedField(changed.Object, "another-request", "status", "execution", "runRequest", "uid")
	if ok, err := claimable(changed, req, intent, "plan-token", "workflow-uid-a"); ok || err != errClaimRejected {
		t.Fatal("request UID substitution accepted")
	}
	changed = stack.DeepCopy()
	_ = unstructured.SetNestedField(changed.Object, "substituted", "status", "execution", "baseIntent", "inputs", "entity")
	if ok, err := claimable(changed, req, intent, "plan-token", "workflow-uid-a"); ok || err != errClaimRejected {
		t.Fatal("base snapshot substitution accepted")
	}
	changed = stack.DeepCopy()
	changed.SetGeneration(req.Intent.Generation + 1)
	if ok, err := claimable(changed, req, intent, "plan-token", "workflow-uid-a"); ok || err != errClaimRejected {
		t.Fatal("stale generation accepted")
	}
	_ = unstructured.SetNestedField(changed.Object, execution.DefinitionDigest(stack), "status", "execution", "definitionDigest")
	_ = unstructured.SetNestedField(changed.Object, "2m", "spec", "reconciliation", "driftCheckInterval")
	if ok, err := claimable(changed, req, intent, "plan-token", "workflow-uid-a"); !ok || err != nil {
		t.Fatal("schedule edit invalidated frozen identity", err)
	}
	_ = unstructured.SetNestedField(changed.Object, "replacement", "spec", "inputs", "entity")
	if ok, err := claimable(changed, req, intent, "plan-token", "workflow-uid-a"); ok || err != errClaimRejected {
		t.Fatal("input substitution accepted")
	}

}

func TestIndividualRequestEnvelopeIsOptionalAndStrict(t *testing.T) {
	req := request()
	raw, _ := json.Marshal(req)
	if _, err := execution.DecodeRequest(raw, req.Workflow); err != nil {
		t.Fatal(err)
	}
	req.Intent.RunRequest = &execution.RunRequestBinding{Name: "operation-a", UID: "uid-a", BaseIntentHash: strings.Repeat("a", 64), OverridesHash: strings.Repeat("b", 64)}
	raw, _ = json.Marshal(req)
	decoded, err := execution.DecodeRequest(raw, req.Workflow)
	if err != nil || decoded.Intent.RunRequest.UID != "uid-a" {
		t.Fatalf("valid optional binding rejected: %v", err)
	}
	for _, mutate := range []func(*execution.Request){func(r *execution.Request) { r.Intent.RunRequest.UID = "" }, func(r *execution.Request) { r.Intent.RunRequest.OverridesHash = "bad" }, func(r *execution.Request) { r.Intent.Deleting = true }, func(r *execution.Request) { r.Intent.Operation = execution.Destroy }} {
		copy := req
		binding := *req.Intent.RunRequest
		copy.Intent.RunRequest = &binding
		mutate(&copy)
		raw, _ := json.Marshal(copy)
		if _, err := execution.DecodeRequest(raw, req.Workflow); err == nil {
			t.Fatal("invalid request binding accepted")
		}
	}
}
