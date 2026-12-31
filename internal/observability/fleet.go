package observability

import (
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/fleet"
	"github.com/iacstack/iac-stack-controller/internal/summary"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime"
	"k8s.io/apimachinery/pkg/util/validation"
	"time"
)

type fleetSnapshot struct {
	state, decision string
	approvalSince   float64
}

func selectedCondition(o *unstructured.Unstructured) *metav1.Condition {
	var view struct {
		Conditions []metav1.Condition `json:"conditions"`
	}
	if runtime.DefaultUnstructuredConverter.FromUnstructured(object(o.Object["status"]), &view) != nil {
		return nil
	}
	return fleet.CurrentCondition(view.Conditions, o.GetGeneration())
}

func readFleet(o *unstructured.Unstructured, now time.Time) fleetSnapshot {
	snapshot := fleetSnapshot{state: "unknown", decision: "Unknown"}
	status := object(o.Object["status"])
	c := selectedCondition(o)
	if c == nil || o.GetGeneration() < 1 || c.ObservedGeneration != o.GetGeneration() || integer(status["observedGeneration"]) != o.GetGeneration() {
		return snapshot
	}
	run := object(status["execution"])
	intent := object(run["intent"])
	// Annotation-only revisions and deletion do not necessarily increment
	// generation. An old attempt must not remain a fresh policy/approval signal.
	revisionCurrent := stringValue(intent["revisionAnnotation"]) == o.GetAnnotations()["iacstack.io/revision"]
	deletingCurrent := boolean(intent["deleting"]) == !o.GetDeletionTimestamp().IsZero()
	if (!revisionCurrent && c.Type != "Idle") || !deletingCurrent {
		return snapshot
	}
	validContract := c.Reason != "InvalidIntent" && c.Reason != "IntegrationChanged" && c.Reason != "UnknownWorkflow" && c.Reason != "InvalidExecutionContract" && c.Reason != "InvalidExecution" && c.Reason != "ExecutionMissing"
	// A fresh observation can retain an earlier attempt across schedule edits.
	bound := revisionCurrent &&
		deletingCurrent &&
		validContract &&
		execution.ValidOpaque(stringValue(run["workflowUID"])) &&
		stringValue(intent["uid"]) == string(o.GetUID()) &&
		o.GetUID() != "" &&
		execution.MatchesGeneration(o, integer(intent["generation"]), run) &&
		integer(run["sequence"]) > 0 &&
		len(validation.IsDNS1123Subdomain(stringValue(run["workflow"]))) == 0 &&
		len(validation.IsDNS1123Label(stringValue(object(run["integration"])["namespace"]))) == 0
	pending := bound && managedApprovalPending(run, now) && (run["reviewBinding"] == nil || execution.ReviewAvailable(o, run, now))
	if status["summary"] != nil {
		v := summary.Read(o, now)
		pending = pending && v["approval"] == "Pending" && v["nextAction"] == "Review plan"
		if v["drift"] == "Detected" && c.Type == "Ready" {
			c.Type = "DriftDetected"
		}
	}
	snapshot.state = fleet.State(*c, pending)
	if bound && c.Reason != "InvalidExecution" && c.Reason != "ExecutionMissing" {
		details := object(object(status["result"])["details"])
		snapshot.decision = fleet.BoundPolicyDecision(stringValue(details["policyDecision"]), stringValue(details["policyWorkflowUID"]), stringValue(run["workflowUID"]))
	}
	if pending && c.Type == "ExecutionWaiting" && run["phase"] == "Waiting" {
		if since := timestamp(run["approvalWaitStartedAt"]); since > 0 && since <= float64(now.Unix()) {
			snapshot.approvalSince = since
		}
	}
	return snapshot
}

func managedApprovalPending(run Data, now time.Time) bool {
	approval := object(run["approval"])
	expires, err := time.Parse(time.RFC3339Nano, stringValue(approval["expiresAt"]))
	return err == nil && now.Before(expires) && stringValue(run["finishedAt"]) == "" && run["approvalState"] == "Pending" && boolean(approval["pending"]) && stringValue(run["workflowUID"]) != "" && approval["workflowUID"] == run["workflowUID"] && stringValue(approval["nodeID"]) != "" && stringValue(approval["planID"]) != ""
}

// ObservePolicy is called only after the stack status CAS committed. Counters
// are process-local observations, not an exactly-once audit trail.
func (m *Metrics) ObservePolicy(stack *unstructured.Unstructured, old, next Data) {
	if m == nil {
		return
	}
	after := stack.DeepCopy()
	after.Object["status"] = next
	current := readFleet(after, time.Now())
	previousRun := object(old["execution"])
	previousDetails := object(object(old["result"])["details"])
	previous := fleet.BoundPolicyDecision(stringValue(previousDetails["policyDecision"]), stringValue(previousDetails["policyWorkflowUID"]), stringValue(previousRun["workflowUID"]))
	// A cache/reason/generation-quality change is not another policy decision.
	if current.decision != "Unknown" && (current.decision != previous || previousRun["workflowUID"] != object(next["execution"])["workflowUID"]) {
		m.policy.WithLabelValues(current.decision).Inc()
	}
}
