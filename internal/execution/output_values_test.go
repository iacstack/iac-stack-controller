package execution

import "testing"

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
