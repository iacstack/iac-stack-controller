package observability

import (
	"context"
	"strings"
	"testing"

	"github.com/go-logr/zapr"
	"go.uber.org/zap"
	"go.uber.org/zap/zaptest/observer"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/client-go/tools/record"
	"sigs.k8s.io/controller-runtime/pkg/log"
)

func TestObserverCorrelatesCommittedAttemptWithoutPayload(t *testing.T) {
	core, entries := observer.New(zap.InfoLevel)
	ctx := log.IntoContext(context.Background(), zapr.NewLogger(zap.New(core)))
	recorder := record.NewFakeRecorder(10)
	o := &Observer{Recorder: recorder}
	stack := &unstructured.Unstructured{}
	status := func(workflow, trigger, phase string, seq int64) Data {
		return Data{
			"execution": Data{
				"workflow": workflow, "trigger": trigger, "phase": phase, "sequence": seq,
				"integration": Data{"namespace": "argo"}, "intent": "never-log-engine-intent",
				"approval": Data{"planID": "never-log-plan-id"},
			},
			"lastReconcileRequest": Data{"uid": "request-alpha", "sequence": int64(7), "workflow": "stack-two"},
			"conditions":           []any{Data{"type": "Reconciling", "status": "True", "reason": "Scheduling", "message": "never-log-message"}},
		}
	}
	first := status("stack-one", "GitOps", "Pending", 1)
	accepted := status("stack-two", "OnDemand", "Pending", 2)
	awaiting := status("stack-two", "OnDemand", "Waiting", 2)
	object(awaiting["execution"])["workflowUID"] = "workflow-uid"
	object(awaiting["execution"])["approvalState"] = "Pending"
	finished := status("stack-two", "OnDemand", "Succeeded", 2)
	object(finished["execution"])["workflowUID"] = "workflow-uid"
	object(finished["execution"])["finishedAt"] = "2026-01-01T00:01:00Z"
	object(finished["execution"])["result"] = "Ready"
	cron := status("stack-three", "DriftCheck", "Pending", 3)
	object(cron["execution"])["triggerSchedule"] = "Cron"
	object(cron["execution"])["scheduledFor"] = "2026-01-01T01:00:00Z"

	old := Data{}
	for _, next := range []Data{first, accepted, awaiting, finished, cron} {
		o.Committed(ctx, stack, old, next)
		o.Committed(ctx, stack, next, next) // no duplicate transition
		old = next
	}
	all := entries.All()
	if len(all) != 5 {
		t.Fatalf("logged %d transitions instead of 5", len(all))
	}
	for _, idx := range []int{1, 2, 3} {
		m := all[idx].ContextMap()
		if m["requestUID"] != "request-alpha" || m["requestSequence"] != int64(7) ||
			m["sequence"] != int64(2) || m["workflow"] != "stack-two" || m["workflowNamespace"] != "argo" {
			t.Fatalf("no correlation: %v", m)
		}
	}
	for _, idx := range []int{0, 4} {
		if all[idx].ContextMap()["requestUID"] != nil {
			t.Fatalf("old acknowledgement incorrectly followed another attempt: %v", all[idx])
		}
	}
	if m := all[2].ContextMap(); m["workflowUID"] != "workflow-uid" || m["approvalState"] != "Pending" {
		t.Fatal(m)
	}
	if m := all[3].ContextMap(); m["executionResult"] != "Ready" {
		t.Fatal(m)
	}
	if m := all[4].ContextMap(); m["triggerSchedule"] != "Cron" || m["scheduledFor"] != "2026-01-01T01:00:00Z" {
		t.Fatal(m)
	}
	for _, entry := range all {
		for _, field := range entry.Context {
			if strings.Contains(field.String, "never-log-") {
				t.Fatal(field)
			}
		}
	}
	for i := 0; i < 5; i++ {
		select {
		case event := <-recorder.Events:
			if !strings.Contains(event, "workflow argo/stack-") || strings.Contains(event, "never-log-") {
				t.Fatal(event)
			}
		default:
			t.Fatal("missing correlation event")
		}
	}
	select {
	case event := <-recorder.Events:
		t.Fatal("unexpected duplicate event", event)
	default:
	}
}
