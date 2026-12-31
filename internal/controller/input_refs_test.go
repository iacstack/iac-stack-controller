package controller

import (
	"context"
	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	argo "github.com/iacstack/iac-stack-controller/internal/execution/argo"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/types"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"strings"
	"testing"
)

func TestPublicInputSnapshot(t *testing.T) {
	_, source := fixture(t)
	source.SetName("network")
	obj(source.Object["spec"])["outputs"] = []any{"subnets"}
	output := M{"subnets": []any{"a", "b"}}
	source.Object["status"] = M{"conditions": []any{M{"type": "Ready", "status": "True", "observedGeneration": source.GetGeneration()}}, "outputs": output, "outputPublication": M{
		"state": "Fresh", "uid": string(source.GetUID()), "generation": source.GetGeneration(), "revision": source.GetAnnotations()[revision], "sha256": intentDigest(output), "sequence": int64(1), "workflowUID": "workflow-1", "intentHash": "hash",
	}}
	_, consumer := fixture(t)
	consumer.SetName("application")
	spec := api.StackSpec{Inputs: M{"count": int64(2)}, DependsOn: []api.Dependency{{Name: "network"}}}
	refs := map[string]api.OutputReference{"subnets": {Stack: "network", Output: "subnets"}}
	all := []unstructured.Unstructured{*source}
	inputs, provenance, err := resolvePublicInputs(consumer, spec, refs, all)
	if err != nil {
		t.Fatal(err)
	}
	if len(arr(inputs["subnets"])) != 2 || inputs["count"] != int64(2) || obj(provenance["subnets"])["workflowUID"] != "workflow-1" {
		t.Fatal("snapshot did not preserve data or provenance")
	}
	if err := validateFrozenPublicInputs(consumer, spec, refs, all, inputs, provenance); err != nil {
		t.Fatal(err)
	}
	changed := M{"subnets": []any{"c"}}
	obj(source.Object["status"])["outputs"] = changed
	obj(obj(source.Object["status"])["outputPublication"])["sha256"] = intentDigest(changed)
	obj(obj(source.Object["status"])["outputPublication"])["sequence"] = int64(2)
	all = []unstructured.Unstructured{*source}
	if err := validateFrozenPublicInputs(consumer, spec, refs, all, inputs, provenance); err != errOutputMismatch {
		t.Fatalf("expected changed provenance: %v", err)
	}
	if len(arr(inputs["subnets"])) != 2 {
		t.Fatal("snapshot mutated")
	}
	source.SetNamespace("another")
	if _, _, err := resolvePublicInputs(consumer, spec, refs, []unstructured.Unstructured{*source}); err == nil {
		t.Fatal("other namespace accepted")
	}
}

