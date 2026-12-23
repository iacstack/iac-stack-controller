package fleet

import (
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"testing"
)

func TestReportedStateAndConditionSelection(t *testing.T) {
	conditions := []metav1.Condition{{Type: "Ready", Status: metav1.ConditionTrue, ObservedGeneration: 1}, {Type: "Idle", Reason: "OnDemandIdle", Status: metav1.ConditionTrue, ObservedGeneration: 2}}
	if c := CurrentCondition(conditions, 2); c == nil || State(*c, false) != "idle" {
		t.Fatal(c)
	}
	if c := CurrentCondition(conditions, 3); c == nil || c.ObservedGeneration != 1 {
		t.Fatal("legacy fallback lost")
	}
	if CurrentCondition(nil, 1) != nil {
		t.Fatal("invented condition")
	}
	if State(metav1.Condition{Type: "ExecutionWaiting"}, false) != "waiting" || State(metav1.Condition{Type: "ExecutionWaiting"}, true) != "approval" {
		t.Fatal("native and managed waiting conflated")
	}
}
func TestPolicyRequiresMatchingNonemptyIdentity(t *testing.T) {
	for _, c := range []struct{ decision, reported, actual, want string }{{"Deny", "uid", "uid", "Deny"}, {"AutoApply", "uid", "uid", "AutoApply"}, {"RequireApproval", "old", "uid", "Unknown"}, {"Deny", "", "", "Unknown"}, {"Error", "uid", "uid", "Unknown"}, {"arbitrary-policy-name", "uid", "uid", "Unknown"}} {
		if got := BoundPolicyDecision(c.decision, c.reported, c.actual); got != c.want {
			t.Fatalf("%+v: %s", c, got)
		}
	}
}
