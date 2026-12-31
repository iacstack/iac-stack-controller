package execution

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
)

// DefinitionDigest guards generation changes. Keep every spec field except
// the scheduling controls. Unknown future controls stay protected.
func DefinitionDigest(stack *unstructured.Unstructured) string {
	spec, found, err := unstructured.NestedMap(stack.Object, "spec")
	if err != nil || !found {
		return ""
	}
	// executionData only changes collection on a future normally scheduled attempt.
	if api.NormalizeSpec(spec) != nil {
		return ""
	}
	delete(spec, "executionData")
	// An output subscription filter affects only diagnostic dispatch.
	if deps, ok := spec["dependsOn"].([]any); ok {
		for _, d := range deps {
			if edge, ok := d.(map[string]any); ok {
				delete(edge, "checkOutputKeys")
			}
		}
	}
	if rec, ok := spec["reconciliation"].(map[string]any); ok {
		for _, key := range []string{"driftCheckInterval", "driftCheckSchedule", "driftCheckMode", "retryPolicy"} {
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

func ReadOnlyDrift(stack *unstructured.Unstructured) bool {
	mode, _, _ := unstructured.NestedString(stack.Object, "spec", "reconciliation", "driftCheckMode")
	return mode == api.DriftReadOnly
}

// Periodic includes retries whose pre-upgrade origin is ambiguous. A
// RunRequest or destroy never inherits periodic remediation permissions.
func Periodic(run Data) bool {
	intent, _ := run["intent"].(Data)
	request, _ := run["runRequest"].(Data)
	if intent["operation"] != "apply" || len(request) > 0 {
		return false
	}
	origin, _ := run["origin"].(string)
	if origin == "" {
		origin, _ = run["trigger"].(string)
	}
	switch origin {
	case "DriftCheck", "Retry", "ManualRetry", "DependencyReady":
		return true
	}
	return false
}

// A scheduled edit can preserve an existing plan. New requests still bind
// the live generation. Old attempts without a recorded digest fail closed.
func MatchesGeneration(stack *unstructured.Unstructured, generation int64, run map[string]any) bool {
	// Switching to observation-only must invalidate an unclaimed periodic
	// grant, including the legacy client-side claim race. Completed attempts
	// still describe the same base. Direct GitOps and explicit requests keep
	// their existing identity on an operational edit.
	if ReadOnlyDrift(stack) && Periodic(run) && run["finishedAt"] == nil && run["observationEndedAt"] == nil {
		claim, _, _ := unstructured.NestedMap(stack.Object, "status", "claim")
		if claim["workflow"] != run["workflow"] || claim["intentHash"] != run["intentHash"] || claim["authorization"] == nil || claim["authorization"] != run["authorization"] {
			return false
		}
	}
	if stack.GetGeneration() == generation {
		return true
	}
	digest, _ := run["definitionDigest"].(string)
	return generation > 0 && generation < stack.GetGeneration() && digest != "" && digest == DefinitionDigest(stack)
}
