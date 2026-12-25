package v1alpha1

import (
	"encoding/json"
	"os"
	"testing"
)

func TestConsumerBundle(t *testing.T) {
	read := func(p string, v any) {
		t.Helper()
		data, e := os.ReadFile("../../tests/contract/conformance/v1/" + p)
		if e != nil {
			t.Fatal(e)
		}
		if e = json.Unmarshal(data, v); e != nil {
			t.Fatal(e)
		}
	}
	var manifest struct {
		Cases []struct{ Input, Expected, Proof, Operation string }
	}
	read("manifest.json", &manifest)
	for _, c := range manifest.Cases {
		if c.Proof != "offline" {
			continue
		}
		var x map[string]any
		var y struct {
			Observation bool
			Canonical   string
		}
		read(c.Input, &x)
		read(c.Expected, &y)
		err := ValidateInputs(x)
		if c.Operation == "overrides" {
			err = ValidateOverrides(x)
		}
		wire, _ := json.Marshal(x)
		if (err == nil) != y.Observation || err == nil && y.Canonical != string(wire) {
			t.Errorf("%s: unexpected classification or bytes", c.Input)
		}
	}
}