func setupInputRefConsumer(t *testing.T, managed bool) (*Reconciler, *unstructured.Unstructured, *unstructured.Unstructured) {
	r, o := fixture(t)
	if managed {
		r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Contract.ControllerClaim = true
	}
	source := stackObject()
	source.SetName("network")
	source.SetNamespace(o.GetNamespace())
	source.SetUID(types.UID("source-uid"))
	source.SetGeneration(1)
	source.Object["spec"] = M{"sourceRef": M{"repository": "https://example.org/stacks.git", "path": "network"}, "outputs": []any{"vpc_id"}}
	if err := r.Client.Create(context.Background(), source); err != nil {
		t.Fatal(err)
	}
	base, err := Intent(source)
	if err != nil {
		t.Fatal(err)
	}
	output := M{"vpc_id": "vpc-example"}
	source.Object["status"] = M{"observedGeneration": source.GetGeneration(), "conditions": []any{M{"type": "Ready", "status": "True", "observedGeneration": source.GetGeneration()}}, "outputs": output, "outputPublication": M{"state": "Fresh", "uid": string(source.GetUID()), "generation": source.GetGeneration(), "revision": "", "sequence": int64(1), "workflowUID": "source-workflow", "intentHash": strings.Repeat("a", 64), "sha256": intentDigest(output)}, "execution": M{"intent": base}}
	if err := r.Client.Status().Update(context.Background(), source); err != nil {
		t.Fatal(err)
	}
	o = getStack(t, r)
	obj(o.Object["spec"])["dependsOn"] = []any{M{"name": "network"}}
	obj(o.Object["spec"])["inputRefs"] = M{"vpc": M{"stack": "network", "output": "vpc_id"}}
	if err := r.Client.Update(context.Background(), o); err != nil {
		t.Fatal(err)
	}
	return r, o, source
}
func TestInputRefsManagedReservation(t *testing.T) {
	r, _, source := setupInputRefConsumer(t, true)
	tick(t, r, 2)
	run := getRun(t, r)
	if obj(obj(run["intent"])["inputs"])["vpc"] != "vpc-example" {
		t.Fatalf("missing effective input, status: %v", obj(getStack(t, r).Object["status"])["conditions"])
	}
	if _, err := requestFor(run); err != nil {
		t.Fatal(err)
	}
	child := getStack(t, r)
	declared, err := Intent(child)
	if err != nil || !sameDefinition(child, declared, run) {
		t.Fatal("snapshot changes declarative comparison")
	}
	// A changed producer must not mutate frozen child intent, or authorize it.
	current := stackObject()
	if err := r.Get(context.Background(), client.ObjectKeyFromObject(source), current); err != nil {
		t.Fatal(err)
	}
	status := obj(current.Object["status"])
	output := M{"vpc_id": "vpc-changed"}
	status["outputs"] = output
	pub := obj(status["outputPublication"])
	pub["sha256"] = intentDigest(output)
	pub["sequence"] = int64(2)
	if err := r.Client.Status().Update(context.Background(), current); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 1)
	updated := getRun(t, r)
	if obj(obj(updated["intent"])["inputs"])["vpc"] != "vpc-example" || updated["sequence"] != run["sequence"] {
		t.Fatal("reserved snapshot mutated")
	}
}
func TestInputRefsLegacyNotReserved(t *testing.T) {
	r, _, _ := setupInputRefConsumer(t, false)
	tick(t, r, 3)
	if len(getRun(t, r)) != 0 {
		t.Fatal("legacy profile reserved composition")
	}
	status := obj(getStack(t, r).Object["status"])
	conditions := arr(status["conditions"])
	if len(conditions) == 0 || obj(conditions[0])["reason"] != "InputRefsRequireControllerClaim" {
		t.Fatal("missing explicit managed profile reason")
	}
}
func TestDestroyKeepsPreviousEffectiveSnapshot(t *testing.T) {
	r, _, _ := setupInputRefConsumer(t, true)
	tick(t, r, 2)
	child := getStack(t, r)
	run := getRun(t, r)
	child.Object["status"] = M{"lastEffectiveIntent": copyMap(obj(run["intent"]))}
	obj(child.Object["spec"])["lifecycle"] = M{"destroy": true}
	destroy, err := Intent(child)
	if err != nil {
		t.Fatal(err)
	}
	if destroy["operation"] != "destroy" || obj(destroy["inputs"])["vpc"] != "vpc-example" {
		t.Fatal("destroy did not use previous snapshot")
	}
}

func TestProducerNoChangesPublishesPublicValuesAndLeavesFingerprint(t *testing.T) {
	r, _ := fixture(t)
	change(t, r, "outputs", []any{"vpc_id", "count"})
	tick(t, r, 4)
	identifyWorkflow(t, r, "output-workflow")
	workflowOutputs(t, r, "Succeeded", "", M{"outcome": "NoChanges", "outputValues": M{"version": "v1", "state": "Collected", "values": M{"vpc_id": "vpc-example", "count": int64(2)}}}, "")
	tick(t, r, 2)
	status := obj(getStack(t, r).Object["status"])
	if obj(status["outputs"])["vpc_id"] != "vpc-example" || obj(status["outputs"])["count"] != int64(2) || obj(status["outputPublication"])["state"] != "Fresh" {
		t.Fatal("public outputs not published from native result")
	}
	if status["outputEvidence"] != nil {
		t.Fatal("NoChanges changed legacy fingerprint")
	}
}

