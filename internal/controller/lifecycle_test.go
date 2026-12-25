package controller

import (
	"context"
	"testing"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
)

func TestLifecycleFrozenAttempt(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 2)
	o := getStack(t, r)
	run := obj(obj(o.Object["status"])["execution"])
	run["futureField"] = M{"zero": int64(0), "flag": false}
	delete(run, "definitionDigest")
	if err := r.Status().Update(context.Background(), o); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 3)
	got := getRun(t, r)
	if !equal(got["futureField"], run["futureField"]) || got["sequence"] != run["sequence"] || got["intentHash"] != run["intentHash"] {
		t.Fatal("lost legacy reservation or unknown status")
	}
	if _, err := requestFor(got); err != nil {
		t.Fatal(err)
	}
	for key, bad := range (M{"sequence": int64(0), "attempt": false, "trigger": nil, "origin": "DriftCheck", "workflowUID": true, "workflow": "another", "intentHash": "wrong", "children": "invalid"}) {
		changed := copyMap(got)
		if bad == nil {
			delete(changed, key)
		} else {
			changed[key] = bad
		}
		if _, err := requestFor(changed); err == nil {
			t.Errorf("accepted invalid %s", key)
		}
	}
}

func TestLifecycleBaseEvidence(t *testing.T) {
	r := readyContinuous(t, false)
	submitIndividual(t, r, "operation", M{})
	tick(t, r, 3)
	identifyWorkflow(t, r, "request-run")
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 2)
	run := getRun(t, r)
	if !preservesBase(run, false) {
		t.Fatal("valid base rejected")
	}
	for name, bad := range map[string]func(M){
		"future proof":        func(m M) { obj(m["verifiedBase"])["sequence"] = m["sequence"] },
		"zero proof":          func(m M) { obj(m["verifiedBase"])["sequence"] = int64(0) },
		"missing reason":      func(m M) { delete(obj(m["verifiedBase"]), "reason") },
		"unverified":          func(m M) { obj(m["verifiedBase"])["reason"] = "ExecutionFailed" },
		"no native identity":  func(m M) { delete(m, "workflowUID") },
		"missing finish":      func(m M) { delete(m, "finishedAt") },
		"malformed finish":    func(m M) { m["finishedAt"] = false },
		"closed observation":  func(m M) { m["observationEndedAt"] = m["finishedAt"] },
		"inconsistent result": func(m M) { m["result"] = "Failed" },
	} {
		m := copyMap(run)
		bad(m)
		if preservesBase(m, false) {
			t.Errorf("accepted %s", name)
		}
	}
}

func managedGrant(t *testing.T) *Reconciler {
	t.Helper()
	r, _ := fixture(t)
	r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Contract.ControllerClaim = true
	tick(t, r, 3)
	identifyWorkflow(t, r, "exec")
	workflowStatus(t, r, "Running", "Running", "", "plan")
	tick(t, r, 2)
	if _, ok := readGrant(getRun(t, r)); !ok {
		t.Fatal("expected a valid controller grant")
	}
	return r
}

func TestLifecyclePartialGrant(t *testing.T) {
	r := managedGrant(t)
	o := getStack(t, r)
	run := obj(obj(o.Object["status"])["execution"])
	for _, key := range []string{"policy", "id", "token", "expiresAt"} {
		altered := copyMap(run)
		delete(obj(altered["grant"]), key)
		if _, ok := readGrant(altered); ok {
			t.Errorf("grant missing %s was accepted", key)
		}
	}
	delete(obj(run["grant"]), "id")
	if err := r.Status().Update(context.Background(), o); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 1)
	after := getRun(t, r)
	if reason(t, r) != "ClaimRejected" || !yes(after["cancelling"]) || after["authorization"] != nil || after["grant"] != nil {
		t.Fatal("damaged grant survived")
	}
}

func TestLifecycleClaimIdentity(t *testing.T) {
	r := managedGrant(t)
	run := getRun(t, r)
	req, err := requestFor(run)
	if err != nil {
		t.Fatal(err)
	}
	claim := ex.Object("IaCStackClaim")
	claim.SetName("claim-" + req.Workflow)
	claim.SetNamespace(req.Intent.Namespace)
	claim.SetUID("claim-uid")
	spec := ex.RequestSpec(req, "exec")
	spec["grantID"], spec["authorization"] = obj(run["grant"])["id"], "plan"
	claim.Object["spec"] = spec
	if err := r.Create(context.Background(), claim); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 1)
	o := getStack(t, r)
	status := obj(o.Object["status"])
	run = obj(status["execution"])
	if !claimed(status, run) {
		t.Fatal("accepted claim not recognized")
	}
	for key, bad := range (M{"uid": "", "workflowUID": "different", "grantID": "other", "acceptedAt": fixed.Add(2 * time.Minute).Format(time.RFC3339), "authorization": false}) {
		changed := copyMap(status)
		obj(changed["claim"])[key] = bad
		if claimed(changed, run) {
			t.Errorf("accepted invalid managed claim %s", key)
		}
	}
	// The core reads the same receipt for the two managed profiles. Child
	// discovery and producer identity belong to their native adapters.
	for _, profile := range []M{
		{"controllerClaim": true},
		{"controllerClaim": true, "engine": "tekton", "kind": "PipelineRun", "apiVersion": "tekton.dev/v1"},
	} {
		m := copyMap(run)
		m["integration"] = profile
		if readClaim(status, m) != claimAccepted || readClaim(M{}, m) != claimInconsistent {
			t.Fatal("claim handling depends on engine")
		}
	}
	// A partial receipt is not evidence that it is safe to cancel or replay.
	delete(obj(status["claim"]), "uid")
	if err := r.Status().Update(context.Background(), o); err != nil {
		t.Fatal(err)
	}
	change(t, r, "suspend", true)
	tick(t, r, 3)
	after := getRun(t, r)
	if reason(t, r) != "InvalidExecution" || after["closure"] != "Unknown" || yes(after["cancelling"]) || after["sequence"] != run["sequence"] || obj(current(t, r).Object["spec"])["shutdown"] != nil {
		t.Fatal("inconsistent claim did not block safely")
	}
}
