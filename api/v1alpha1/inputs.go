package v1alpha1

import (
	"encoding/json"
	"errors"
	"math"
	"strings"
	"unicode"
	"unicode/utf8"
)

// Only JSON data from Kubernetes or a strict, integer-preserving decoder
// belongs here. No defaults, expression expansion or type inference.
const (
	MaxInputBytes    = 32 << 10
	MaxOverrideBytes = 8 << 10
	MaxSafeInteger   = 1<<53 - 1
)

var errInput = errors.New("invalid JSON input type, depth, count or size")

func ValidateInputs(inputs map[string]any) error       { return validateValues(inputs, false) }
func ValidateOverrides(overrides map[string]any) error { return validateValues(overrides, true) }

func validateValues(values map[string]any, override bool) error {
	if len(values) > 32 {
		return errInput
	}
	legacy := true
	total := 0
	for k, v := range values {
		if !utf8.ValidString(k) || !validValue(v, 1, override) {
			return errInput
		}
		if _, text := v.(string); !text {
			legacy = false
		}
		if override {
			total += len(k)
			if s, ok := v.(string); ok {
				total += len(s)
			} else {
				raw, err := json.Marshal(v)
				if err != nil {
					return errInput
				}
				total += len(raw)
			}
			if total > MaxOverrideBytes {
				return errInput
			}
		}
	}
	if !override {
		raw, err := json.Marshal(values)
		// Legacy strings can expand beyond 32 KiB on JSON escaping. Keep
		// the original 64 KiB request ceiling for those callers only.
		if err != nil || (len(raw) > MaxInputBytes && (!legacy || len(raw) > 64<<10)) {
			return errInput
		}
	}
	return nil
}

func validValue(v any, depth int, override bool) bool {
	if depth > 8 {
		return false
	}
	switch x := v.(type) {
	case bool:
		return true
	case int64:
		return x >= -MaxSafeInteger && x <= MaxSafeInteger
	case float64:
		return math.Abs(x) <= MaxSafeInteger && !(x == 0 && math.Signbit(x))
	case string:
		return utf8.ValidString(x) && utf8.RuneCountInString(x) <= 256 && (!override || !strings.ContainsFunc(x, unicode.IsControl))
	case []any:
		if x == nil {
			return false
		}
		for _, item := range x {
			if !validValue(item, depth+1, override) {
				return false
			}
		}
	case map[string]any:
		if x == nil {
			return false
		}
		for k, item := range x {
			if !utf8.ValidString(k) || (override && strings.ContainsFunc(k, unicode.IsControl)) || !validValue(item, depth+1, override) {
				return false
			}
		}
	default:
		return false
	}
	return true
}

// SameInputType compares JSON kinds, so integral and fractional JSON numbers
// are compatible, but a quoted number can never replace a number.
func SameInputType(a, b any) bool {
	switch a.(type) {
	case string:
		_, ok := b.(string)
		return ok
	case bool:
		_, ok := b.(bool)
		return ok
	case int64, float64:
		switch b.(type) {
		case int64, float64:
			return true
		}
	case []any:
		_, ok := b.([]any)
		return ok
	case map[string]any:
		_, ok := b.(map[string]any)
		return ok
	}
	return false
}
