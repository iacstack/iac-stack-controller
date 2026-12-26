package controller

import (
	"context"
	"testing"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/types"
)

func individualWorkflowCount(t *testing.T, r *Reconciler) int {
	t.Helper()
	list := &unstructured.UnstructuredList{}
	list.SetGroupVersionKind(argo.WorkflowObject().GroupVersionKind().GroupVersion().WithKind("WorkflowList"))
	if err := r.List(context.Background(), list); err != nil {
		t.Fatal(err)
	}
	return len(list.Items)
}

func continuousRequestFixture(t *testing.T, explicit bool) *Reconciler {
	t.Helper()
	r, _ := fixture(t)
	change(t, r, "inputs", M{"instance_id": "local-a", "operation": "verify"})
	change(t, r, "allowedOverrides", M{"instance_id": M{"enum": []any{"local-a", "local-b"}}})
	if explicit {
		change(t, r, "reconciliation", M{"mode": "Continuous"})
	}
	return r
}

func TestContinuousNoChangesPreservesVerifiedBase(t *testing.T) {
	for _, explicit := range []bool{false, true} {
		label := map[bool]string{false: "default-absent", true: "explicit"}[explicit]
		t.Run(label, func(t *testing.T) {
			r := continuousRequestFixture(t, explicit)
			spec := copyMap(obj(getStack(t, r).Object["spec"]))
			tick(t, r, 4)
			identifyWorkflow(t, r, "base-uid")
			if getRun(t, r)["trigger"] != "GitOps" || getRun(t, r)["runRequest"] != nil {
				t.Fatal("Continuous creation stopped reconciling automatically", getRun(t, r))
			}
			workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
			tick(t, r, 2)
			baseline := copyMap(obj(getStack(t, r).Object["status"]))
			if !conditionTrue(getStack(t, r), "Ready") {
				t.Fatal("base fixture did not converge", baseline)
			}
			r.Now = func() time.Time { return fixed.Add(time.Minute) }
			request := submitIndividual(t, r, "continuous-operation", M{"instance_id": "local-b"})
			tick(t, r, 3)
			identifyWorkflow(t, r, "operation-uid")
			operation := copyMap(getRun(t, r))
			if operation["trigger"] != "RunRequest" || obj(operation["runRequest"])["uid"] != string(request.GetUID()) ||
				obj(obj(operation["intent"])["inputs"])["instance_id"] != "local-b" ||
				obj(obj(operation["baseIntent"])["inputs"])["instance_id"] != "local-a" {
				t.Fatal("individual operation lost its separate frozen inputs", operation)
			}
			workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
			tick(t, r, 2)
			terminal := copyMap(obj(getIndividual(t, r, request.GetName()).Object["status"]))
			status := obj(getStack(t, r).Object["status"])
			base := getRun(t, r)
			if terminal["phase"] != "Succeeded" || terminal["reason"] != "NoChanges" || str(terminal["finishedAt"]) == "" {
				t.Fatal("individual result was not preserved", terminal)
			}
			if !conditionTrue(getStack(t, r), "Ready") || base["workflow"] != operation["workflow"] || base["sequence"] != operation["sequence"] {
				t.Fatal("redundant base execution", base)
			}
			for _, field := range []string{"lastCheckTime", "lastSuccessTime", "lastDriftTime", "resolvedSource", "driftPending"} {
				if !equal(status[field], baseline[field]) {
					t.Fatalf("individual result promoted base field %s: before=%v after=%v", field, baseline[field], status[field])
				}
			}
			if !equal(spec, obj(getStack(t, r).Object["spec"])) {
				t.Fatal("individual operation rewrote base spec")
			}
			tick(t, r, 3)
			if individualWorkflowCount(t, r) != 2 {
				t.Fatal("unexpected additional workflow")
			}
			if !equal(terminal, obj(getIndividual(t, r, request.GetName()).Object["status"])) {
				t.Fatal("base convergence overwrote the terminal operation record")
			}
			sequence := num(getRun(t, r)["sequence"])
			change(t, r, "inputs", M{"instance_id": "local-b", "operation": "verify"})
			tick(t, r, 3)
			if getRun(t, r)["trigger"] != "GitOps" || getRun(t, r)["runRequest"] != nil || num(getRun(t, r)["sequence"]) != sequence+1 {
				t.Fatal("Continuous edits unexpectedly need an individual request", getRun(t, r))
			}
		})
	}
}

