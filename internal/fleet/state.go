// Package fleet contains read-only classifications shared by CLI and metrics.
package fleet

import metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"

// State classifies a reported condition. Callers retain its generation/current
// metadata; this function does not turn an old condition into fresh evidence.
func State(c metav1.Condition, approvalPending bool) string {
	switch c.Type {
	case "Ready":
		return "ready"
	case "Reconciling":
		return "running"
	case "ExecutionWaiting":
		if approvalPending {
			return "approval"
		}
		return "waiting"
	case "ReconcilePending":
		if c.Reason == "Suspended" {
			return "suspended"
		}
		return "pending"
	case "Idle":
		return "idle"
	case "DriftDetected":
		return "drift"
	case "Failed":
		return "failed"
	case "ReconcileBlocked":
		return "blocked"
	case "Destroyed":
		return "destroyed"
	default:
		return "unknown"
	}
}

// CurrentCondition prefers a true condition for the current generation. The
// deterministic fallback preserves old CLI responses, with current=false/nil.
func CurrentCondition(conditions []metav1.Condition, generation int64) *metav1.Condition {
	var first *metav1.Condition
	for i := range conditions {
		c := &conditions[i]
		if c.Status != metav1.ConditionTrue {
			continue
		}
		if generation > 0 && c.ObservedGeneration == generation {
			return c
		}
		if first == nil {
			first = c
		}
	}
	return first
}

// BoundPolicyDecision accepts only diagnostics explicitly bound to a concrete
// workflow identity. AutoApply is the existing wire name for an Allow decision.
func BoundPolicyDecision(decision, reportedWorkflowUID, workflowUID string) string {
	if workflowUID == "" || reportedWorkflowUID != workflowUID {
		return "Unknown"
	}
	switch decision {
	case "AutoApply", "RequireApproval", "Deny":
		return decision
	default:
		return "Unknown"
	}
}
