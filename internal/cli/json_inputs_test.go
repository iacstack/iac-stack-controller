package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"reflect"
	"strings"
	"testing"

	"github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	strictjson "sigs.k8s.io/json"
)

func TestRunJSONInputsAndImmutableReplay(t *testing.T) {
	const nested = `{"private":"PRIVATE","flags":[true,false,1.25,9007199254740991,-9007199254740991]}`
	args := []string{"run", "stack", "--name", "event-1", "-n", "team", "-o", "json", "--input", "literal=false",
		"--input-json", "enabled=false", "--input-json=count=1.0", "--input-json", "cfg=" + nested}
	f := &individualCLI{t: t, stack: individualStackJSON}
	out, err := f.run(args...)
	if err != nil || !strings.Contains(out, `"submission":"Created"`) || strings.Contains(out, "PRIVATE") {
		t.Fatalf("unexpected submission result: %v", err)
	}
	var body map[string]any
	if err := strictjson.UnmarshalCaseSensitivePreserveInts([]byte(f.input), &body); err != nil {
		t.Fatal(err)
	}
	spec := body["spec"].(map[string]any)
	values := spec["runtimeOverrides"].(map[string]any)
	want := map[string]any{"literal": "false", "enabled": false, "count": int64(1), "cfg": map[string]any{
		"private": "PRIVATE", "flags": []any{true, false, 1.25, int64(9007199254740991), int64(-9007199254740991)}}}
	if !reflect.DeepEqual(values, want) {
		t.Fatal("input lost type or precision")
	}
	f.createErr = errRunExists
	f.stored = individualRequestJSON("event-1", "team", spec, nil)
	args[len(args)-1] = `cfg={"flags":[true,false,1.25,9007199254740991,-9007199254740991],"private":"PRIVATE"}`
	if out, err = f.run(args...); err != nil || !strings.Contains(out, `"submission":"Existing"`) || strings.Contains(out, "PRIVATE") {
		t.Fatalf("equivalent request not recognized: %v", err)
	}
	for _, replace := range [][2]string{
		{`"enabled":false`, `"enabled":"false"`},
		{`"count":1`, `"count":"1"`},
		{`"private":"PRIVATE"`, `"private":"PRIVATE","private":"PRIVATE"`},
		{`"private":"PRIVATE"`, `"private":null`},
		{`1.25`, `1.26`},
		{`9007199254740991`, `9007199254740990`},
	} {
		f.stored = strings.Replace(individualRequestJSON("event-1", "team", spec, nil), replace[0], replace[1], 1)
		if out, err = f.run(args...); err == nil || !strings.Contains(err.Error(), "Conflict") || out != "" || strings.Contains(err.Error(), "PRIVATE") {
			t.Fatal("accepted different replay or disclosed a value")
		}
	}
}

func TestRunRejectsInvalidJSONBeforeKubectl(t *testing.T) {
	for _, input := range []string{
		"", "null", `{"private":null}`, `[false,null]`, `{"x":{"key":1,"key":2}}`,
		`{"x":1} {"y":2}`, "false true", "NaN", "-0.0", "1e999", "9007199254740992", "-9007199254740992",
		`{"a":"PRIVATE"`, `"PRIVATE\n"`, `"` + strings.Repeat("a", 257) + `"`,
		`"` + string([]byte{0xff}) + `"`, strings.Repeat("[", 10) + "1" + strings.Repeat("]", 10),
		"[" + strings.Repeat(`"`+strings.Repeat("x", 220)+`",`, 39) + "1]",
	} {
		f := &individualCLI{t: t, stack: individualStackJSON}
		out, err := f.run("run", "stack", "--name", "event-1", "--input-json", "opt="+input)
		if err == nil || strings.Contains(err.Error(), "PRIVATE") || out != "" || len(f.calls) != 0 {
			t.Fatal("invalid JSON disclosed or submitted")
		}
	}
	for _, flags := range [][]string{
		{"--input", "v=PRIVATE", "--input-json", "v=1"},
		{"--input-json", "v=false", "--input=v=PRIVATE"},
		{"--input-json=v=1", "--input-json", "v=2"},
	} {
		f := &individualCLI{t: t, stack: individualStackJSON}
		out, err := f.run(append([]string{"run", "stack", "--name", "event-1"}, flags...)...)
		if err == nil || strings.Contains(err.Error(), "PRIVATE") || out != "" || len(f.calls) != 0 {
			t.Fatal("duplicate override disclosed or submitted")
		}
	}
}

