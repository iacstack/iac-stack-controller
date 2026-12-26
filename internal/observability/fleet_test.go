package observability

import (
	"context"
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/prometheus/client_golang/prometheus"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/client/fake"
	"strings"
	"testing"
	"time"
)

func fleetFixture() *unstructured.Unstructured {
	return &unstructured.Unstructured{Object: Data{"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStack", "metadata": Data{"namespace": "platform", "name": "workload", "uid": "stack-uid", "generation": int64(2)}, "spec": Data{"inputs": Data{"private-input": "DO-NOT-EXPORT"}}, "status": Data{
		"observedGeneration": int64(2), "conditions": []any{Data{"type": "ExecutionWaiting", "status": "True", "reason": "Waiting", "observedGeneration": int64(2)}},
		"execution": Data{"workflow": "run", "workflowUID": "workflow-uid", "sequence": int64(1), "intent": Data{"uid": "stack-uid", "generation": int64(2)}, "integration": Data{"namespace": "platform"}, "phase": "Waiting", "approvalState": "Pending", "approvalWaitStartedAt": "2026-01-01T00:00:00Z", "approval": Data{"workflowUID": "workflow-uid", "nodeID": "private-node", "planID": "private-plan", "pending": true, "expiresAt": "2099-01-01T00:00:00Z"}},
		"result":    Data{"details": Data{"policyDecision": "RequireApproval", "policyWorkflowUID": "workflow-uid", "secret": "DO-NOT-EXPORT"}},
	}}}
}
func TestSnapshotRejectsOldOrUnboundEvidence(t *testing.T) {
	now := time.Date(2026, 1, 2, 0, 0, 0, 0, time.UTC)
	check := func(o *unstructured.Unstructured, state, decision string, age bool) {
		t.Helper()
		got := readFleet(o, now)
		if got.state != state || got.decision != decision || (got.approvalSince > 0) != age {
			t.Fatalf("%+v", got)
		}
	}
	o := fleetFixture()
	check(o, "approval", "RequireApproval", true)
	stale := o.DeepCopy()
	stale.SetGeneration(3)
	check(stale, "unknown", "Unknown", false)
	wrong := o.DeepCopy()
	object(object(wrong.Object["status"])["result"])["details"] = Data{"policyDecision": "Deny", "policyWorkflowUID": "old"}
	check(wrong, "approval", "Unknown", true)
	replaced := o.DeepCopy()
	object(object(replaced.Object["status"])["execution"])["intent"] = Data{"uid": "old-stack", "generation": int64(2)}
	check(replaced, "waiting", "Unknown", false)
	expired := o.DeepCopy()
	object(object(object(expired.Object["status"])["execution"])["approval"])["expiresAt"] = "2026-01-01T00:00:00Z"
	check(expired, "waiting", "RequireApproval", false)
	native := o.DeepCopy()
	delete(object(object(native.Object["status"])["execution"]), "approval")
	check(native, "waiting", "RequireApproval", false)
	absent := o.DeepCopy()
	delete(absent.Object, "status")
	check(absent, "unknown", "Unknown", false)
	c := object(object(o.Object["status"])["conditions"].([]any)[0])
	c["observedGeneration"] = int64(1)
	check(o, "unknown", "Unknown", false)
}
func TestManagedApprovalStartIsPersistedPerGate(t *testing.T) {
	now := time.Date(2026, 1, 2, 0, 0, 0, 0, time.UTC)
	next := object(fleetFixture().Object["status"])
	run := object(next["execution"])
	EnrichStatus(Data{}, next, now)
	if run["approvalWaitStartedAt"] != now.Format(time.RFC3339Nano) {
		t.Fatal(run)
	}
	old := runtime.DeepCopyJSON(next)
	EnrichStatus(old, next, now.Add(time.Minute))
	if run["approvalWaitStartedAt"] != now.Format(time.RFC3339Nano) {
		t.Fatal("wait reset on unchanged observation")
	}
	object(run["approval"])["planID"] = "replacement-plan"
	EnrichStatus(old, next, now.Add(2*time.Minute))
	if run["approvalWaitStartedAt"] != now.Add(2*time.Minute).Format(time.RFC3339Nano) {
		t.Fatal("replaced gate kept old age")
	}
	run["approvalState"] = "Closed"
	EnrichStatus(old, next, now.Add(3*time.Minute))
	if _, ok := run["approvalWaitStartedAt"]; ok {
		t.Fatal("closed wait retained timestamp")
	}
}
func TestPolicyCountersOnlyCountCommittedBoundChanges(t *testing.T) {
	reg := prometheus.NewRegistry()
	m := NewMetrics(reg)
	stack := fleetFixture()
	next := object(stack.Object["status"])
	m.ObservePolicy(stack, Data{}, next)
	m.ObservePolicy(stack, next, next)
	irrelevant := runtime.DeepCopyJSON(next)
	object(irrelevant["conditions"].([]any)[0])["reason"] = "InvalidExecution"
	m.ObservePolicy(stack, irrelevant, next)
	stale := runtime.DeepCopyJSON(next)
	object(object(stale["result"])["details"])["policyWorkflowUID"] = "other"
	m.ObservePolicy(stack, next, stale)
	families, _ := reg.Gather()
	for _, f := range families {
		if f.GetName() == "iacstack_policy_decisions_total" {
			for _, v := range f.Metric {
				if len(v.Label) != 1 || v.Label[0].GetName() != "decision" {
					t.Fatal(v)
				}
				want := 0.0
				if v.Label[0].GetValue() == "RequireApproval" {
					want = 1
				}
				if v.GetCounter().GetValue() != want {
					t.Fatal(v)
				}
			}
		}
	}
}