func TestIndividualRequestWithoutHandshakeRejectsAndPreservesLegacyContinuous(t *testing.T) {
	for _, mode := range []string{"Continuous", "OnDemand"} {
		t.Run(mode, func(t *testing.T) {
			r := continuousRequestFixture(t, true)
			if mode == "OnDemand" {
				change(t, r, "reconciliation", M{"mode": mode})
			}
			disabled := false
			r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Contract.Authorization = &disabled
			if err := r.Engines[r.DefaultWorkflow].Validate(); err != nil {
				t.Fatal("fixture is a valid legacy no-handshake integration", err)
			}
			tick(t, r, 4)
			var legacy M
			if mode == "Continuous" {
				workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
				tick(t, r, 2)
				legacy = copyMap(getRun(t, r))
				if !conditionTrue(getStack(t, r), "Ready") {
					t.Fatal("legacy no-handshake reconciliation regressed")
				}
			} else {
				noWorkflows(t, r)
			}
			beforeWorkflows := individualWorkflowCount(t, r)
			request := submitIndividual(t, r, "no-handshake", M{"instance_id": "local-b"})
			processIndividual(t, r, request.GetName())
			tick(t, r, 4)
			status := obj(getIndividual(t, r, request.GetName()).Object["status"])
			if individualWorkflowCount(t, r) != beforeWorkflows {
				t.Fatal("request without handshake created another Workflow")
			}
			if status["phase"] != "Rejected" || status["reason"] != "AuthorizationRequired" ||
				status["acceptedAt"] != nil || status["workflow"] != nil {
				t.Fatal("request admitted without its technical handshake", status)
			}
			stackStatus := obj(getStack(t, r).Object["status"])
			if stackStatus["claim"] != nil || getRun(t, r)["authorization"] != nil || getRun(t, r)["runRequest"] != nil {
				t.Fatal("rejected request acquired execution or authorization", stackStatus)
			}
			if mode == "OnDemand" {
				noWorkflows(t, r)
			} else if !equal(legacy, getRun(t, r)) || !conditionTrue(getStack(t, r), "Ready") {
				t.Fatal("rejected individual request disrupted legacy reconciliation", getRun(t, r))
			}
		})
	}
}

func identifyWorkflow(t *testing.T, r *Reconciler, uid string) {
	t.Helper()
	w := current(t, r)
	ctx := context.Background()
	if err := r.Delete(ctx, w); err != nil {
		t.Fatal(err)
	}
	w.SetResourceVersion("")
	w.SetUID(types.UID(uid))
	if err := r.Create(ctx, w); err != nil {
		t.Fatal(err)
	}
}

func TestScheduleEditsPreserveAttemptAndReady(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 4)
	identifyWorkflow(t, r, "scheduled-uid")
	workflowStatus(t, r, "Running", "Waiting", "", "")
	tick(t, r, 1)
	first := getRun(t, r)
	for _, rec := range []M{{"mode": "Continuous", "driftCheckInterval": "1h"}, {"mode": "Continuous", "driftCheckSchedule": M{"cron": "0 1 * * *", "timeZone": "UTC"}}, {"retryPolicy": M{"strategy": "None"}}, {}} {
		change(t, r, "reconciliation", rec)
		tick(t, r, 2)
		run := getRun(t, r)
		if run["intentHash"] != first["intentHash"] || run["sequence"] != first["sequence"] || yes(run["cancelling"]) {
			t.Fatal(run)
		}
	}
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 2)
	change(t, r, "reconciliation", M{"driftCheckInterval": "2h"})
	tick(t, r, 2)
	if !conditionTrue(getStack(t, r), "Ready") || getRun(t, r)["sequence"] != first["sequence"] {
		t.Fatal(getRun(t, r))
	}
	change(t, r, "inputs", M{"message": "changed"})
	tick(t, r, 2)
	if getRun(t, r)["sequence"] == first["sequence"] {
		t.Fatal("real change ignored")
	}
}

func TestContinuousFailureBeforeClaimPreservesBase(t *testing.T) {
	r := continuousRequestFixture(t, false)
	tick(t, r, 4)
	identifyWorkflow(t, r, "base-uid")
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 2)
	request := submitIndividual(t, r, "failed-request", M{})
	tick(t, r, 3)
	identifyWorkflow(t, r, "failed-uid")
	workflowStatus(t, r, "Failed", "", "", "")
	tick(t, r, 4)
	if getRun(t, r)["trigger"] != "RunRequest" || individualWorkflowCount(t, r) != 2 || obj(getIndividual(t, r, request.GetName()).Object["status"])["phase"] != "Failed" {
		t.Fatal(getRun(t, r))
	}
}

func readyContinuous(t *testing.T, retry bool) *Reconciler {
	t.Helper()
	r := continuousRequestFixture(t, false)
	if retry {
		change(t, r, "reconciliation", M{"retryPolicy": M{"strategy": "Fixed", "interval": "1s", "maxRetries": int64(1)}})
	}
	tick(t, r, 4)
	identifyWorkflow(t, r, "base-uid")
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 2)
	return r
}

