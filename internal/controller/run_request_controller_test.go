package controller

import (
	"context"
	"fmt"
	"strings"
	"testing"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/types"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

func demandFixture(t *testing.T) (*Reconciler, *unstructured.Unstructured) {
	t.Helper()
	r, _ := fixture(t)
	change(t, r, "inputs", M{"instance_id": "local-a", "operation": "verify"})
	change(t, r, "allowedOverrides", M{"instance_id": M{"pattern": "local-[a-z]+", "maxLength": int64(32)}, "operation": M{"enum": []any{"install", "verify"}}})
	change(t, r, "reconciliation", M{"mode": "OnDemand"})
	tick(t, r, 3)
	return r, getStack(t, r)
}
func submitIndividual(t *testing.T, r *Reconciler, id string, overrides M) *unstructured.Unstructured {
	t.Helper()
	stack := getStack(t, r)
	request := RunRequestObject()
	request.SetName(id)
	request.SetNamespace(stack.GetNamespace())
	request.SetUID(types.UID("request-" + id))
	request.SetGeneration(1)
	request.SetCreationTimestamp(metav1.NewTime(fixed))
	request.Object["spec"] = M{"stackRef": M{"name": stack.GetName(), "uid": string(stack.GetUID()), "generation": stack.GetGeneration(), "revisionAnnotation": stack.GetAnnotations()[revision]}}
	if overrides != nil {
		obj(request.Object["spec"])["runtimeOverrides"] = overrides
	}
	if err := r.Create(context.Background(), request); err != nil {
		t.Fatal(err)
	}
	return request
}
func getIndividual(t *testing.T, r *Reconciler, id string) *unstructured.Unstructured {
	t.Helper()
	o := RunRequestObject()
	if err := r.Get(context.Background(), client.ObjectKey{Namespace: r.StackNamespace, Name: id}, o); err != nil {
		t.Fatal(err)
	}
	return o
}
func individualPhase(t *testing.T, r *Reconciler, id string) string {
	t.Helper()
	return str(obj(getIndividual(t, r, id).Object["status"])["phase"])
}
func processIndividual(t *testing.T, r *Reconciler, id string) {
	t.Helper()
	_, err := (&RunRequestReconciler{Parent: r}).Reconcile(context.Background(), ctrl.Request{NamespacedName: client.ObjectKey{Namespace: r.StackNamespace, Name: id}})
	if err != nil {
		t.Fatal(err)
	}
}
func noWorkflows(t *testing.T, r *Reconciler) {
	t.Helper()
	list := &unstructured.UnstructuredList{}
	list.SetGroupVersionKind(argo.WorkflowObject().GroupVersionKind().GroupVersion().WithKind("WorkflowList"))
	if err := r.List(context.Background(), list); err != nil {
		t.Fatal(err)
	}
	if len(list.Items) != 0 {
		t.Fatalf("unexpected workflows: %d", len(list.Items))
	}
}

func TestOnDemandRegistersWithoutAutomaticExecution(t *testing.T) {
	r, _ := demandFixture(t)
	tick(t, r, 8)
	noWorkflows(t, r)
	if reason(t, r) != "OnDemandIdle" || getRun(t, r)["workflow"] != nil {
		t.Fatal(getStack(t, r))
	}
	change(t, r, "inputs", M{"instance_id": "local-a", "operation": "install"})
	tick(t, r, 5)
	noWorkflows(t, r)
	if conditionTrue(getStack(t, r), "Ready") {
		t.Fatal("unexecuted definition reported converged")
	}
	reconcileRequestSlot(t, r, name, r.StackNamespace, string(getStack(t, r).GetUID()), 1)
	tick(t, r, 3)
	if getRun(t, r)["trigger"] != "OnDemand" {
		t.Fatal(getRun(t, r))
	}
}

func TestIndividualInputsFreezeAndNextRequestUsesBase(t *testing.T) {
	r, stack := demandFixture(t)
	before := copyMap(obj(stack.Object["spec"]))
	oldSuccess := "2025-12-30T00:00:00Z"
	oldCheck := "2025-12-31T00:00:00Z"
	status := obj(stack.Object["status"])
	status["driftPending"], status["lastSuccessTime"], status["lastCheckTime"] = true, oldSuccess, oldCheck
	status["resolvedSource"] = M{"reference": "old-base-revision", "binding": "destination-01"}
	if err := r.Status().Update(context.Background(), stack); err != nil {
		t.Fatal(err)
	}
	a := submitIndividual(t, r, "a", M{"instance_id": "local-b", "operation": "install"})
	tick(t, r, 3)
	runA := copyMap(getRun(t, r))
	if obj(obj(runA["intent"])["inputs"])["instance_id"] != "local-b" || obj(runA["runRequest"])["uid"] != string(a.GetUID()) {
		t.Fatal(runA)
	}
	b := submitIndividual(t, r, "b", nil)
	processIndividual(t, r, b.GetName())
	tick(t, r, 2)
	if getRun(t, r)["workflow"] != runA["workflow"] || individualPhase(t, r, "b") != "WaitingForExecution" {
		t.Fatal("second request replaced the active reservation")
	}
	grantAndClaim(t, r)
	workflowStatus(t, r, "Succeeded", "", "Verified", "hash")
	tick(t, r, 2)
	if individualPhase(t, r, "a") != "Succeeded" || getRun(t, r)["workflow"] == runA["workflow"] {
		t.Fatal("terminal request was not preserved before next reservation")
	}
	if obj(obj(getRun(t, r)["intent"])["inputs"])["instance_id"] != "local-a" {
		t.Fatal("overrides leaked to the next request")
	}
	tick(t, r, 2)
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 3)
	current := getStack(t, r)
	after := obj(current.Object["status"])
	if !equal(before, obj(current.Object["spec"])) || after["driftPending"] != true || after["lastSuccessTime"] != oldSuccess || after["lastCheckTime"] != oldCheck || obj(after["resolvedSource"])["reference"] != "old-base-revision" {
		t.Fatalf("partial operation mutated base configuration or convergence: %v", after)
	}
	if conditionTrue(current, "Ready") || individualPhase(t, r, "b") != "Succeeded" {
		t.Fatal(current)
	}
	sequence := getRun(t, r)["sequence"]
	tick(t, r, 10)
	if getRun(t, r)["sequence"] != sequence {
		t.Fatal("completed request replayed")
	}
}

