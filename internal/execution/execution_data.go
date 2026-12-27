package execution

import (
	"encoding/json"
	"errors"
	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"regexp"
	"strings"
)

var environmentName = regexp.MustCompile(`^[A-Za-z_][A-Za-z0-9_]{0,127}$`)

// CollectExecutionData accepts an explicitly supplied environment lookup;
// it is never called by default or used to decide execution.
func CollectExecutionData(names []string, lookup func(string) (string, bool)) (map[string]any, error) {
	return CollectTypedExecutionData(names, nil, lookup)
}

// CollectTypedExecutionData takes a set of keys explicitly requested as JSON.
// All other keys preserve their exact environment string.
func CollectTypedExecutionData(names []string, jsonKeys map[string]bool, lookup func(string) (string, bool)) (map[string]any, error) {
	if lookup == nil {
		return nil, errors.New("invalid execution data lookup")
	}
	if err := ValidateExecutionDataNames(names); err != nil {
		return nil, err
	}
	seen := map[string]bool{}
	for _, name := range names {
		seen[name] = true
	}
	for key := range jsonKeys {
		if !seen[key] {
			return nil, errors.New("JSON mode for undeclared execution data")
		}
	}
	values := map[string]any{}
	for _, name := range names {
		if value, present := lookup(name); present {
			if jsonKeys[name] {
				var decoded any
				if !decodeStrict([]byte(value), &decoded) {
					return nil, errors.New("invalid typed execution data")
				}
				values[name] = decoded
			} else {
				values[name] = value
			}
		}
	}
	if err := api.ValidateOutputValues(presentExecutionDataNames(names, values), values); err != nil {
		return nil, errors.New("invalid or oversized execution data")
	}
	return values, nil
}
func presentExecutionDataNames(names []string, values map[string]any) []string {
	present := make([]string, 0, len(names))
	for _, name := range names {
		if _, ok := values[name]; ok {
			present = append(present, name)
		}
	}
	return present
}

// ExecutionDataFitsResult reports whether a proposed informational receipt
// would fit the existing result envelope together with its existing fields.
func ExecutionDataFitsResult(result Result, data map[string]any) bool {
	result.ExecutionData = &ExecutionDataReceipt{Version: "v1", State: OutputValuesCollected, Values: data}
	wire, err := json.Marshal(result)
	return err == nil && len(wire) <= MaxOutputBytes
}

func ValidateExecutionDataNames(names []string) error {
	if len(names) > 32 {
		return errors.New("invalid execution data declaration")
	}
	seen := map[string]bool{}
	// Validate complete allowlist before any retrieval.
	for _, name := range names {
		normalized := strings.ToLower(name)
		if !environmentName.MatchString(name) || seen[name] || strings.Contains(normalized, "password") ||
			strings.Contains(normalized, "secret") || strings.Contains(normalized, "token") ||
			strings.Contains(normalized, "credential") || strings.Contains(normalized, "access_key") || strings.Contains(normalized, "private_key") || strings.Contains(normalized, "api_key") {
			return errors.New("execution data name is not public metadata")
		}
		seen[name] = true
	}
	return nil
}

// ExecutionDataReceipt is separate from output composition and contains only
// informational, explicitly declared public data from one execution.
type ExecutionDataReceipt struct {
	Version string         `json:"version"`
	State   string         `json:"state"`
	Values  map[string]any `json:"values,omitempty"`
}

func ValidateExecutionDataReceipt(names []string, receipt *ExecutionDataReceipt) error {
	if len(names) == 0 || receipt == nil || receipt.Version != "v1" {
		return errors.New("no valid execution data receipt")
	}
	if err := ValidateExecutionDataNames(names); err != nil {
		return err
	}
	if receipt.State == OutputValuesUnavailable && receipt.Values == nil {
		return nil
	}
	if receipt.State != OutputValuesCollected {
		return errors.New("invalid execution data receipt state")
	}
	allowed := map[string]bool{}
	for _, name := range names {
		allowed[name] = true
	}
	for key := range receipt.Values {
		if !allowed[key] {
			return errors.New("undeclared execution data")
		}
	}
	values := receipt.Values
	if values == nil {
		values = map[string]any{}
	}
	return api.ValidateOutputValues(presentExecutionDataNames(names, values), values)
}
