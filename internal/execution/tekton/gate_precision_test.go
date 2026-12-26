package tekton

import (
	"testing"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/runtime"
)

func TestGateIntentPreservesGenerationAndTypedInputs(t *testing.T) {
	// Metadata generations are int64, independent of the safe input range.
	i := ex.Intent{Generation: 9007199254740993, Inputs: M{"cfg": []any{int64(9007199254740991), false, 0.125, "false"}}}
	frozen, err := runtime.DefaultUnstructuredConverter.ToUnstructured(&i)
	if err != nil {
		t.Fatal(err)
	}
	if !matchesGateIntent(i, frozen) {
		t.Fatal("exact frozen intent rejected")
	}
	frozen["generation"] = int64(9007199254740992)
	if matchesGateIntent(i, frozen) {
		t.Fatal("generation rounded during gate verification")
	}
	frozen["generation"] = i.Generation
	frozen["inputs"] = M{"cfg": []any{int64(9007199254740991), "false", 0.125, "false"}}
	if matchesGateIntent(i, frozen) {
		t.Fatal("changed input type accepted")
	}
}
