package observability

import "time"

// correlation contains only operational identity and bounded classifications.
// In particular, it does not contain payloads or the execution intent.
type correlation struct {
	Workflow, WorkflowNamespace, WorkflowUID          string
	RequestUID, TriggerSchedule, ScheduledFor, Result string
	Sequence, RequestSequence                         int64
}

func executionCorrelation(status Data) correlation {
	run := object(status["execution"])
	c := correlation{
		Workflow: stringValue(run["workflow"]), WorkflowNamespace: stringValue(object(run["integration"])["namespace"]),
		WorkflowUID: stringValue(run["workflowUID"]), Sequence: integer(run["sequence"]),
	}
	switch stringValue(run["trigger"]) {
	case "OnDemand":
		request := object(status["lastReconcileRequest"])
		if c.Workflow != "" && stringValue(request["workflow"]) == c.Workflow && integer(request["sequence"]) > 0 {
			c.RequestUID, c.RequestSequence = stringValue(request["uid"]), integer(request["sequence"])
		}
	case "DriftCheck":
		mode := stringValue(run["triggerSchedule"])
		slot := stringValue(run["scheduledFor"])
		if _, err := time.Parse(time.RFC3339Nano, slot); err == nil && (mode == "Cron" || mode == "Interval") {
			c.TriggerSchedule, c.ScheduledFor = mode, slot
		}
	}
	if stringValue(run["finishedAt"]) != "" {
		switch result := stringValue(run["result"]); result {
		case "Ready", "Destroyed", "Failed", "ReconcileBlocked":
			c.Result = result
		}
	}
	return c
}

func approvalState(run Data) string {
	switch state := stringValue(run["approvalState"]); state {
	case "Pending", "InvalidDecision", "Accepted", "DecisionChanged", "Delivered", "Expired", "Closed":
		return state
	default:
		return ""
	}
}