type listCounter struct {
	client.Reader
	calls int
}

func (c *listCounter) List(ctx context.Context, l client.ObjectList, opts ...client.ListOption) error {
	c.calls++
	return c.Reader.List(ctx, l, opts...)
}
func TestSnapshotScrapesOneListAndNoPrivatePayload(t *testing.T) {
	reader := &listCounter{Reader: fake.NewClientBuilder().WithScheme(runtime.NewScheme()).WithObjects(fleetFixture()).Build()}
	reg := prometheus.NewRegistry()
	reg.MustRegister(NewHealthCollector(reader, "platform"))
	for i := 0; i < 2; i++ {
		families, err := reg.Gather()
		if err != nil {
			t.Fatal(err)
		}
		for _, f := range families {
			text := f.String()
			for _, private := range []string{"DO-NOT-EXPORT", "workflow-uid", "private-node", "private-plan", "private-input"} {
				if strings.Contains(text, private) {
					t.Fatalf("private payload in %s", f.GetName())
				}
			}
		}
	}
	if reader.calls != 2 {
		t.Fatalf("%d lists for two scrapes", reader.calls)
	}
}

func TestIndividualRunDoesNotEstablishWholeStackConvergence(t *testing.T) {
	now := time.Date(2026, 1, 2, 0, 0, 0, 0, time.UTC)
	old := Data{"driftPending": true, "lastSuccessTime": "2025-12-01T00:00:00Z", "execution": Data{"workflow": "base"}}
	next := runtime.DeepCopyJSON(old)
	next["execution"] = Data{"workflow": "partial", "runRequest": Data{"uid": "request-uid"}, "drift": true, "result": "Ready", "finishedAt": now.Format(time.RFC3339)}
	EnrichStatus(old, next, now)
	if next["driftPending"] != true || next["lastSuccessTime"] != old["lastSuccessTime"] {
		t.Fatal("individual execution rewrote global convergence", next)
	}
	delete(old, "driftPending")
	next = runtime.DeepCopyJSON(old)
	next["execution"] = Data{"workflow": "partial", "runRequest": Data{"uid": "request-uid"}, "drift": true}
	EnrichStatus(old, next, now)
	if _, known := next["driftPending"]; known {
		t.Fatal("individual execution inferred global drift", next)
	}
	if object(next["execution"])["scheduledAt"] == nil {
		t.Fatal("lost attempt scheduling timestamp")
	}
}

func TestCLIAndMetricsPreferCurrentCondition(t *testing.T) {
	o := fleetFixture()
	status := object(o.Object["status"])
	status["conditions"] = []any{Data{"type": "Ready", "status": "True", "reason": "Verified", "observedGeneration": int64(1)}, Data{"type": "Failed", "status": "True", "reason": "ExecutionFailed", "observedGeneration": int64(2)}}
	health := ReadHealth(o)
	if health.Condition != "Failed" || health.Reason != "ExecutionFailed" {
		t.Fatal("metrics selected an old condition ahead of the current one", health)
	}
	if readFleet(o, time.Now()).state != "failed" {
		t.Fatal("snapshot disagreed")
	}
}