func TestIndividualRetryDoesNotLoseOrReopenRequest(t *testing.T) {
	for _, retry := range []bool{true, false} {
		r := readyContinuous(t, retry)
		request := submitIndividual(t, r, "frozen-op", M{"instance_id": "local-b"})
		tick(t, r, 3)
		identifyWorkflow(t, r, "operation-uid")
		workflowStatus(t, r, "Failed", "", "", "")
		tick(t, r, 3)
		first := copyMap(getRun(t, r))
		if !retry {
			change(t, r, "reconciliation", M{"retryPolicy": M{"strategy": "Fixed", "interval": "1s", "maxRetries": int64(1)}})
		}
		r.Now = func() time.Time { return fixed.Add(3 * time.Second) }
		restarted := *r
		tick(t, &restarted, 4)
		next := getRun(t, r)
		if retry {
			if next["trigger"] != "Retry" || num(next["attempt"]) != 1 || !equal(next["intent"], first["intent"]) || !equal(next["verifiedBase"], first["verifiedBase"]) {
				t.Fatal("lost automatic retry", next)
			}
		} else if next["sequence"] != first["sequence"] || individualPhase(t, r, request.GetName()) != "Failed" {
			t.Fatal("reopened a terminal request", next)
		}
	}
}

func TestContinuousClaimNeedsEvidenceOfEquivalentInputs(t *testing.T) {
	for _, tc := range []struct {
		name, value, phase, outcome, reason string
		sequence                            int64
	}{
		{"equivalent", "local-a", "Succeeded", "Verified", "RunSucceeded", 2},
		{"restore", "local-b", "Succeeded", "Verified", "", 3},
		{"uncertain", "local-b", "Failed", "", "OutcomeUncertain", 2},
	} {
		t.Run(tc.name, func(t *testing.T) {
			r := readyContinuous(t, false)
			submitIndividual(t, r, "operation", M{"instance_id": tc.value})
			tick(t, r, 3)
			identifyWorkflow(t, r, "operation-uid")
			grantAndClaim(t, r)
			workflowStatus(t, r, tc.phase, "Running", tc.outcome, "hash")
			tick(t, r, 4)
			run := getRun(t, r)
			if num(run["sequence"]) != tc.sequence || (tc.reason != "" && run["reason"] != tc.reason) {
				t.Fatal("unexpected convergence", run)
			}
			if tc.name == "restore" && (run["trigger"] != "GitOps" || obj(obj(run["intent"])["inputs"])["instance_id"] != "local-a") {
				t.Fatal("base inputs lost", run)
			}
			if tc.name == "uncertain" && (run["closure"] != "Unknown" || run["finishedAt"] != nil) {
				t.Fatal("invented closure", run)
			}
		})
	}
}

func TestUpgradeBackfillsMatchingGenerationWithoutNewExecution(t *testing.T) {
	r := readyContinuous(t, false)
	stack := getStack(t, r)
	run := obj(obj(stack.Object["status"])["execution"])
	before := run["intentHash"]
	delete(run, "definitionDigest")
	if err := r.Status().Update(context.Background(), stack); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 3)
	if str(getRun(t, r)["definitionDigest"]) == "" {
		t.Fatal("missing upgrade guard")
	}
	change(t, r, "reconciliation", M{"driftCheckInterval": "1h"})
	tick(t, r, 3)
	if getRun(t, r)["intentHash"] != before || individualWorkflowCount(t, r) != 1 {
		t.Fatal(getRun(t, r))
	}
}

func TestCompletedRequestGarbageCollectionDoesNotReconcile(t *testing.T) {
	r := readyContinuous(t, false)
	q := submitIndividual(t, r, "gc-operation", M{})
	tick(t, r, 3)
	identifyWorkflow(t, r, "operation-uid")
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 3)
	if err := r.Delete(context.Background(), getIndividual(t, r, q.GetName())); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 3)
	if individualWorkflowCount(t, r) != 2 || !conditionTrue(getStack(t, r), "Ready") {
		t.Fatal(getRun(t, r))
	}
}

func TestCompletedAliasChangeUsesNewSnapshot(t *testing.T) {
	r := readyContinuous(t, false)
	r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Parameters.Output.State = "new-state"
	tick(t, r, 2)
	if num(getRun(t, r)["sequence"]) != 2 || obj(getRun(t, r)["integration"])["state"] != "new-state" {
		t.Fatal(getRun(t, r))
	}
}
func TestRetryPolicyDoesNotReopenClosedFailure(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 4)
	identifyWorkflow(t, r, "failed-uid")
	workflowStatus(t, r, "Failed", "", "", "")
	tick(t, r, 3)
	change(t, r, "reconciliation", M{"retryPolicy": M{"strategy": "Fixed", "interval": "1s", "maxRetries": int64(1)}})
	r.Now = func() time.Time { return fixed.Add(time.Minute) }
	tick(t, r, 3)
	if individualWorkflowCount(t, r) != 1 || reason(t, r) != "RetriesExhausted" {
		t.Fatal(getRun(t, r))
	}
}
