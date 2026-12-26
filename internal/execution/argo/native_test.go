package argo

import (
	"k8s.io/apimachinery/pkg/runtime"
	"testing"
)

func TestNativeDefaultsPreserveOnlyExactSemantics(t *testing.T) {
	template := M{"serviceAccountName": "runner", "templates": []any{M{"container": M{"image": "example", "args": []any{"plan"}}}, M{"steps": []any{[]any{M{"template": "plan"}}}}, M{"suspend": M{}}}, "volumeClaimTemplates": []any{M{"metadata": M{"name": "work"}}}}
	spec := runtime.DeepCopyJSON(template)
	task := obj(arr(spec["templates"])[0])
	for _, k := range []string{"metadata", "inputs", "outputs"} {
		task[k] = M{}
	}
	c := obj(task["container"])
	c["name"] = ""
	c["resources"] = M{}
	obj(arr(arr(obj(arr(spec["templates"])[1])["steps"])[0])[0])["arguments"] = M{}
	obj(arr(spec["volumeClaimTemplates"])[0])["status"] = M{}
	want := TemplateDigest(template)
	if TemplateDigest(spec) != want {
		t.Fatal("native defaults changed template identity")
	}
	for _, edit := range []func(M){
		func(m M) { m["serviceAccountName"] = "admin" },
		func(m M) { obj(obj(arr(m["templates"])[0])["container"])["image"] = "replacement" },
		func(m M) { obj(obj(arr(m["templates"])[0])["container"])["args"] = []any{"apply"} },
		func(m M) { delete(obj(arr(m["templates"])[2]), "suspend") },
		func(m M) { obj(arr(m["templates"])[0])["inputs"] = M{"parameters": []any{M{"name": "new"}}} },
	} {
		changed := runtime.DeepCopyJSON(spec)
		edit(changed)
		if TemplateDigest(changed) == want {
			t.Fatal("changed template accepted")
		}
	}
}
