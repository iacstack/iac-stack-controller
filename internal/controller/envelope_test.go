package controller

import (
	"context"
	"encoding/json"
	"strings"
	"testing"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

// Pad a synthetic wire fixture independently of user input validation. The
// transport budget includes identity, escaped strings and optional fields.
func sizedSource(t *testing.T, r *Reconciler, bytes int) {
	t.Helper()
	o := getStack(t, r)
	o.SetGeneration(o.GetGeneration() + 1)
	source := obj(obj(o.Object["spec"])["sourceRef"])
	intent, err := Intent(o)
	if err != nil {
		t.Fatal(err)
	}
	id := ex.AttemptIdentity(intent, 1)
	raw, err := json.Marshal(M{"workflow": id.Workflow, "intentHash": id.IntentHash, "intent": intent})
	if err != nil {
		t.Fatal(err)
	}
	source["repository"] = str(source["repository"]) + strings.Repeat("a", bytes-len(raw))
	if err := r.Update(context.Background(), o); err != nil {
		t.Fatal(err)
	}
}

func TestFinalRequestBudget(t *testing.T) {
	for _, size := range []int{ex.MaxRequestBytes - 1, ex.MaxRequestBytes, ex.MaxRequestBytes + 1} {
		r, _ := fixture(t)
		change(t, r, "inputs", M{"legacy": "<&>", "literal": "007"})
		sizedSource(t, r, size)
		tick(t, r, 3)
		run := getRun(t, r)
		if size <= ex.MaxRequestBytes {
			req, err := requestFor(run)
			wire, _ := json.Marshal(req)
			if err != nil || len(wire) != size || req.Intent.Inputs["literal"] != "007" || individualWorkflowCount(t, r) != 1 {
				t.Fatalf("valid request %d, encoded %d: %v", size, len(wire), err)
			}
			continue
		}
		if len(run) != 0 || reason(t, r) != "RequestTooLarge" {
			t.Fatalf("oversize reserved: sequence=%d reason=%s", num(run["sequence"]), reason(t, r))
		}
		noWorkflows(t, r)
		change(t, r, "sourceRef", M{"repository": "repo", "path": "module"})
		tick(t, r, 3)
		if num(getRun(t, r)["sequence"]) != 1 || individualWorkflowCount(t, r) != 1 {
			t.Fatal("corrected request must start exactly once")
		}
	}
}

func TestIndividualAndSlotEnvelope(t *testing.T) {
	r, _ := demandFixture(t)
	sizedSource(t, r, ex.MaxRequestBytes)
	submitIndividual(t, r, "event", nil)
	tick(t, r, 2)
	st := obj(getIndividual(t, r, "event").Object["status"])
	if st["reason"] != "RequestTooLarge" || st["phase"] != "Rejected" || st["closure"] != "NotStarted" || len(getRun(t, r)) != 0 {
		t.Fatalf("unexpected receipt %v / %v", st["reason"], st["phase"])
	}
	o := getStack(t, r)
	obj(o.Object["status"])["resolvedSource"] = M{"binding": "backend", "reference": "commit"}
	if err := r.Status().Update(context.Background(), o); err != nil {
		t.Fatal(err)
	}
	reconcileRequestSlot(t, r, name, r.StackNamespace, string(o.GetUID()), 1)
	tick(t, r, 2)
	if len(getRun(t, r)) != 0 || obj(getStack(t, r).Object["status"])["lastReconcileRequest"] != nil || reason(t, r) != "RequestTooLarge" {
		t.Fatal("slot acknowledged before validating binding")
	}
	noWorkflows(t, r)
	change(t, r, "sourceRef", M{"repository": "repo", "path": "module"})
	tick(t, r, 3)
	if num(getRun(t, r)["sequence"]) != 1 || individualWorkflowCount(t, r) != 1 || individualPhase(t, r, "event") != "Rejected" {
		t.Fatal("slot lost or rejected request reopened")
	}
}

func TestRetryEnvelopeIncludesResolution(t *testing.T) {
	r, _ := fixture(t)
	sizedSource(t, r, ex.MaxRequestBytes)
	tick(t, r, 3)
	identifyWorkflow(t, r, "source-uid")
	workflowStatus(t, r, "Failed", "Running", "", "")
	tick(t, r, 2)
	old := getRun(t, r)
	if old["retryEligible"] != false || old["retryBlockedReason"] != tooLarge {
		t.Fatalf("retry projection %v", old["retryBlockedReason"])
	}
	q := retryObject()
	q.SetName("retry-" + str(old["workflow"]))
	q.SetNamespace(r.StackNamespace)
	q.SetUID("retry-uid")
	q.Object["spec"] = ex.RetrySpec(old)
	ctx := context.Background()
	if err := r.Create(ctx, q); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 2)
	if err := r.Get(ctx, client.ObjectKeyFromObject(q), q); err != nil {
		t.Fatal(err)
	}
	st := obj(q.Object["status"])
	if st["phase"] != "Rejected" || st["reason"] != tooLarge || st["closure"] != "NotStarted" {
		t.Fatalf("delegated retry %v", st["reason"])
	}
	o := getStack(t, r)
	annotations := o.GetAnnotations()
	annotations[retryAnnotation] = str(old["workflow"])
	o.SetAnnotations(annotations)
	if err := r.Update(ctx, o); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 2)
	if reason(t, r) != tooLarge || getRun(t, r)["workflow"] != old["workflow"] || individualWorkflowCount(t, r) != 1 {
		t.Fatal("retry displaced the prior execution")
	}
}

