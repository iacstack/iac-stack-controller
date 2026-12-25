package execution

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"

	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
)

// DefinitionDigest guards generation changes. Keep every spec field except
// the three scheduling controls. Unknown future controls stay protected.
func DefinitionDigest(stack *unstructured.Unstructured) string {
	spec, found, err := unstructured.NestedMap(stack.Object, "spec")
	if err != nil || !found {
		return ""
	}
	if rec, ok := spec["reconciliation"].(map[string]any); ok {
		for _, key := range []string{"driftCheckInterval", "driftCheckSchedule", "retryPolicy"} {
			delete(rec, key)
		}
		// Admission defaults a newly created reconciliation object to Continuous.
		if rec["mode"] == "Continuous" {
			delete(rec, "mode")
		}
		if len(rec) == 0 {
			delete(spec, "reconciliation")
		}
	}
	data, err := json.Marshal(spec)
	if err != nil {
		return ""
	}
	return fmt.Sprintf("%x", sha256.Sum256(data))
}

// A scheduled edit can preserve an existing plan. New requests still bind
// the live generation. Old attempts without a recorded digest fail closed.
func MatchesGeneration(stack *unstructured.Unstructured, generation int64, run map[string]any) bool {
	if stack.GetGeneration() == generation {
		return true
	}
	digest, _ := run["definitionDigest"].(string)
	return generation > 0 && generation < stack.GetGeneration() && digest != "" && digest == DefinitionDigest(stack)
}
