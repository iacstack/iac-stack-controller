package execution

import (
	"bytes"
	"encoding/json"
	"fmt"
	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"strings"
	"testing"
)

func TestDecodeSelectedOutputValues(t *testing.T) {
	names := []string{"count", "enabled", "subnets"}
	receipt, err := DecodeSelectedOutputValues(names, []byte(`{"count":3,"enabled":false,"subnets":["subnet-a","subnet-b"]}`))
	if err != nil {
		t.Fatal(err)
	}
	if receipt.Values["count"] != int64(3) || receipt.Values["enabled"] != false {
		t.Fatal("JSON scalar types not preserved")
	}
	for _, raw := range []string{`{"count":3,"count":4,"enabled":false,"subnets":[]}`, `{"count":3,"enabled":false,"subnets":[],"extra":"value"}`, `{"count":3,"enabled":false}`, `null`} {
		if _, err := DecodeSelectedOutputValues(names, []byte(raw)); err == nil {
			t.Fatal("expected collection rejection")
		}
	}
}

func TestTerraformOutputSelectionOnlyDeclaredPublic(t *testing.T) {
	raw := []byte(`{"public":{"sensitive":false,"type":["list","number"],"value":[1,2]},"not_declared":{"sensitive":false,"type":"string","value":"hidden-example"},"private":{"sensitive":true,"type":"string","value":"synthetic-private"}}`)
	receipt, err := DecodeTerraformOutputSelection([]string{"public"}, raw)
	if err != nil || len(receipt.Values) != 1 || receipt.Values["public"].([]any)[0] != int64(1) {
		t.Fatal("selection incorrect")
	}
	for _, key := range []string{"private", "missing"} {
		if _, err := DecodeTerraformOutputSelection([]string{key}, raw); err == nil {
			t.Fatal("unavailable data accepted")
		}
	}
}

func TestPublicOutputByteLimits(t *testing.T) {
	for _, delta := range []int{-1, 0, 1} {
		var keys []string
		values := map[string]any{}
		for i := 0; i < 8; i++ {
			k := fmt.Sprintf("k%d", i)
			keys = append(keys, k)
			values[k] = strings.Repeat("a", 248)
		}
		values["k7"] = strings.Repeat("x", 247+delta)
		body, err := json.Marshal(values)
		if err != nil || len(body) != 2048+delta {
			t.Fatal("bad fixture", len(body))
		}
		out, err := DecodeSelectedOutputValues(keys, body)
		if (err != nil) != (delta > 0) || (out == nil) != (delta > 0) {
			t.Fatal(len(body), err)
		}
		if out != nil {
			back, _ := json.Marshal(out.Values)
			if !bytes.Equal(back, body) {
				t.Fatal("public collection changed")
			}
		}
		raw := `{"v":{"sensitive":false,"value":"α"}}`
		_, err = DecodeTerraformOutputSelection([]string{"v"}, []byte(raw+strings.Repeat(" ", 65536+delta-len(raw))))
		if (err != nil) != (delta > 0) {
			t.Fatal("raw stdin", delta, err)
		}
		var result map[string]any
		if DecodeOutput("{}"+strings.Repeat(" ", 4096+delta-2), &result) != (delta <= 0) {
			t.Fatal("wire", delta)
		}
		names := []string{}
		for i := 0; i < 32+delta; i++ {
			names = append(names, fmt.Sprintf("k%03d", i))
		}
		if (api.ValidateOutputNames(names) != nil) != (delta > 0) || (api.ValidateOutputNames([]string{strings.Repeat("a", 128+delta)}) != nil) != (delta > 0) {
			t.Fatal("key limits")
		}
		t.Log("map", len(body), "raw", 65536+delta, "result", 4096+delta, "keys", len(names), "name", 128+delta)
	}
	for _, bad := range []string{`{"v":{"sensitive":true,"value":"secret-canary"}}`, `{"v":{"value":false}}`, `{"v":{"sensitive":false,"value":null}}`} {
		if v, err := DecodeTerraformOutputSelection([]string{"v"}, []byte(bad)); v != nil || err == nil || strings.Contains(err.Error(), "secret-canary") {
			t.Fatal("unsafe collection")
		}
	}
	// Escape expansion in compact serialization counts, even when the raw input is short.
	values := map[string]any{"a": strings.Repeat("<", 200), "b": strings.Repeat("á", 200), "c": strings.Repeat("&", 200)}
	if api.ValidateOutputValues([]string{"a", "b", "c"}, values) == nil {
		t.Fatal("escaped byte limit")
	}
}
