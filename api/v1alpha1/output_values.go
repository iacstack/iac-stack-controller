package v1alpha1

import (
	"encoding/json"
	"errors"
	"k8s.io/apimachinery/pkg/util/validation"
	"regexp"
)

type OutputReference struct {
	Stack  string `json:"stack"`
	Output string `json:"output"`
}

const MaxOutputValueBytes = 2048

var outputName = regexp.MustCompile(`^[A-Za-z_][A-Za-z0-9_-]{0,127}$`)

func ValidateOutputNames(names []string) error {
	if len(names) > 32 {
		return errors.New("too many declared outputs")
	}
	seen := map[string]bool{}
	for _, name := range names {
		if !outputName.MatchString(name) || seen[name] {
			return errors.New("invalid or duplicate output name")
		}
		seen[name] = true
	}
	return nil
}
func ValidateOutputReferences(stack string, inputs map[string]any, overrides map[string]OverrideRule, dependencies []Dependency, refs map[string]OutputReference) error {
	if len(inputs)+len(refs) > 32 {
		return errors.New("too many effective inputs")
	}
	allowed := map[string]bool{}
	for _, dependency := range dependencies {
		allowed[dependency.Name] = true
	}
	for key, ref := range refs {
		if !outputName.MatchString(key) || !outputName.MatchString(ref.Output) || len(validation.IsDNS1123Subdomain(ref.Stack)) != 0 || ref.Stack == stack || !allowed[ref.Stack] {
			return errors.New("invalid output reference")
		}
		if _, ok := inputs[key]; ok {
			return errors.New("referenced input conflicts with literal input")
		}
		if _, ok := overrides[key]; ok {
			return errors.New("referenced input conflicts with override")
		}
	}
	return nil
}
func ValidateOutputValues(names []string, values map[string]any) error {
	if err := ValidateOutputNames(names); err != nil {
		return err
	}
	if values == nil || len(names) != len(values) {
		return errors.New("incomplete declared output collection")
	}
	for _, name := range names {
		if _, ok := values[name]; !ok {
			return errors.New("incomplete declared output collection")
		}
	}
	if err := ValidateInputs(values); err != nil {
		return errors.New("invalid declared output collection")
	}
	raw, err := json.Marshal(values)
	if err != nil || len(raw) > MaxOutputValueBytes {
		return errors.New("declared output collection exceeds limit")
	}
	return nil
}