func TestAnnotationOnlyRevisionAndDeletionInvalidateAttemptDiagnostics(t *testing.T) {
	now := time.Date(2026, 1, 2, 0, 0, 0, 0, time.UTC)
	stack := fleetFixture()
	stack.SetAnnotations(map[string]string{"iacstack.io/revision": "old"})
	object(object(stack.Object["status"])["execution"])["intent"].(map[string]any)["revisionAnnotation"] = "old"
	if got := readFleet(stack, now); got.state != "approval" || got.decision != "RequireApproval" || got.approvalSince == 0 {
		t.Fatal(got)
	}
	// Kubernetes metadata annotations can change without a generation change.
	stack.SetAnnotations(map[string]string{"iacstack.io/revision": "new"})
	if got := readFleet(stack, now); got.state != "unknown" || got.decision != "Unknown" || got.approvalSince != 0 {
		t.Fatal("stale annotation diagnostics survived", got)
	}
	stack.SetAnnotations(map[string]string{"iacstack.io/revision": "old"})
	stamp := metav1.NewTime(now)
	stack.SetDeletionTimestamp(&stamp)
	if got := readFleet(stack, now); got.decision != "Unknown" || got.approvalSince != 0 {
		t.Fatal("deleting attempt retained apply diagnostics", got)
	}
	stack = fleetFixture()
	object(object(stack.Object["status"])["conditions"].([]any)[0])["reason"] = "IntegrationChanged"
	if got := readFleet(stack, now); got.decision != "Unknown" || got.approvalSince != 0 {
		t.Fatal("invalid integration kept diagnostics", got)
	}
}

func TestFleetPreservesOnlyCurrentApprovalAcrossScheduleEdits(t *testing.T) {
	now := time.Date(2026, 1, 2, 0, 0, 0, 0, time.UTC)
	for name, schedule := range map[string]Data{
		"interval": {"mode": "Continuous", "driftCheckInterval": "1h"},
		"cron":     {"driftCheckSchedule": Data{"cron": "0 * * * *", "timeZone": "UTC"}},
	} {
		t.Run(name, func(t *testing.T) {
			o := fleetFixture()
			status := object(o.Object["status"])
			run := object(status["execution"])
			run["trigger"] = "DriftCheck"
			object(run["intent"])["operation"] = "apply"
			run["definitionDigest"] = execution.DefinitionDigest(o)
			before := readFleet(o, now)
			if before.state != "approval" || before.decision != "RequireApproval" || before.approvalSince == 0 {
				t.Fatal("expected a bound approval before editing", before)
			}
			object(o.Object["spec"])["reconciliation"] = schedule
			o.SetGeneration(3)
			if got := readFleet(o, now); got.state != "unknown" || got.approvalSince != 0 || got.decision != "Unknown" {
				t.Fatal("stale observation exposed a gate", got)
			}
			status["observedGeneration"] = o.GetGeneration()
			object(status["conditions"].([]any)[0])["observedGeneration"] = o.GetGeneration()
			if got := readFleet(o, now); got != before {
				t.Errorf("observed schedule edit changed the same pending approval: before=%+v after=%+v", before, got)
			}
			for reason, invalidate := range map[string]func(*unstructured.Unstructured){
				"input": func(s *unstructured.Unstructured) {
					object(s.Object["spec"])["inputs"] = Data{"private-input": "changed"}
				},
				"missing-digest": func(s *unstructured.Unstructured) {
					delete(object(object(s.Object["status"])["execution"]), "definitionDigest")
				},
				"unclaimed-readonly": func(s *unstructured.Unstructured) {
					object(object(s.Object["spec"])["reconciliation"])["driftCheckMode"] = "ReadOnly"
				},
				"revision": func(s *unstructured.Unstructured) { s.SetAnnotations(map[string]string{"iacstack.io/revision": "new"}) },
				"uid":      func(s *unstructured.Unstructured) { s.SetUID("different-stack") },
				"deletion": func(s *unstructured.Unstructured) { at := metav1.NewTime(now); s.SetDeletionTimestamp(&at) },
			} {
				changed := o.DeepCopy()
				invalidate(changed)
				if got := readFleet(changed, now); got.state == "approval" || got.approvalSince != 0 || got.decision != "Unknown" {
					t.Errorf("retained stale approval after %s: %+v", reason, got)
				}
			}
		})
	}
}
