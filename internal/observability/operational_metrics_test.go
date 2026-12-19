package observability

import (
	"testing"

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
					"type": current, "status": "True", "reason": "Waiting", "lastTransitionTime": first,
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