func TestJSONInputRunnerTransport(t *testing.T) {
	req := request()
	req.Intent.Inputs["typed"] = map[string]any{"threshold": 0.125, "items": []any{int64(9007199254740991), false, "false"}}
	raw, err := json.Marshal(req)
	if err != nil {
		t.Fatal(err)
	}
	for field, want := range map[string]string{"inputs.typed": `{"items":[9007199254740991,false,"false"],"threshold":0.125}`,
		"inputs.typed.threshold": "0.125", "inputs.environment": "uat", "": string(raw)} {
		args := []string{"intent", "read"}
		if field != "" {
			args = []string{"intent", "get", field}
		}
		var out, stderr bytes.Buffer
		code := Run(context.Background(), args, func(key string) string {
			if key == "INTENT" {
				return string(raw)
			}
			return ""
		}, &out, &stderr)
		if code != 0 || strings.TrimSpace(out.String()) != want || stderr.Len() != 0 {
			t.Fatalf("lost JSON value in runner for %s, exit %d", field, code)
		}
	}
}

func TestApprovalDigestAfterScheduleEditPreservesSpecPrecision(t *testing.T) {
	// A non-input extension outside IEEE-754 exact integer range must stay
	// covered by the definition hash. User inputs obey the stricter safe limit.
	spec := map[string]any{"future": int64(9007199254740993), "inputs": map[string]any{"cfg": []any{false, 1.5, int64(9007199254740991)}}}
	digest := execution.DefinitionDigest(&unstructured.Unstructured{Object: map[string]any{"spec": spec}})
	spec["reconciliation"] = map[string]any{"driftCheckInterval": "1h"}
	raw, _ := json.Marshal(spec)
	for _, changed := range []bool{false, true} {
		f := makeOperatorFixture(t)
		f.stack = strings.Replace(f.stack, `"generation":1`, `"generation":2`, 1)
		f.stack = strings.Replace(f.stack, `"status":`, `"spec":`+string(raw)+`,"status":`, 1)
		f.stack = strings.Replace(f.stack, `"intent":`, `"definitionDigest":"`+digest+`","intent":`, 1)
		if changed {
			f.stack = strings.Replace(f.stack, "9007199254740993", "9007199254740992", 1)
		}
		_, err := f.run("approve", "stack", "team", "--plan-id", strings.Repeat("f", 64))
		if (err != nil) != changed || (f.created == "") != changed {
			t.Fatalf("unexpected decision after edit changed=%v: %v", changed, err)
		}
	}
}

func TestRunOmittedOverridesDoNotReplayExplicitNull(t *testing.T) {
	f := &individualCLI{t: t, stack: individualStackJSON, createErr: errRunExists}
	f.stored = strings.Replace(individualRequestJSON("event-1", "team", nil, nil), `"runtimeOverrides":{"instance_id":"local-b"}`, `"runtimeOverrides":null`, 1)
	if out, err := f.run("run", "stack", "--name", "event-1"); err == nil || out != "" || !strings.Contains(err.Error(), "Conflict") {
		t.Fatal("explicit null was treated as an absent override map")
	}
}

func TestApprovalReadOnlyPeriodic(t *testing.T) {
	f := makeOperatorFixture(t)
	f.stack = strings.Replace(f.stack, `"status":`, `"spec":{"reconciliation":{"driftCheckMode":"ReadOnly"}},"status":`, 1)
	f.stack = strings.Replace(f.stack, `"intent":{"generation":1}`, `"origin":"DriftCheck","intent":{"operation":"apply","generation":1}`, 1)
	if _, err := f.run("approve", "stack", "team", "--plan-id", strings.Repeat("f", 64)); err == nil || f.created != "" {
		t.Fatal("unclaimed periodic gate offered after ReadOnly")
	}
}
