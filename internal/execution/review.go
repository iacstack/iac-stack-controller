package execution

import (
	"encoding/json"
	"reflect"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
)

// Deletion invalidates any earlier plan. Only the governed teardown
// reserved for this exact deletion snapshot can have a current gate.
func reviewLifecycleMatches(s *unstructured.Unstructured, intent Data) bool {
	if s.GetDeletionTimestamp().IsZero() {
		return intent["deleting"] == nil || intent["deleting"] == false
	}
	policy, _, _ := unstructured.NestedString(s.Object, "spec", "lifecycle", "deletionPolicy")
	suspended, _, err := unstructured.NestedBool(s.Object, "spec", "suspend")
	snapshot, found, snapshotErr := unstructured.NestedFieldNoCopy(s.Object, "status", "deletionIntent")
	return policy == string(api.DeletionPolicyDestroy) && err == nil && !suspended &&
		intent["deleting"] == true && intent["operation"] == string(Destroy) && intent["runRequest"] == nil &&
		snapshotErr == nil && found && reflect.DeepEqual(snapshot, intent)
}

// ReviewBinding is informational. Only a live native gate can accept a decision.
// Do not attach projections to unsubmitted or pre-upgrade pending reservations.
func ReviewBinding(s *unstructured.Unstructured, run Data, now time.Time) Data {
	gate, _ := run["approval"].(Data)
	if len(gate) == 0 || run["workflowUID"] == nil {
		return nil
	}
	out := Data{"version": "v1", "stackUID": string(s.GetUID()), "observedGeneration": s.GetGeneration()}
	result := func(state, reason string) Data { out["state"], out["reason"] = state, reason; return out }
	intent, _ := run["intent"].(Data)
	seq, _ := run["sequence"].(int64)
	gen, _ := intent["generation"].(int64)
	var g ApprovalGate
	raw, err := json.Marshal(gate)
	if seq < 1 || gen < 1 || s.GetUID() == "" || s.GetGeneration() < 1 || err != nil || json.Unmarshal(raw, &g) != nil || !g.Valid(g.Identity) || !ValidOpaque(g.WorkflowUID) || !ValidOpaque(g.NodeID) {
		return result("Unknown", "Incomplete")
	}
	out["sequence"], out["workflowUID"], out["nodeID"], out["planID"], out["expiresAt"] = seq, g.WorkflowUID, g.NodeID, g.PlanID, g.ExpiresAt.UTC().Format(time.RFC3339Nano)
	rev, _ := intent["revisionAnnotation"].(string)
	if string(s.GetUID()) != intent["uid"] || s.GetName() != intent["stack"] || s.GetNamespace() != intent["namespace"] ||
		rev != s.GetAnnotations()[api.RevisionAnnotation] || !reviewLifecycleMatches(s, intent) || !MatchesGeneration(s, gen, run) ||
		g.Identity != AttemptIdentity(intent, seq) || g.WorkflowUID != run["workflowUID"] || g.Workflow != run["workflow"] ||
		g.IntentHash != run["intentHash"] || run["invalidContract"] == true || run["cancelling"] == true {
		return result("Invalid", "IdentityChanged")
	}
	if !now.Before(g.ExpiresAt) {
		return result("Invalid", "Expired")
	}
	if !g.Pending || run["finishedAt"] != nil || run["observationEndedAt"] != nil || run["approvalState"] == "Delivered" {
		return result("Invalid", "Closed")
	}
	st, _ := s.Object["status"].(Data)
	conditions, _ := st["conditions"].([]any)
	if st["observedGeneration"] == s.GetGeneration() && run["phase"] == "Waiting" {
		for _, v := range conditions {
			c, _ := v.(Data)
			if c["type"] == "ExecutionWaiting" && c["reason"] == "Waiting" && c["status"] == "True" && c["observedGeneration"] == s.GetGeneration() {
				return result("Current", "Bound")
			}
		}
	}
	return result("Unknown", "Stale")
}

func ReviewAvailable(s *unstructured.Unstructured, run Data, now time.Time) bool {
	if run["acceptedApproval"] != nil || run["finishedAt"] != nil || run["observationEndedAt"] != nil {
		return false
	}
	if run["reviewBinding"] == nil {
		// Preserve the existing unprojected reader. Check the full frozen attempt.
		intent, _ := run["intent"].(Data)
		gen, _ := intent["generation"].(int64)
		if !s.GetDeletionTimestamp().IsZero() || !MatchesGeneration(s, gen, run) {
			return false
		}
		if run["sequence"] == nil || run["approvalState"] == nil {
			if intent["uid"] != nil && intent["uid"] != string(s.GetUID()) {
				return false
			}
			if gate, ok := run["approval"].(Data); ok {
				for _, key := range []string{"workflow", "workflowUID", "intentHash"} {
					if run[key] != nil && gate[key] != run[key] {
						return false
					}
				}
			}
			return run["approvalState"] == nil || run["approvalState"] == "Pending"
		}
		return ReviewBinding(s, run, now)["state"] == "Current" && run["approvalState"] == "Pending"
	}
	b, _ := run["reviewBinding"].(Data)
	live := ReviewBinding(s, run, now)
	if live["state"] != "Current" || run["approvalState"] != "Pending" {
		return false
	}
	for k, v := range live {
		if b[k] != v {
			return false
		}
	}
	return true
}