func TestIndividualValidationRejectsWholeRequestWithoutWorkflow(t *testing.T) {
	cases := []struct {
		name   string
		mutate func(*unstructured.Unstructured)
	}{
		{"unknown-key", func(o *unstructured.Unstructured) {
			obj(o.Object["spec"])["runtimeOverrides"] = M{"unregistered": "value"}
		}},
		{"invalid-enum", func(o *unstructured.Unstructured) {
			obj(o.Object["spec"])["runtimeOverrides"] = M{"operation": "destroy"}
		}},
		{"invalid-pattern", func(o *unstructured.Unstructured) {
			obj(o.Object["spec"])["runtimeOverrides"] = M{"instance_id": "prefix-local-a-suffix"}
		}},
		{"stale-uid", func(o *unstructured.Unstructured) { obj(obj(o.Object["spec"])["stackRef"])["uid"] = "old-stack-uid" }},
		{"stale-generation", func(o *unstructured.Unstructured) { obj(obj(o.Object["spec"])["stackRef"])["generation"] = int64(1) }},
		{"stale-revision", func(o *unstructured.Unstructured) {
			obj(obj(o.Object["spec"])["stackRef"])["revisionAnnotation"] = "old-revision"
		}},
		{"oversize", func(o *unstructured.Unstructured) {
			obj(o.Object["spec"])["runtimeOverrides"] = M{"instance_id": strings.Repeat("x", 257)}
		}},
		{"control-character", func(o *unstructured.Unstructured) {
			obj(o.Object["spec"])["runtimeOverrides"] = M{"instance_id": "local-a\n"}
		}},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			r, _ := demandFixture(t)
			request := submitIndividual(t, r, "invalid", nil)
			tc.mutate(request)
			if err := r.Update(context.Background(), request); err != nil {
				t.Fatal(err)
			}
			tick(t, r, 4)
			noWorkflows(t, r)
			if individualPhase(t, r, "invalid") != "Rejected" {
				t.Fatal(getIndividual(t, r, "invalid"))
			}
		})
	}
}

func TestIndividualMissingTargetAndNamespaceCannotRedirect(t *testing.T) {
	r, _ := demandFixture(t)
	request := submitIndividual(t, r, "missing", nil)
	obj(obj(request.Object["spec"])["stackRef"])["name"] = "other"
	if err := r.Update(context.Background(), request); err != nil {
		t.Fatal(err)
	}
	processIndividual(t, r, "missing")
	if individualPhase(t, r, "missing") != "Rejected" {
		t.Fatal(getIndividual(t, r, "missing"))
	}
	outside := submitIndividual(t, r, "outside", nil)
	if err := r.Delete(context.Background(), outside); err != nil {
		t.Fatal(err)
	}
	outside.SetResourceVersion("")
	outside.SetNamespace("outside")
	if err := r.Create(context.Background(), outside); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 4)
	noWorkflows(t, r)
}

