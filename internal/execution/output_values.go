package execution

import (
	"encoding/json"
	"errors"
	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
)

type OutputValues struct {
	Version string         `json:"version"`
	Values  map[string]any `json:"values,omitempty"`
	State   string         `json:"state"`
}

const (
	OutputValuesCollected   = "Collected"
	OutputValuesUnavailable = "Unavailable"
)

func ValidateOutputValuesReceipt(names []string, receipt *OutputValues) error {
	if len(names) == 0 {
		if receipt != nil {
			return errors.New("unexpected output values collection")
		}
		return nil
	}
	if receipt == nil || receipt.Version != "v1" {
		return errors.New("missing or invalid output values collection")
	}
	switch receipt.State {
	case OutputValuesCollected:
		return api.ValidateOutputValues(names, receipt.Values)
	case OutputValuesUnavailable:
		if receipt.Values != nil {
			return errors.New("unavailable output collection contains values")
		}
		return nil
	default:
		return errors.New("invalid output values collection state")
	}
}
func DecodeSelectedOutputValues(names []string, raw []byte) (*OutputValues, error) {
	if len(raw) > api.MaxOutputValueBytes {
		return nil, errors.New("output values collection exceeds limit")
	}
	var values map[string]any
	if !decodeStrict(raw, &values) {
		return nil, errors.New("invalid output values JSON")
	}
	receipt := &OutputValues{Version: "v1", State: OutputValuesCollected, Values: values}
	if err := ValidateOutputValuesReceipt(names, receipt); err != nil {
		return nil, err
	}
	wire, err := json.Marshal(receipt)
	if err != nil || len(wire) > MaxOutputBytes {
		return nil, errors.New("output values receipt exceeds limit")
	}
	return receipt, nil
}

// DecodeTerraformOutputSelection accepts Terraform/OpenTofu output -json on
// stdin. Only declared entries are decoded as values. The input may contain
// sensitive values, so callers must not log, persist, or include raw input in
// diagnostics. An explicitly false sensitivity marker is required.
const MaxOutputCollectionInputBytes = 64 << 10

func DecodeTerraformOutputSelection(names []string, raw []byte) (*OutputValues, error) {
	if len(names) == 0 || len(raw) > MaxOutputCollectionInputBytes {
		return nil, errors.New("output collection unavailable")
	}
	if err := api.ValidateOutputNames(names); err != nil {
		return nil, err
	}
	var entries map[string]json.RawMessage
	if !decodeStrict(raw, &entries) || entries == nil {
		return nil, errors.New("output collection unavailable")
	}
	selected := map[string]json.RawMessage{}
	for _, name := range names {
		entry, ok := entries[name]
		if !ok {
			return nil, errors.New("output collection unavailable")
		}
		var field struct {
			Sensitive *bool           `json:"sensitive"`
			Type      json.RawMessage `json:"type"`
			Value     json.RawMessage `json:"value"`
		}
		if !decodeStrict(entry, &field) || field.Sensitive == nil || *field.Sensitive || field.Value == nil {
			return nil, errors.New("output collection unavailable")
		}
		selected[name] = field.Value
	}
	data, err := json.Marshal(selected)
	if err != nil {
		return nil, errors.New("output collection unavailable")
	}
	return DecodeSelectedOutputValues(names, data)
}

func validateInputReferenceEnvelope(intent Intent) error {
	if len(intent.InputRefs) == 0 {
		if len(intent.InputRefProvenance) != 0 {
			return errors.New("unexpected input reference provenance")
		}
		return nil
	}
	if len(intent.InputRefs) != len(intent.InputRefProvenance) {
		return errors.New("incomplete input reference snapshot")
	}
	literal := map[string]any{}
	for key, value := range intent.Inputs {
		if _, ref := intent.InputRefs[key]; !ref {
			literal[key] = value
		}
	}
	deps := []api.Dependency{}
	for key, ref := range intent.InputRefs {
		deps = append(deps, api.Dependency{Name: ref.Stack})
		if _, ok := intent.Inputs[key]; !ok {
			return errors.New("missing effective input")
		}
		provenance, ok := intent.InputRefProvenance[key].(map[string]any)
		if !ok || provenance["stack"] != ref.Stack || provenance["output"] != ref.Output {
			return errors.New("invalid input reference provenance")
		}
		uid, _ := provenance["uid"].(string)
		workflow, _ := provenance["workflowUID"].(string)
		hash, _ := provenance["intentHash"].(string)
		outputDigest, _ := provenance["sha256"].(string)
		gen, _ := provenance["generation"].(int64)
		sequence, _ := provenance["sequence"].(int64)
		_, revisionOK := provenance["revision"].(string)
		if !ValidOpaque(uid) || !ValidOpaque(workflow) || !digest.MatchString(hash) || !digest.MatchString(outputDigest) || gen <= 0 || sequence <= 0 || !revisionOK {
			return errors.New("invalid input reference provenance identity")
		}
	}
	return api.ValidateOutputReferences(intent.Stack, literal, nil, deps, intent.InputRefs)
}
