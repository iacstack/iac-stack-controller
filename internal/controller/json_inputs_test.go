package controller

import (
	"testing"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
)

func TestJSONIntentIdentity(t *testing.T) {
	r, _ := fixture(t)
	change(t, r, "inputs", M{"data": M{"z": false, "n": int64(0)}, "list": []any{"007", true}})
	s := getStack(t, r)
	a, err := Intent(s)
	if err != nil {
		t.Fatal(err)
	}
	hash := ex.AttemptIdentity(a, 1)
	spec := obj(s.Object["spec"])
	inputs := obj(spec["inputs"])
	inputs["data"] = M{"n": int64(0), "z": false}
	b, _ := Intent(s)
	if ex.AttemptIdentity(b, 1) != hash {
		t.Fatal("map order changed identity")
	}
	tick(t, r, 4)
	frozen := getRun(t, r)
	if frozen["intentHash"] != hash.IntentHash || !sameDefinition(s, b, frozen) {
		t.Fatal("incorrect frozen identity")
	}
	for _, v := range []any{"0", false, []any{}, M{}} {
		obj(inputs["data"])["n"] = v
		b, err := Intent(s)
		if err != nil {
			t.Fatal(err)
		}
		if ex.AttemptIdentity(b, 1) == hash || sameDefinition(s, b, frozen) {
			t.Fatal("type change accepted as same intent")
		}
	}
	obj(inputs["data"])["n"] = int64(0)
	inputs["list"] = []any{true, "007"}
	b, _ = Intent(s)
	if ex.AttemptIdentity(b, 1) == hash {
		t.Fatal("list order not bound")
	}
	spec["inputs"] = nil
	if _, err := Intent(s); err == nil {
		t.Fatal("null input map accepted")
	}
}

func TestJSONOverridesRetrySnapshot(t *testing.T) {
	r, _ := fixture(t)
	base := M{"enabled": true, "count": int64(1), "cfg": M{"old": true}}
	replacement := M{"flags": []any{false, "007", 1.25}}
	change(t, r, "inputs", base)
	change(t, r, "allowedOverrides", M{"enabled": M{"enum": []any{false}}, "count": M{"enum": []any{int64(0)}}, "cfg": M{"enum": []any{replacement}}})
	change(t, r, "reconciliation", M{"mode": "OnDemand", "retryPolicy": M{"strategy": "Fixed", "interval": "1s", "maxRetries": int64(1)}})
	tick(t, r, 3)
	values := M{"enabled": false, "count": int64(0), "cfg": replacement}
	op := submitIndividual(t, r, "typed", values)
	s := getStack(t, r)
	original, err := Intent(s)
	if err != nil {
		t.Fatal(err)
	}
	for _, bad := range []M{{"cfg": M{"flags": []any{"false", "007", 1.25}}}, {"enabled": "false"}, {"count": false}, {"count": nil}, {"bad-key": true}} {
		o := op.DeepCopy()
		obj(o.Object["spec"])["runtimeOverrides"] = bad
		if _, _, why := effectiveRequest(s, o, original); why == "" {
			t.Fatal("override bypass")
		}
	}
	ghost := s.DeepCopy()
	obj(obj(ghost.Object["spec"])["allowedOverrides"])["other"] = M{"enum": []any{true}}
	if _, err := Intent(ghost); err == nil {
		t.Fatal("undeclared override")
	}
	effective, _, why := effectiveRequest(s, op, original)
	if why != "" || !equal(effective["inputs"], values) {
		t.Fatal("replacement failed", why)
	}
	obj(obj(effective["inputs"])["cfg"])["other"] = true
	if !equal(obj(op.Object["spec"])["runtimeOverrides"], values) || !equal(original["inputs"], base) {
		t.Fatal("aliased snapshot")
	}
	tick(t, r, 4)
	identifyWorkflow(t, r, "typed-uid")
	first := copyMap(getRun(t, r))
	if !equal(obj(first["intent"])["inputs"], values) || !equal(obj(first["baseIntent"])["inputs"], base) {
		t.Fatal("wrong frozen values")
	}
	workflowStatus(t, r, "Failed", "", "", "")
	tick(t, r, 3)
	r.Now = func() time.Time { return fixed.Add(3 * time.Second) }
	tick(t, r, 4)
	next := getRun(t, r)
	if next["trigger"] != "Retry" || next["intentHash"] != first["intentHash"] || !equal(next["intent"], first["intent"]) || next["workflow"] == first["workflow"] {
		t.Fatal("retry lost identity")
	}
}
