package controller

import (
	"context"
	"testing"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

func finishRefDestroy(t *testing.T, deleting bool) (*Reconciler, *unstructured.Unstructured) {
	t.Helper()
	r, parent := setupManagedRefClaim(t)
	tick(t, r, 1)
	workflowStatus(t, r, "Succeeded", "Running", "Verified", "plan")
	tick(t, r, 2)
	if !conditionTrue(getStack(t, r), "Ready") {
		t.Fatal("apply", reason(t, r))
	}
	changeProducerPublication(t, r, parent)
	if deleting {
		change(t, r, "lifecycle", M{"deletionPolicy": "Destroy"})
		if err := r.Delete(context.Background(), getStack(t, r)); err != nil {
			t.Fatal(err)
		}
		tick(t, r, 1) // freeze deletionIntent
	} else {
		change(t, r, "lifecycle", M{"destroy": true})
	}
	tick(t, r, 3)
	identifyWorkflow(t, r, "destroy-native")
	workflowStatus(t, r, "Running", "Running", "", "destroy-plan")
	tick(t, r, 2)
	run := getRun(t, r)
	req, err := requestFor(run)
	if err != nil {
		t.Fatal(err)
	}
	if req.Intent.Operation != ex.Destroy || req.Intent.Inputs["vpc"] != "vpc-example" {
		t.Fatal("destroy switched targets")
	}
	claim := ex.Object("IaCStackClaim")
	claim.SetName("claim-" + req.Workflow)
	claim.SetNamespace(req.Intent.Namespace)
	claim.SetUID("destroy-claim")
	spec := ex.RequestSpec(req, "destroy-native")
	spec["grantID"], spec["authorization"] = obj(run["grant"])["id"], "destroy-plan"
	claim.Object["spec"] = spec
	if err := r.Create(context.Background(), claim); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 1)
	workflowStatus(t, r, "Succeeded", "Running", "Verified", "destroy-plan")
	tick(t, r, 1)
	child := getStack(t, r)
	status := obj(child.Object["status"])
	if obj(status["execution"])["result"] != "Destroyed" || !confirmed(obj(status["execution"])) {
		t.Fatal("destroy execution", reason(t, r))
	}
	if status["lastEffectiveIntent"] != nil {
		t.Fatal("retained applied snapshot after destroy")
	}
	return r, parent
}

func TestInputRefsDestroyTerminalDependency(t *testing.T) {
	r, parent := finishRefDestroy(t, false)
	run := getRun(t, r)
	tick(t, r, 3)
	child := getStack(t, r)
	if !conditionTrue(child, "Destroyed") {
		t.Fatalf("lost Destroyed condition on re-observation: %s", reason(t, r))
	}
	s, err := specOf(parent)
	if err != nil {
		t.Fatal(err)
	}
	if why := dependencyReason([]unstructured.Unstructured{*parent, *child}, parent, s, "destroy"); why != "" {
		t.Fatal(why)
	}
	if getRun(t, r)["sequence"] != run["sequence"] {
		t.Fatal("duplicate execution")
	}
}

func TestInputRefsDestroyFinalizer(t *testing.T) {
	r, _ := finishRefDestroy(t, true)
	key := client.ObjectKeyFromObject(getStack(t, r))
	tick(t, r, 2)
	if err := r.Get(context.Background(), key, stackObject()); !apierrors.IsNotFound(err) {
		t.Fatalf("stack not finalized after confirmed destroy: %v", err)
	}
}

func TestInputRefsDestroyRestoresCondition(t *testing.T) {
	r, _ := finishRefDestroy(t, false)
	before := getRun(t, r)
	// Simulate the status left by a controller that lost the terminal condition.
	if err := r.report(context.Background(), getStack(t, r), "ReconcileBlocked", "InvalidIntent", "", M{}); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 2)
	if !conditionTrue(getStack(t, r), "Destroyed") || reason(t, r) != "Verified" {
		t.Fatal("terminal condition was not recovered")
	}
	change(t, r, "executionData", []any{"LABEL"})
	tick(t, r, 2)
	after := getRun(t, r)
	if !conditionTrue(getStack(t, r), "Destroyed") || before["sequence"] != after["sequence"] ||
		before["workflowUID"] != after["workflowUID"] || !equal(before["intent"], after["intent"]) {
		t.Fatal("metadata edit lost or replaced the completed destroy")
	}
}

func TestInputRefsDestroyRejectsDifferentTargetOrReceipt(t *testing.T) {
	r, _ := finishRefDestroy(t, false)
	o := getStack(t, r)
	for key, edit := range map[string]func(spec, status, run M){
		"other output":       func(spec, status, run M) { obj(obj(spec["inputRefs"])["vpc"])["output"] = "other" },
		"literal":            func(spec, status, run M) { spec["inputs"] = M{"new": "value"} },
		"source":             func(spec, status, run M) { obj(spec["sourceRef"])["path"] = "other" },
		"no execution":       func(spec, status, run M) { delete(status, "execution") },
		"no receipt":         func(spec, status, run M) { delete(status, "claim") },
		"different workflow": func(spec, status, run M) { run["workflowUID"] = "different" },
		"unknown":            func(spec, status, run M) { run["closure"] = "Unknown" },
		"unfinished":         func(spec, status, run M) { delete(run, "finishedAt") },
		"other result":       func(spec, status, run M) { run["result"] = "Ready" },
		"other reason":       func(spec, status, run M) { run["reason"] = "OutcomeUncertain" },
		"damaged snapshot":   func(spec, status, run M) { obj(obj(run["intent"])["inputs"])["vpc"] = "different" },
	} {
		t.Run(key, func(t *testing.T) {
			view := o.DeepCopy()
			status := obj(view.Object["status"])
			edit(obj(view.Object["spec"]), status, obj(status["execution"]))
			if _, err := Intent(view); err == nil {
				t.Fatal("accepted a different target or incomplete destroy evidence")
			}
		})
	}
}
