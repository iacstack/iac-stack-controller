package controller

import (
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"testing"
)

func TestFilterIsOperational(t *testing.T) {
	o := StackObject()
	edge := M{"name": "network", "checkOnOutputChange": true}
	o.Object["spec"] = M{"dependsOn": []any{edge}}
	digest := execution.DefinitionDigest(o)
	edge["checkOutputKeys"] = []any{"database"}
	if _, err := specOf(o); err != nil || digest == "" || digest != execution.DefinitionDigest(o) {
		t.Fatal("filter affected execution identity", err)
	}
	obj(o.Object["spec"])["inputRefs"] = M{"id": M{"stack": "network", "output": "other"}}
	if _, err := specOf(o); err == nil {
		t.Fatal("incomplete filter accepted")
	}
}
