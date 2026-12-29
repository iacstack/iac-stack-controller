package controller

import (
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"testing"
)

func TestRootAndPipelineEquivalence(t *testing.T) {
	_, o := fixture(t)
	s := obj(o.Object["spec"])
	s["workflowRef"] = M{"name": "demo"}
	obj(s["sourceRef"])["path"] = "."
	d, err := Intent(o)
	if err != nil {
		t.Fatal(err)
	}
	hash := ex.DefinitionDigest(o)
	s["pipelineRef"] = s["workflowRef"]
	if _, err := Intent(o); err == nil {
		t.Fatal("two references admitted")
	}
	delete(s, "workflowRef")
	delete(obj(s["sourceRef"]), "path")
	o.SetAPIVersion("iacstack.io/v1beta1")
	got, err := Intent(o)
	if err != nil || !equal(got, d) || ex.DefinitionDigest(o) != hash || stackReference(o) != "demo" || s["workflowRef"] != nil || obj(s["sourceRef"])["path"] != nil {
		t.Fatalf("canonicalization failed: %v", err)
	}
	o.SetGeneration(o.GetGeneration() + 1)
	changed, _ := Intent(o)
	if ex.AttemptIdentity(changed, 1) == ex.AttemptIdentity(d, 1) {
		t.Fatal("generation lost")
	}
	for _, bad := range []string{"", "/module", "sub/../module", "a//b", "sub/."} {
		obj(s["sourceRef"])["path"] = bad
		if _, err := Intent(o); err == nil {
			t.Fatal("accepted", bad)
		}
	}
}
func TestNativeFallbackIsScoped(t *testing.T) {
	r := Reconciler{StackNamespace: "allowed", Native: map[string]NativeProfile{"*": {StackNamespace: "*", Namespace: "argo"}}}
	if _, ok := r.nativeProfile("other"); ok {
		t.Fatal("outside watch")
	}
	if p, ok := r.nativeProfile("allowed"); !ok || p.Namespace != "argo" {
		t.Fatal(p)
	}
	r.Native["allowed"] = NativeProfile{StackNamespace: "allowed", Namespace: "dedicated"}
	if p, _ := r.nativeProfile("allowed"); p.Namespace != "dedicated" {
		t.Fatal("wrong profile")
	}
	r.WatchAllNamespaces = true
	if p, _ := r.nativeProfile("other"); p.Namespace != "argo" {
		t.Fatal(p)
	}
}
