package execution

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"

	beta "github.com/iacstack/iac-stack-controller/api/v1beta1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
)

func Object(kind string) *unstructured.Unstructured {
	o := &unstructured.Unstructured{}
	o.SetGroupVersionKind(beta.GroupVersion.WithKind(kind))
	return o
}

func RequestSpec(req Request, uid string) Data {
	i := req.Intent
	return Data{"stackRef": Data{"name": i.Stack, "uid": i.UID, "generation": i.Generation, "revisionAnnotation": i.RevisionAnnotation},
		"workflow": req.Workflow, "workflowUID": uid, "intentHash": req.IntentHash}
}

func RetrySpec(run Data) Data {
	intent, _, _ := unstructured.NestedMap(run, "intent")
	ref, _, _ := unstructured.NestedString(run, "runRequest", "uid")
	origin := run["origin"]
	if origin == nil {
		origin = run["trigger"]
	}
	snap := Data{}
	for _, k := range []string{"intent", "baseIntent", "runRequest", "workflowRef", "integration", "resolvedSource", "binding", "pinnedReference", "triggerSchedule", "scheduledFor"} {
		snap[k] = run[k]
	}
	wire, _ := json.Marshal(snap)
	return Data{"stackRef": Data{"name": intent["stack"], "uid": intent["uid"], "generation": intent["generation"], "revisionAnnotation": intent["revisionAnnotation"]},
		"workflow": run["workflow"], "workflowUID": run["workflowUID"], "intentHash": run["intentHash"], "sequence": run["sequence"], "attempt": run["attempt"],
		"origin": origin, "snapshotHash": fmt.Sprintf("%x", sha256.Sum256(wire)), "runRequestUID": ref}
}
