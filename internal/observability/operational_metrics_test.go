package observability

import (
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/summary"
	"testing"
	"time"

	"github.com/prometheus/client_golang/prometheus"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/client/fake"
)

func TestCronMetricOnlyObservesNewCalendarReservations(t *testing.T) {
	reg := prometheus.NewRegistry()
	m := NewMetrics(reg)
	slot := "2026-12-19T11:00:00Z"
	run := func(name, trigger, clock, due, actual string) Data {
		return Data{"execution": Data{
			"workflow": name, "trigger": trigger, "triggerSchedule": clock, "scheduledFor": due, "scheduledAt": actual,
		}}
	}
	prev := run("previous", "GitOps", "", "", slot)
	cron := run("new", "DriftCheck", "Cron", slot, "2026-12-19T08:00:00.250-03:00")
	m.Observe(prev, cron)
	m.Observe(cron, cron)
	m.Observe(cron, run("interval", "DriftCheck", "Interval", slot, slot))
	m.Observe(cron, run("manual", "OnDemand", "Cron", slot, slot))
	m.Observe(cron, run("bad-clock", "DriftCheck", "Cron", slot, "2026-12-19T10:59:59Z"))
	m.Observe(cron, run("invalid", "DriftCheck", "Cron", "", slot))
	families, err := reg.Gather()
	if err != nil {
		t.Fatal(err)
	}
	for _, family := range families {
		if family.GetName() != "iacstack_cron_reservation_delay_seconds" {
			continue
		}
		sample := family.Metric[0]
		h := sample.GetHistogram()
		if len(sample.Label) != 0 || h.GetSampleCount() != 1 || h.GetSampleSum() != .25 {
			t.Fatalf("unexpected cron sample: %v", sample)
		}
		return
	}
	t.Fatal("missing histogram")
}

func TestFleetWaitMetricsHaveBoundedLabels(t *testing.T) {
	const first = "2026-01-01T00:00:00Z"
	makeStack := func(name, current, approval string, suspended bool) client.Object {
		return &unstructured.Unstructured{Object: Data{
			"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStack",
			"metadata": Data{"name": name, "namespace": "private-namespace", "generation": int64(2)},
			"spec":     Data{"suspend": suspended},
			"status": Data{
				"observedGeneration": int64(2),
				"conditions": []any{Data{
					"type": current, "observedGeneration": int64(2), "status": "True", "reason": "Waiting", "lastTransitionTime": first,
				}},
				"execution": Data{
					"workflow": "private-workflow", "phase": "Waiting",
					"approvalState": approval, "approval": Data{"pending": true},
				},
			},
		}}
	}
	reader := fake.NewClientBuilder().WithScheme(runtime.NewScheme()).WithObjects(
		makeStack("private-approval", "ExecutionWaiting", "Pending", false),
		makeStack("private-native-wait", "ExecutionWaiting", "", false),
		makeStack("private-invalid", "ExecutionWaiting", "InvalidDecision", false),
		makeStack("private-replaced", "ExecutionWaiting", "DecisionChanged", false),
		makeStack("private-other", "ExecutionWaiting", "Pending", true),
		makeStack("private-running", "Reconciling", "", false),
	).Build()
	reg := prometheus.NewRegistry()
	reg.MustRegister(NewHealthCollector(reader, "private-namespace"))
	families, err := reg.Gather()
	if err != nil {
		t.Fatal(err)
	}
	got := make(map[string]float64)
	for _, family := range families {
		name := family.GetName()
		if name != "iacstack_oldest_wait_timestamp_seconds" && name != "iacstack_waiting_executions" {
			continue
		}
		for _, sample := range family.GetMetric() {
			labels := sample.GetLabel()
			if len(labels) != 1 || labels[0].GetName() != "kind" {
				t.Fatalf("unbounded labels: %v", labels)
			}
			got[name+":"+labels[0].GetValue()] = sample.GetGauge().GetValue()
		}
	}
	if len(got) != 4 ||
		got["iacstack_waiting_executions:approval"] != 1 || got["iacstack_waiting_executions:workflow"] != 3 ||
		got["iacstack_oldest_wait_timestamp_seconds:approval"] != 1767225600 ||
		got["iacstack_oldest_wait_timestamp_seconds:workflow"] != 1767225600 {
		t.Fatalf("unexpected waiting metrics: %v", got)
	}
}

func TestOperationalReasonVocabulary(t *testing.T) {
	for _, reason := range []string{"ReadOnlyDrift", "DecisionChanged", "OutputReferenceChanged", "DriftDetected", "WaitingForDependencies", "ExecutionMissing", "ClaimRejected", "OutcomeUncertain", "RetryScheduled", "InvalidSubscription", "InvalidConfiguration", "StaleSource", "QueueFull"} {
		if boundedReason(reason) != reason {
			t.Fatal(reason)
		}
	}
	for _, reason := range []string{"", "user-supplied-value", "plan:private", "Failed-128"} {
		if boundedReason(reason) != "Unknown" {
			t.Fatal("unbounded reason")
		}
	}
}

func TestOperationalDriftMetric(t *testing.T) {
	now := time.Now().UTC().Truncate(time.Second)
	stamp := now.Format(time.RFC3339)
	intent := Data{"uid": "s", "stack": "app", "namespace": "team", "generation": int64(1), "operation": "apply"}
	id := ex.AttemptIdentity(intent, 1)
	run := Data{"intent": intent, "workflow": id.Workflow, "workflowUID": "wf", "intentHash": id.IntentHash, "sequence": int64(1), "phase": "Succeeded", "closure": "Confirmed", "finishedAt": stamp, "reason": "Verified"}
	observation := Data{"version": "v1", "state": "Detected", "source": "Check", "evidenceUID": "check", "lastObservedAt": stamp, "observedGeneration": int64(1), "stackUID": "s", "reason": "Confirmed"}
	q := Data{"uid": "check", "workflowUID": "native-check", "baseWorkflowUID": "wf", "resolutionHash": "resolution", "phase": "Succeeded", "reason": "ChangesDetected", "finishedAt": stamp, "closure": "Confirmed"}
	st := Data{"observedGeneration": int64(1), "execution": run, "capabilities": Data{"resolutionHash": "resolution"}, "check": q, "driftPending": false, "driftObservation": observation, "conditions": []any{Data{"type": "Ready", "reason": "Verified", "status": "True", "observedGeneration": int64(1)}}}
	s := &unstructured.Unstructured{Object: Data{"metadata": Data{"uid": "s", "generation": int64(1), "name": "app", "namespace": "team"}, "status": st}}
	verify := func(condition, state string, expected float64) {
		t.Helper()
		st["summary"] = summary.Project(s, now)
		h := ReadHealth(s)
		sample := -1.0
		observed := ""
		emitDrift(s, h, func(name string, value float64, labels ...string) {
			switch name {
			case "drift_detected":
				sample = value
			case "drift_observation_state":
				observed = labels[2]
			}
		}, now)
		if sample != expected || observed != state || h.Condition != condition || h.DriftPending {
			t.Fatalf("condition %s, observation %s, gauge %v", h.Condition, observed, sample)
		}
	}
	verify("DriftDetected", "Detected", 1)
	q["reason"], observation["state"] = "NoChanges", "InSync"
	verify("Ready", "InSync", 0)
	q["workflowUID"] = ""
	verify("Ready", "Unknown", -1)
}