func TestIndividualRetryKeepsSnapshotAndRequestIdentity(t *testing.T) {
	r, _ := demandFixture(t)
	change(t, r, "reconciliation", M{"mode": "OnDemand", "retryPolicy": M{"strategy": "Fixed", "interval": "1s", "maxRetries": int64(1)}})
	tick(t, r, 2)
	request := submitIndividual(t, r, "retry", M{"instance_id": "local-b"})
	tick(t, r, 3)
	first := copyMap(getRun(t, r))
	submitIndividual(t, r, "later", M{"instance_id": "local-c"})
	workflowStatus(t, r, "Failed", "", "", "")
	tick(t, r, 2)
	if individualPhase(t, r, "retry") != "Accepted" {
		t.Fatal(getIndividual(t, r, "retry"))
	}
	r.Now = func() time.Time { return fixed.Add(2 * time.Second) }
	restarted := *r
	r = &restarted
	tick(t, r, 3)
	next := getRun(t, r)
	if next["workflow"] == first["workflow"] || num(next["attempt"]) != 1 || obj(next["runRequest"])["uid"] != string(request.GetUID()) || !equal(next["intent"], first["intent"]) {
		t.Fatalf("retry lost snapshot: first=%v next=%v", first, next)
	}
	workflowStatus(t, r, "Failed", "", "", "")
	tick(t, r, 2)
	if individualPhase(t, r, "retry") != "Failed" {
		t.Fatal(getIndividual(t, r, "retry"))
	}
	if obj(getRun(t, r)["runRequest"])["name"] != "later" {
		t.Fatal("final failure lost the next queued request")
	}
}

func TestIndividualDefinitionChangeCancelsBeforeClaim(t *testing.T) {
	r, _ := demandFixture(t)
	submitIndividual(t, r, "obsolete", M{"instance_id": "local-b"})
	tick(t, r, 3)
	workflowStatus(t, r, "Running", "Waiting", "", "")
	change(t, r, "inputs", M{"instance_id": "local-z", "operation": "verify"})
	tick(t, r, 1)
	if !yes(getRun(t, r)["cancelling"]) || getRun(t, r)["authorization"] != nil {
		t.Fatal("obsolete attempt kept authorization")
	}
	workflowStatus(t, r, "Failed", "", "", "")
	tick(t, r, 3)
	if individualPhase(t, r, "obsolete") != "Cancelled" || reason(t, r) != "OnDemandIdle" {
		t.Fatal(getStack(t, r))
	}
}

func TestIndividualBacklogAndExpiryAreVisible(t *testing.T) {
	r, _ := demandFixture(t)
	for i := 0; i < 103; i++ {
		submitIndividual(t, r, fmt.Sprintf("q-%03d", i), nil)
	}
	processIndividual(t, r, "q-102")
	if individualPhase(t, r, "q-102") != "Rejected" || obj(getIndividual(t, r, "q-102").Object["status"])["reason"] != "BacklogLimit" {
		t.Fatal(getIndividual(t, r, "q-102"))
	}
	tick(t, r, 2)
	if obj(getRun(t, r)["runRequest"])["name"] != "q-000" || individualPhase(t, r, "q-100") != "Rejected" {
		t.Fatal(getRun(t, r))
	}
	expired := submitIndividual(t, r, "expired", nil)
	r.Now = func() time.Time { return fixed.Add(25 * time.Hour) }
	processIndividual(t, r, expired.GetName())
	if individualPhase(t, r, "expired") != "Expired" {
		t.Fatal(getIndividual(t, r, "expired"))
	}
}

func TestRunConfigurationConflictsFailClosedWithoutAdmission(t *testing.T) {
	for _, conflict := range []M{{"mode": "OnDemand", "driftCheckInterval": "1h"}, {"mode": "OnDemand", "driftCheckSchedule": M{"cron": "* * * * *", "timeZone": "UTC"}}, {"mode": "Unknown"}} {
		r, _ := demandFixture(t)
		change(t, r, "reconciliation", conflict)
		tick(t, r, 3)
		noWorkflows(t, r)
		if reason(t, r) != "InvalidIntent" {
			t.Fatal(getStack(t, r))
		}
	}
	r, _ := demandFixture(t)
	change(t, r, "lifecycle", M{"destroy": true})
	tick(t, r, 3)
	noWorkflows(t, r)
	if _, err := Intent(getStack(t, r)); err == nil {
		t.Fatal("OnDemand destroy accepted")
	}
}