func TestPreviouslyOversizedReservation(t *testing.T) {
	for _, proof := range []string{"absent", "created", "workflowUID", "launchAttempted", "grant", "claim", "native", "hash", "legacy", "binding", "result", "time", "unknown", "reviewBinding"} {
		t.Run(proof, func(t *testing.T) {
			r, _ := fixture(t)
			r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Contract.ControllerClaim = proof != "legacy"
			sizedSource(t, r, ex.MaxRequestBytes+1)
			tick(t, r, 1)
			o := getStack(t, r)
			d, err := Intent(o)
			if err != nil {
				t.Fatal(err)
			}
			old := execution(d, nil, "GitOps", 0)
			old["definitionDigest"] = ex.DefinitionDigest(o)
			old["workflowRef"], old["integration"] = r.DefaultWorkflow, r.Engines[r.DefaultWorkflow].Snapshot()
			old["closure"], old["scheduledAt"] = "Unknown", r.stamp()
			switch proof {
			case "unknown", "reviewBinding":
				old[proof] = M{"version": "v1"}
			case "created", "launchAttempted":
				old[proof] = true
			case "workflowUID":
				old["workflowUID"] = "old"
			case "grant":
				old["grant"] = M{"token": "prior"}
			case "hash":
				old["intentHash"] = strings.Repeat("a", 64)
			case "time":
				old["scheduledAt"] = "0001-01-01T00:00:00Z"
			case "binding":
				old["binding"] = "invalid binding"
			case "native":
				wf := argo.WorkflowObject()
				wf.SetName(str(old["workflow"]))
				wf.SetNamespace(str(obj(old["integration"])["namespace"]))
				if err := r.Create(context.Background(), wf); err != nil {
					t.Fatal(err)
				}
			case "claim":
				q := ex.Object("IaCStackClaim")
				q.SetName("claim-" + str(old["workflow"]))
				q.SetNamespace(o.GetNamespace())
				if err := r.Create(context.Background(), q); err != nil {
					t.Fatal(err)
				}
			}
			o.Object["status"] = M{"execution": old}
			if proof == "result" {
				obj(o.Object["status"])["result"] = "invalid"
			}
			if err := r.Status().Update(context.Background(), o); err != nil {
				t.Fatal(err)
			}
			change(t, r, "sourceRef", M{"repository": "repo", "path": "module"})
			tick(t, r, 4)
			got := getRun(t, r)
			if proof == "absent" {
				if got["sequence"] != int64(2) || individualWorkflowCount(t, r) != 1 {
					t.Fatalf("no recovery, reason=%s", reason(t, r))
				}
			} else if got["workflow"] != old["workflow"] || got["finishedAt"] != nil || got["closure"] != "Unknown" || reason(t, r) != "InvalidExecution" {
				t.Fatalf("unsafe recovery, reason=%s", reason(t, r))
			}
		})
	}
}

func TestDestroyDoesNotFreezeInvalidRequest(t *testing.T) {
	r, _ := fixture(t)
	change(t, r, "lifecycle", M{"deletionPolicy": "Destroy"})
	sizedSource(t, r, ex.MaxRequestBytes+10)
	tick(t, r, 1)
	if err := r.Delete(context.Background(), getStack(t, r)); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 2)
	if len(getRun(t, r)) != 0 || reason(t, r) != tooLarge || obj(getStack(t, r).Object["status"])["deletionIntent"] != nil {
		t.Fatal("unusable destroy request was frozen")
	}
	noWorkflows(t, r)
	change(t, r, "sourceRef", M{"repository": "repo", "path": "module"})
	tick(t, r, 4)
	if obj(getRun(t, r)["intent"])["operation"] != "destroy" || individualWorkflowCount(t, r) != 1 {
		t.Fatal("corrected destroy did not start")
	}
}

func TestStringOnlyCompatibility(t *testing.T) {
	r, _ := fixture(t)
	inputs := M{}
	for k := 'a'; k <= 'x'; k++ {
		inputs[string(k)] = strings.Repeat("<", 256)
	}
	change(t, r, "inputs", inputs)
	tick(t, r, 3)
	req, err := requestFor(getRun(t, r))
	wire, _ := json.Marshal(req.Intent.Inputs)
	if err != nil || len(wire) <= 32*1024 || !equal(req.Intent.Inputs, inputs) || individualWorkflowCount(t, r) != 1 {
		t.Fatalf("legacy text map round trip, bytes=%d error=%v", len(wire), err)
	}
}
