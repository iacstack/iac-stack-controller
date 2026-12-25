package v1alpha1

import (
	"math"
	"strings"
	"testing"
)

func TestInputLimits(t *testing.T) {
	for _, v := range []any{true, false, int64(0), int64(MaxSafeInteger), int64(-MaxSafeInteger), 1.25, "007", []any{}, map[string]any{}, []any{true, "true"}} {
		if ValidateInputs(map[string]any{"x": v}) != nil {
			t.Fatal("rejected supported value")
		}
	}
	var deep any = false
	for range 8 {
		deep = []any{deep}
	}
	for _, v := range []any{nil, deep, []any{nil}, map[string]any{"nested": nil}, int64(MaxSafeInteger + 1), math.NaN(), math.Inf(1), strings.Repeat("a", 257), []byte("opaque")} {
		if ValidateInputs(map[string]any{"x": v}) == nil {
			t.Fatal("invalid value accepted")
		}
	}
	budget := map[string]any{}
	for range 32 {
		budget[strings.Repeat("x", len(budget)+1)] = strings.Repeat("a", 256)
	}
	if ValidateOverrides(budget) == nil || ValidateInputs(budget) != nil {
		t.Fatal("override byte limit")
	}
	budget["extra"] = false
	if ValidateInputs(budget) == nil {
		t.Fatal("key limit")
	}
	if ValidateOverrides(map[string]any{"x": []any{"bad\n"}}) == nil {
		t.Fatal("nested control character")
	}
}

func TestLegacyEscapedInputs(t *testing.T) {
	values := map[string]any{}
	for i := range 32 {
		values[string(rune('A'+i))] = strings.Repeat("<", 256)
	}
	if ValidateInputs(values) != nil {
		t.Fatal("previously valid string-only map rejected")
	}
	values["A"] = false
	if ValidateInputs(values) == nil {
		t.Fatal("typed map exceeded JSON byte budget")
	}
}