func changeProducerPublication(t *testing.T, r *Reconciler, source *unstructured.Unstructured) {
	current := stackObject()
	if err := r.Get(context.Background(), client.ObjectKeyFromObject(source), current); err != nil {
		t.Fatal(err)
	}
	status := obj(current.Object["status"])
	output := M{"vpc_id": "vpc-new-value"}
	status["outputs"] = output
	pub := obj(status["outputPublication"])
	pub["sequence"] = int64(2)
	pub["sha256"] = intentDigest(output)
	if err := r.Client.Status().Update(context.Background(), current); err != nil {
		t.Fatal(err)
	}
}
func setupManagedRefClaim(t *testing.T) (*Reconciler, *unstructured.Unstructured) {
	r, _, source := setupInputRefConsumer(t, true)
	tick(t, r, 3)
	identifyWorkflow(t, r, "consumer-native")
	workflowStatus(t, r, "Running", "Running", "", "plan")
	tick(t, r, 2)
	run := getRun(t, r)
	req, err := requestFor(run)
	if err != nil {
		t.Fatal(err)
	}
	if _, ok := readGrant(run); !ok {
		t.Fatal("managed grant not created")
	}
	claim := ex.Object("IaCStackClaim")
	claim.SetName("claim-" + req.Workflow)
	claim.SetNamespace(req.Intent.Namespace)
	claim.SetUID("fake-claim-uid")
	claimSpec := ex.RequestSpec(req, "consumer-native")
	claimSpec["grantID"], claimSpec["authorization"] = obj(run["grant"])["id"], "plan"
	claim.Object["spec"] = claimSpec
	if err := r.Create(context.Background(), claim); err != nil {
		t.Fatal(err)
	}
	return r, source
}
func TestInputRefChangedBeforeClaimDoesNotAccept(t *testing.T) {
	r, source := setupManagedRefClaim(t)
	changeProducerPublication(t, r, source)
	tick(t, r, 1)
	status := obj(getStack(t, r).Object["status"])
	run := obj(status["execution"])
	if status["claim"] != nil || !yes(run["cancelling"]) || obj(obj(run["intent"])["inputs"])["vpc"] != "vpc-example" {
		t.Fatal("changed reference accepted or changed frozen intent")
	}
}
func TestInputRefChangedAfterClaimPreservesAttempt(t *testing.T) {
	r, source := setupManagedRefClaim(t)
	tick(t, r, 1)
	before := obj(getStack(t, r).Object["status"])
	if !claimed(before, obj(before["execution"])) {
		t.Fatal("fixture claim unaccepted")
	}
	changeProducerPublication(t, r, source)
	tick(t, r, 1)
	after := obj(getStack(t, r).Object["status"])
	run := obj(after["execution"])
	if !claimed(after, run) || yes(run["cancelling"]) || obj(obj(run["intent"])["inputs"])["vpc"] != "vpc-example" {
		t.Fatal("claimed attempt was interrupted by source edit")
	}
}

func TestReferenceIdentityBeforeClaim(t *testing.T) {
	for _, field := range []string{"uid", "generation", "revision", "sequence", "workflowUID", "intentHash", "sha256", "state"} {
		t.Run(field, func(t *testing.T) {
			r, source := setupManagedRefClaim(t)
			live := stackObject()
			requireVariant(t, r.Get(t.Context(), client.ObjectKeyFromObject(source), live))
			pub := obj(obj(live.Object["status"])["outputPublication"])
			switch field {
			case "sequence", "generation":
				pub[field] = int64(2)
			case "sha256", "intentHash":
				pub[field] = strings.Repeat("b", 64)
			case "state":
				pub[field] = "Stale"
			default:
				pub[field] = "replaced"
			}
			requireVariant(t, r.Client.Status().Update(t.Context(), live))
			tick(t, r, 1)
			st := obj(getStack(t, r).Object["status"])
			x := obj(st["execution"])
			if st["claim"] != nil || !yes(x["cancelling"]) || x["authorization"] != nil || obj(obj(x["intent"])["inputs"])["vpc"] != "vpc-example" {
				t.Fatal("changed source granted or snapshot replaced")
			}
		})
	}
}
