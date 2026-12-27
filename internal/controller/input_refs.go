package controller

import (
	"errors"
	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
)

var errOutputUnavailable = errors.New("referenced output unavailable")
var errOutputMismatch = errors.New("frozen output reference changed")

// resolvePublicInputs has no side effects. The caller owns graph validation,
// scheduling, lifecycle selection and atomic persistence of the snapshot.
func resolvePublicInputs(o *unstructured.Unstructured, spec api.StackSpec, refs map[string]api.OutputReference, all []unstructured.Unstructured) (M, M, error) {
	if err := api.ValidateOutputReferences(o.GetName(), spec.Inputs, spec.AllowedOverrides, spec.DependsOn, refs); err != nil {
		return nil, nil, err
	}
	inputs := copyMap(spec.Inputs)
	if inputs == nil {
		inputs = M{}
	}
	provenance := M{}
	sources := map[string]*unstructured.Unstructured{}
	for i := range all {
		source := &all[i]
		if source.GetNamespace() == o.GetNamespace() {
			sources[source.GetName()] = source
		}
	}
	for key, ref := range refs {
		source := sources[ref.Stack]
		if source == nil || !source.GetDeletionTimestamp().IsZero() || !conditionTrue(source, "Ready") {
			return nil, nil, errOutputUnavailable
		}
		sourceSpec, err := specOf(source)
		if err != nil || sourceSpec.Suspend {
			return nil, nil, errOutputUnavailable
		}
		status := obj(source.Object["status"])
		publication, output := obj(status["outputPublication"]), obj(status["outputs"])
		if publication["state"] != "Fresh" || publication["uid"] != string(source.GetUID()) ||
			!currentOutputDefinition(source, publication) ||
			publication["sha256"] != intentDigest(output) || api.ValidateOutputValues(sourceSpec.Outputs, output) != nil {
			return nil, nil, errOutputUnavailable
		}
		value, present := output[ref.Output]
		if !present {
			return nil, nil, errOutputUnavailable
		}
		inputs[key] = copyMap(M{"value": value})["value"]
		provenance[key] = M{"stack": ref.Stack, "output": ref.Output, "uid": publication["uid"], "generation": publication["generation"], "revision": publication["revision"], "sequence": publication["sequence"], "workflowUID": publication["workflowUID"], "intentHash": publication["intentHash"], "sha256": publication["sha256"]}
	}
	if err := api.ValidateInputs(inputs); err != nil {
		return nil, nil, err
	}
	return inputs, provenance, nil
}

// Output changes are not a scheduling event. This comparison is only for a
// caller already validating an unclaimed, frozen attempt.
func validateFrozenPublicInputs(o *unstructured.Unstructured, spec api.StackSpec, refs map[string]api.OutputReference, all []unstructured.Unstructured, inputs, provenance M) error {
	current, from, err := resolvePublicInputs(o, spec, refs, all)
	if err != nil {
		return err
	}
	if !equal(current, inputs) || !equal(from, provenance) {
		return errOutputMismatch
	}
	return nil
}

func declaredInputIntent(intent M) M {
	if len(obj(intent["inputRefs"])) == 0 {
		return copyMap(intent)
	}
	declared := copyMap(intent)
	inputs := obj(declared["inputs"])
	for key := range obj(declared["inputRefs"]) {
		delete(inputs, key)
	}
	delete(declared, "inputRefProvenance")
	return declared
}

func restoreDestroyInputs(o *unstructured.Unstructured, declared M) (M, error) {
	refs := obj(declared["inputRefs"])
	status := obj(o.Object["status"])
	previous := obj(status["lastEffectiveIntent"])
	if len(refs) == 0 && len(previous) == 0 {
		return declared, nil
	}
	// Confirmation clears the applied snapshot. Only the same completed
	// destroy can still be observed, including during finalizer removal.
	// Never resolve current producer values or reuse this receipt for a new target.
	if len(previous) == 0 {
		run := obj(status["execution"])
		if run["runRequest"] == nil && run["result"] == "Destroyed" && run["reason"] == "Verified" && confirmed(run) &&
			yes(obj(run["integration"])["controllerClaim"]) && claimed(status, run) &&
			sameDefinition(o, declared, run) {
			if _, err := reservationRequest(o, run); err == nil {
				previous = obj(run["intent"])
			}
		}
	}
	// A destroy must retain the last successful effective values and must
	// never silently switch the declaration or literal target inputs.
	if len(previous) == 0 || !equal(declared["sourceRef"], previous["sourceRef"]) ||
		!equal(refs, obj(previous["inputRefs"])) ||
		!equal(declared["inputs"], declaredInputIntent(previous)["inputs"]) {
		return nil, errors.New("restore matching applied input reference declaration before destroy")
	}
	effective := copyMap(declared)
	effective["inputs"] = copyMap(obj(previous["inputs"]))
	effective["inputRefProvenance"] = copyMap(obj(previous["inputRefProvenance"]))
	return effective, nil
}
func materializeInputIntent(o *unstructured.Unstructured, spec api.StackSpec, declared M, all []unstructured.Unstructured) (M, error) {
	if len(spec.InputRefs) == 0 || declared["operation"] != "apply" {
		return declared, nil
	}
	inputs, provenance, err := resolvePublicInputs(o, spec, spec.InputRefs, all)
	if err != nil {
		return nil, err
	}
	effective := copyMap(declared)
	effective["inputs"], effective["inputRefProvenance"] = inputs, provenance
	return effective, nil
}
func frozenReferenceInputsMatch(frozen, effective M) bool {
	if !equal(frozen["inputRefProvenance"], effective["inputRefProvenance"]) {
		return false
	}
	for key := range obj(frozen["inputRefs"]) {
		if !equal(obj(frozen["inputs"])[key], obj(effective["inputs"])[key]) {
			return false
		}
	}
	return true
}

// Collection allowlist changes are not a reason to dispatch a new apply.
func comparableDefinitionIntent(intent M) M {
	comparable := declaredInputIntent(intent)
	delete(comparable, "executionData")
	return comparable
}
func effectiveDefinitionEqual(a, b M) bool {
	a, b = copyMap(a), copyMap(b)
	delete(a, "executionData")
	delete(b, "executionData")
	return equal(a, b)
}
