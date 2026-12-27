package execution

import (
	"strings"
	"testing"
)

func TestExecutionDataExplicitLookup(t *testing.T) {
	called := map[string]bool{}
	lookup := func(name string) (string, bool) {
		called[name] = true
		return mapLookup(map[string]string{"MODE": "", "COUNT": "3", "UNDECLARED": "hidden"}, name)
	}
	values, err := CollectExecutionData([]string{"MODE", "COUNT", "ABSENT"}, lookup)
	if err != nil {
		t.Fatal(err)
	}
	if values["MODE"] != "" || values["COUNT"] != "3" || values["ABSENT"] != nil || called["UNDECLARED"] {
		t.Fatal("lookup did not preserve absent, empty and literal values")
	}
	if _, err := CollectExecutionData([]string{"MODE", "SECRET_TOKEN"}, lookup); err == nil {
		t.Fatal("obviously sensitive key should not be collected")
	}
}
func mapLookup(values map[string]string, key string) (string, bool) {
	v, ok := values[key]
	return v, ok
}

func TestExecutionDataTypedAndBudget(t *testing.T) {
	lookup := func(n string) (string, bool) {
		return mapLookup(map[string]string{"COUNT": "007", "FLAG": "false", "LIST": `["item",7,false]`}, n)
	}
	got, err := CollectTypedExecutionData([]string{"COUNT", "FLAG", "LIST"}, map[string]bool{"LIST": true}, lookup)
	if err != nil {
		t.Fatal(err)
	}
	if got["COUNT"] != "007" || got["FLAG"] != "false" || got["LIST"].([]any)[1] != int64(7) {
		t.Fatal("incorrect typed or literal values")
	}
	if _, err := CollectTypedExecutionData([]string{"COUNT"}, map[string]bool{"FLAG": true}, lookup); err == nil {
		t.Fatal("undeclared JSON mode accepted")
	}
	result := Result{Outcome: Verified, OutputValues: &OutputValues{Version: "v1", State: OutputValuesCollected, Values: map[string]any{"a": strings.Repeat("x", 1800)}}}
	if ExecutionDataFitsResult(result, map[string]any{"data": strings.Repeat("x", 2400)}) {
		t.Fatal("combined result should not fit")
	}
}
