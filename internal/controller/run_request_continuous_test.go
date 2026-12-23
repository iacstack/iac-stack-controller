package controller

import (
	"context"
	"testing"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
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

func TestContinuousIndividualResultRequiresSeparateBaseReconciliation(t *testing.T) {
	for _, explicit := range []bool{false, true} {
		label := map[bool]string{false: "default-absent", true: "explicit"}[explicit]
		t.Run(label, func(t *testing.T) {
			r := continuousRequestFixture(t, explicit)
			spec := copyMap(obj(getStack(t, r).Object["spec"]))
			tick(t, r, 4)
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
			if conditionTrue(getStack(t, r), "Ready") || base["runRequest"] != nil || base["workflow"] == operation["workflow"] ||
				num(base["sequence"]) != num(operation["sequence"])+1 || obj(obj(base["intent"])["inputs"])["instance_id"] != "local-a" {
				t.Fatal("partial request skipped separate base reconciliation", getStack(t, r))
			}
			for _, field := range []string{"lastCheckTime", "lastSuccessTime", "lastDriftTime", "resolvedSource", "driftPending"} {
				if !equal(status[field], baseline[field]) {
					t.Fatalf("individual result promoted base field %s: before=%v after=%v", field, baseline[field], status[field])
				}
			}
			if !equal(spec, obj(getStack(t, r).Object["spec"])) {
				t.Fatal("individual operation rewrote base spec")
			}
			tick(t, r, 2)
			workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
			tick(t, r, 3)
			stack := getStack(t, r)
			if !conditionTrue(stack, "Ready") || getRun(t, r)["result"] != "Ready" ||
				obj(stack.Object["status"])["lastCheckTime"] != r.stamp() {
				t.Fatal("base did not independently reconverge", stack)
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
