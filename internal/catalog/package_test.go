package catalog

import "testing"

func TestCatalogStrict(t *testing.T) {
	for _, bad := range []string{"{a: null}", "a: 1\na: 2", "a: &a [1]\nb: *a", "a: !!str 2", "a: true\n---\nb: false", "{a: .inf}"} {
		var out Object
		if Strict([]byte(bad), &out) == nil {
			t.Fatal("accepted", bad)
		}
	}
	var p Package
	if Strict([]byte("version: 1.0.0\nrepository: private"), &p) == nil {
		t.Fatal("unknown field")
	}
	var rules Rules
	if err := Strict([]byte(`active: {type: boolean, default: true}
count: {type: integer, minimum: 0, default: 1}
group: {type: object, properties: {name: {type: string, required: true, pattern: '^[a-z]+$'}}}
list: {type: array, items: {type: string, maxLength: 2}}`), &rules); err != nil {
		t.Fatal(err)
	}
	for _, args := range []Object{{"extra": true}, {"count": false}, {"count": int64(-1)}, {"group": Object{}}, {"list": []any{"long"}}, {"active": nil}, {"group": Object{"name": "A"}}} {
		if _, e := rules.Resolve(args); e == nil {
			t.Fatal("invalid accepted", args)
		}
	}
	out, e := rules.Resolve(Object{"active": false, "count": int64(0)})
	if e != nil || out["active"] != false || out["count"] != int64(0) {
		t.Fatal(out, e)
	}
}
