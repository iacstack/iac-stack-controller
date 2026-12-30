package observability

import (
	"context"
	"fmt"
	"time"

	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/client-go/tools/record"
	"sigs.k8s.io/controller-runtime/pkg/log"
)

type Observer struct {
	Metrics  *Metrics
	Recorder record.EventRecorder
}

// Committed runs only after a successful status CAS. No payloads, tokens,
// free-form diagnostics, source references or state are emitted.
func (o *Observer) Committed(ctx context.Context, stack *unstructured.Unstructured, old, next Data) {
	run, previous := object(next["execution"]), object(old["execution"])
	condition, reason := currentCondition(next)
	oldCondition, oldReason := currentCondition(old)
	newRun := run["workflow"] != previous["workflow"]
	approval := approvalState(run)
	transition := newRun || condition != oldCondition || reason != oldReason || run["phase"] != previous["phase"] ||
		run["workflowUID"] != previous["workflowUID"] || approval != approvalState(previous) || run["finishedAt"] != previous["finishedAt"]
	correlation := executionCorrelation(next)
	if transition {
		closure := "Unknown"
		switch run["closure"] {
		case "Confirmed", "NotStarted", "Active":
			closure = stringValue(run["closure"])
		}
		operation := "Unknown"
		switch op := object(run["intent"])["operation"]; op {
		case "apply", "destroy", "retain":
			operation = stringValue(op)
		}
		fields := []any{
			"version", "v1", "observedAt", time.Now().UTC().Format(time.RFC3339Nano), "closure", closure, "operation", operation,
			"component", "controller", "event", "stack.status.updated",
			"workflowRef", stringValue(run["workflowRef"]),
			"workflow", correlation.Workflow, "workflowNamespace", correlation.WorkflowNamespace, "workflowUID", correlation.WorkflowUID,
			"sequence", correlation.Sequence, "intentHash", stringValue(run["intentHash"]),
			"authorizationRequired", object(run["integration"])["authorizationRequired"] != false,
			"phase", boundedPhase(stringValue(run["phase"])), "trigger", boundedTrigger(stringValue(run["trigger"])),
			"attempt", integer(run["attempt"]), "condition", condition, "reason", reason,
		}
		if parent := stringValue(object(run["composition"])["uid"]); parent != "" {
			fields = append(fields, "compositionUID", parent)
		}
		if correlation.RequestUID != "" {
			fields = append(fields, "requestUID", correlation.RequestUID, "requestSequence", correlation.RequestSequence)
		}
		if correlation.TriggerSchedule != "" {
			fields = append(fields, "triggerSchedule", correlation.TriggerSchedule, "scheduledFor", correlation.ScheduledFor)
		}
		if correlation.Result != "" {
			fields = append(fields, "executionResult", correlation.Result)
		}
		if approval != "" {
			fields = append(fields, "approvalState", approval)
		}
		log.FromContext(ctx).Info("IaCStack status transition", fields...)
	}
	if o == nil {
		return
	}
	o.Metrics.Observe(old, next)
	o.Metrics.ObservePolicy(stack, old, next)
	if o.Recorder == nil || !transition || reason == "Unknown" {
		return
	}
	kind := "Normal"
	if condition == "Failed" || condition == "ReconcileBlocked" || condition == "DriftDetected" {
		kind = "Warning"
	}
	message := fmt.Sprintf("IaCStack condition %s; execution phase %s", condition, boundedPhase(stringValue(run["phase"])))
	if correlation.Workflow != "" {
		message += fmt.Sprintf("; attempt sequence %d, workflow %s/%s", correlation.Sequence, correlation.WorkflowNamespace, correlation.Workflow)
	}
	if correlation.Result != "" {
		message += fmt.Sprintf("; result %s", correlation.Result)
	}
	o.Recorder.Event(stack, kind, reason, message)
}
