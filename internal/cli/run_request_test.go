package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
)

const individualStackJSON = `{"apiVersion":"iacstack.io/v1beta1","kind":"IaCStack","metadata":{"name":"stack","namespace":"team","uid":"stack-uid","generation":3,"annotations":{"iacstack.io/revision":"rev-3","private":"PRIVATE"}},"spec":{"inputs":{"base":"PRIVATE"}},"status":{"claim":{"authorization":"PRIVATE"}}}`

func individualRequestJSON(name, namespace string, spec map[string]any, status map[string]any) string {
	if spec == nil {
		spec = map[string]any{"stackRef": map[string]any{"name": "stack", "uid": "stack-uid", "generation": 3, "revisionAnnotation": "rev-3"}, "runtimeOverrides": map[string]any{"instance_id": "local-b"}}
	}
	data, _ := json.Marshal(map[string]any{"apiVersion": "iacstack.io/v1beta1", "kind": "IaCStackRunRequest",
		"metadata": map[string]any{"name": name, "namespace": namespace, "uid": "request-uid", "generation": 1, "annotations": map[string]any{"actor": "PRIVATE"}}, "spec": spec, "status": status})
	return string(data)
}

type individualCLI struct {
	t                   *testing.T
	stack, stored, list string
	createErr, getErr   error
	calls               []string
	input               string
}

func (f *individualCLI) kube(_ context.Context, in io.Reader, out io.Writer, args ...string) error {
	call := strings.Join(args, " ")
	f.calls = append(f.calls, call)
	reply := ""
	switch call {
	case "config view --minify -o jsonpath={.contexts[0].context.namespace}":
		reply = "team"
	case "-n team get iacstacks.iacstack.io stack -o json":
		reply = f.stack
	case "-n team create --validate=strict -f - -o json":
		body, err := io.ReadAll(in)
		if err != nil {
			f.t.Fatal(err)
		}
		f.input = string(body)
		if f.createErr != nil {
			return f.createErr
		}
		var data map[string]any
		if json.Unmarshal(body, &data) != nil || data["apiVersion"] != "iacstack.io/v1beta1" {
			f.t.Fatal("invalid submitted JSON")
		}
		metadata := data["metadata"].(map[string]any)
		metadata["uid"], metadata["generation"] = "request-uid", float64(1)
		b, _ := json.Marshal(data)
		reply = string(b)
	case "-n team get iacstackrunrequests.iacstack.io event-1 -o json":
		if f.getErr != nil {
			return f.getErr
		}
		reply = f.stored
	case "-n team get iacstackrunrequests.iacstack.io -o json", "get iacstackrunrequests.iacstack.io --all-namespaces -o json":
		reply = f.list
	default:
		f.t.Fatalf("unexpected kubectl call: %s", call)
	}
	if in != nil && !strings.Contains(call, "create") {
		f.t.Fatal("unexpected request payload")
	}
	_, err := io.WriteString(out, reply)
	return err
}

func (f *individualCLI) run(args ...string) (string, error) {
	opt, err := parseRunRequestOptions(args)
	if err != nil {
		return "", err
	}
	var out bytes.Buffer
	err = runIndividualRequestCLI(context.Background(), opt, f.kube, &out)
	return out.String(), err
}

func TestIndividualRunSubmissionPinsIdentityAndDoesNotPrintInputs(t *testing.T) {
	f := &individualCLI{t: t, stack: individualStackJSON}
	input := "literal=$(do-not-execute);PRIVATE"
	out, err := f.run("run", "stack", "--name", "event-1", "-n", "team", "--input", "instance_id="+input, "-o", "json")
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(f.calls, []string{"-n team get iacstacks.iacstack.io stack -o json", "-n team create --validate=strict -f - -o json"}) {
		t.Fatal(f.calls)
	}
	var body struct {
		Spec struct {
			StackRef struct {
				Name, UID, RevisionAnnotation string
				Generation                    int64
			}
			RuntimeOverrides map[string]string
		}
		Metadata map[string]string
	}
	if json.Unmarshal([]byte(f.input), &body) != nil || body.Spec.StackRef.Name != "stack" || body.Spec.StackRef.UID != "stack-uid" || body.Spec.StackRef.Generation != 3 || body.Spec.StackRef.RevisionAnnotation != "rev-3" || body.Spec.RuntimeOverrides["instance_id"] != input {
		t.Fatal("identity or literal input lost")
	}
	if len(body.Metadata) != 2 {
		t.Fatal("client claims actor or adds identity annotations")
	}
	var v individualRequestView
	if json.Unmarshal([]byte(out), &v) != nil || v.Phase != "Pending" || v.ControllerObserved || v.Submission != "Created" || v.UID != "request-uid" {
		t.Fatal(out)
	}
	if strings.Contains(out, "PRIVATE") || strings.Contains(out, "runtimeOverrides") || strings.Contains(out, "authorization") {
		t.Fatal("sensitive payload printed")
	}
}

func TestIndividualRunIdempotencyAndAmbiguousSubmission(t *testing.T) {
	for _, failure := range []error{errRunExists, errRunConflict, errors.New("PRIVATE timeout")} {
		f := &individualCLI{t: t, stack: individualStackJSON, stored: individualRequestJSON("event-1", "team", nil, nil), createErr: failure}
		out, err := f.run("run", "stack", "--name=event-1", "--input=instance_id=local-b", "-o=json")
		if err != nil || !strings.Contains(out, `"submission":"Existing"`) {
			t.Fatalf("%v: %s %v", failure, out, err)
		}
		if len(f.calls) != 4 || f.calls[3] != "-n team get iacstackrunrequests.iacstack.io event-1 -o json" {
			t.Fatal(f.calls)
		}
	}
	for _, replacement := range [][2]string{
		{`"generation":3`, `"generation":4`}, {`"stack-uid"`, `"other-uid"`},
		{`"revisionAnnotation":"rev-3"`, `"revisionAnnotation":"rev-4"`},
		{`"local-b"`, `"local-c"`}, {`"runtimeOverrides":{`, `"unknownField":true,"runtimeOverrides":{`},
	} {
		f := &individualCLI{t: t, stack: individualStackJSON, stored: strings.Replace(individualRequestJSON("event-1", "team", nil, nil), replacement[0], replacement[1], 1), createErr: errRunExists}
		out, err := f.run("run", "stack", "-n", "team", "--name", "event-1", "--input", "instance_id=local-b")
		if err == nil || !strings.Contains(err.Error(), "Conflict") || out != "" || len(f.calls) != 3 {
			t.Fatalf("divergent request accepted or mutated: %s %v %v", out, err, f.calls)
		}
		for _, call := range f.calls {
			if strings.Contains(call, "patch") || strings.Contains(call, "replace") {
				t.Fatal("mutated an immutable request")
			}
		}
	}
	for _, failure := range []error{errRunForbidden, errRunNotFound, errRunInvalid} {
		f := &individualCLI{t: t, stack: individualStackJSON, createErr: failure}
		_, err := f.run("run", "stack", "-n", "team", "--name", "event-1")
		if err == nil || !strings.Contains(err.Error(), failure.Error()) || len(f.calls) != 2 {
			t.Fatal(err, f.calls)
		}
	}
	for _, failure := range []error{errRunForbidden, errRunNotFound} {
		f := &individualCLI{t: t, stack: individualStackJSON, createErr: errRunOperational, getErr: failure}
		_, err := f.run("run", "stack", "-n", "team", "--name", "event-1")
		if err == nil || !strings.Contains(err.Error(), failure.Error()) {
			t.Fatal(err)
		}
	}
}

func TestIndividualRunEmptyOverridesAndPreconditionFailures(t *testing.T) {
	f := &individualCLI{t: t, stack: strings.Replace(individualStackJSON, `"iacstack.io/revision":"rev-3",`, "", 1), stored: individualRequestJSON("event-1", "team", map[string]any{"stackRef": map[string]any{"name": "stack", "uid": "stack-uid", "generation": 3, "revisionAnnotation": ""}, "runtimeOverrides": map[string]any{}}, nil), createErr: errRunExists}
	if _, err := f.run("run", "stack", "-n", "team", "--name", "event-1"); err != nil {
		t.Fatal(err)
	}
	for _, stack := range []string{
		strings.Replace(individualStackJSON, `"uid":"stack-uid"`, `"uid":""`, 1),
		strings.Replace(individualStackJSON, `"generation":3`, `"generation":0`, 1),
		strings.Replace(individualStackJSON, `"namespace":"team"`, `"namespace":"other"`, 1),
		strings.Replace(individualStackJSON, `"generation":3`, `"generation":3,"deletionTimestamp":"2026-01-01T00:00:00Z"`, 1),
	} {
		f := &individualCLI{t: t, stack: stack}
		if _, err := f.run("run", "stack", "-n", "team", "--name", "event-1"); err == nil || len(f.calls) != 1 {
			t.Fatal("invalid target created a request", err, f.calls)
		}
	}
}

func TestIndividualRequestOptions(t *testing.T) {
	for _, args := range [][]string{
		{"run", "stack"}, {"run", "stack", "--name", "req", "--input", "key=x", "--input", "key=y"},
		{"run", "stack", "--name", "req", "--input", "bad-key=x"}, {"run", "stack", "--name", "req", "--input", "key=" + strings.Repeat("a", 257)},
		{"run", "stack", "--name", "req", "--input", "key=x\n"}, {"run", "stack", "--name", "req", "--as", "admin"},
		{"run", "stack", "--name", "req", "--namespace", "a", "-n", "b"}, {"run", "stack", "--name", "../req"},
		{"requests", "-A", "-n", "team"}, {"requests", "--phase", "Succeeded", "--input", "key=x"},
		{"requests", "--phase", "Unexpected"}, {"request", "event-1", "-A"}, {"request", "event-1", "--name", "other"},
	} {
		if _, err := parseRunRequestOptions(args); err == nil {
			t.Fatal("invalid args accepted", args)
		}
	}
	args := []string{"run", "stack", "--name", "req"}
	for i := 0; i < 33; i++ {
		args = append(args, "--input", "k"+strings.Repeat("a", i)+"=x")
	}
	if _, err := parseRunRequestOptions(args); err == nil {
		t.Fatal("excessive count accepted")
	}
	args = []string{"run", "stack", "--name", "req"}
	for i := 0; i < 11; i++ {
		args = append(args, "--input", "k"+strings.Repeat("a", i)+"="+strings.Repeat("界", 256))
	}
	if _, err := parseRunRequestOptions(args); err == nil {
		t.Fatal("UTF8 byte budget not enforced")
	}
	if _, err := parseRunRequestOptions([]string{"run", "stack", "--name", "req", "--input", "key="}); err != nil {
		t.Fatal("empty string is valid constrained data", err)
	}
}

func TestIndividualRequestReadOnlyViews(t *testing.T) {
	status := map[string]any{"observedGeneration": 1, "phase": "Succeeded", "reason": "Verified", "message": "PRIVATE",
		"sequence": 2, "attempt": 0, "workflow": map[string]any{"namespace": "argo", "name": "work", "uid": "wf-uid"},
		"baseIntentHash": strings.Repeat("a", 64), "overridesHash": strings.Repeat("b", 64), "intentHash": strings.Repeat("c", 64),
		"finishedAt": "2026-01-01T00:00:00Z", "actor": "PRIVATE"}
	one := individualRequestJSON("event-1", "team", nil, status)
	other := individualRequestJSON("event-2", "other", nil, nil)
	f := &individualCLI{t: t, stored: one, list: `{"items":[` + other + `,` + one + `]}`}
	out, err := f.run("request", "event-1", "-n", "team", "-o", "json")
	if err != nil {
		t.Fatal(err)
	}
	var got individualRequestView
	if json.Unmarshal([]byte(out), &got) != nil || got.Phase != "Succeeded" || !got.ControllerObserved || got.Workflow.UID != "wf-uid" || got.Attempt == nil || *got.Attempt != 0 {
		t.Fatal(out)
	}
	for _, private := range []string{"PRIVATE", "runtimeOverrides", "revisionAnnotation", "message", "actor"} {
		if strings.Contains(out, private) {
			t.Fatal("unsafe view", private)
		}
	}
	out, err = f.run("requests", "-A", "--stack", "stack", "--phase", "Succeeded", "-o", "json")
	var list []individualRequestView
	if err != nil || json.Unmarshal([]byte(out), &list) != nil || len(list) != 1 || list[0].Name != "event-1" {
		t.Fatal(out, err)
	}
	if !reflect.DeepEqual(f.calls, []string{"-n team get iacstackrunrequests.iacstack.io event-1 -o json", "get iacstackrunrequests.iacstack.io --all-namespaces -o json"}) {
		t.Fatal(f.calls)
	}
	f.list = `{"items":[]}`
	if out, err = f.run("requests", "-n", "team", "-o", "json"); err != nil || out != "[]\n" {
		t.Fatal(out, err)
	}
	f.stored = strings.Replace(one, `"observedGeneration":1`, `"observedGeneration":0`, 1)
	if out, err = f.run("request", "event-1", "-n", "team", "-o", "json"); err != nil || !strings.Contains(out, `"phase":"Unknown"`) || strings.Contains(out, `"intentHash"`) {
		t.Fatal(out, err)
	}
	f.stored = strings.Replace(one, `"namespace":"team"`, `"namespace":"other"`, 1)
	if _, err = f.run("request", "event-1", "-n", "team"); err == nil {
		t.Fatal("cross namespace response accepted")
	}
	for _, failure := range []error{errRunForbidden, errRunNotFound} {
		f.getErr = failure
		if _, err = f.run("request", "event-1", "-n", "team"); err == nil || !strings.Contains(err.Error(), failure.Error()) {
			t.Fatal(err)
		}
	}
}

func TestIndividualRequestCommandExitCategoriesAndDiagnostics(t *testing.T) {
	directory := t.TempDir()
	stub := `#!/bin/sh
case "$4" in
 iacstackrunrequests.iacstack.io)
   case "$CATEGORY" in
     Found) printf '%s' "$REQUEST" ;;
     *) printf 'Error from server (%s): PRIVATE-input-payload\n' "$CATEGORY" >&2; exit 1 ;;
   esac ;;
 *) exit 1 ;;
esac
`
	if err := os.WriteFile(filepath.Join(directory, "kubectl"), []byte(stub), 0700); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PATH", directory)
	t.Setenv("REQUEST", individualRequestJSON("event-1", "team", nil, nil))
	for _, category := range []string{"Forbidden", "NotFound", "AlreadyExists", "Conflict", "Invalid", "Other", "Found"} {
		t.Setenv("CATEGORY", category)
		var out, diagnostic bytes.Buffer
		code := Run(t.Context(), []string{"kubectl", "request", "event-1", "-n", "team", "-o", "json"}, os.Getenv, &out, &diagnostic)
		want := exitOperational
		if category == "Found" {
			want = 0
		}
		if code != want || strings.Contains(out.String()+diagnostic.String(), "PRIVATE") {
			t.Fatal(category, code, out.String(), diagnostic.String())
		}
		if (category == "Forbidden" || category == "NotFound") && !strings.Contains(diagnostic.String(), category) {
			t.Fatal("lost API category", diagnostic.String())
		}
	}
	t.Setenv("CATEGORY", "Found")
	if code := Run(t.Context(), []string{"kubectl", "request", "event-1", "-n", "team", "-o", "json"}, os.Getenv, statusWriteFailure{}, io.Discard); code != exitOperational {
		t.Fatal("write failure lost operational exit category", code)
	}
	if code := Run(t.Context(), []string{"kubectl", "run", "stack"}, os.Getenv, io.Discard, io.Discard); code != exitInvalid {
		t.Fatal(code)
	}
	if code := Run(t.Context(), []string{"kubectl", "requests", "--help"}, os.Getenv, io.Discard, io.Discard); code != 0 {
		t.Fatal(code)
	}
}

func TestStatusIndividualRequestBindingIsOptionalAndExact(t *testing.T) {
	binding := `{"name":"event-1","uid":"request-uid","baseIntentHash":"` + strings.Repeat("a", 64) + `","overridesHash":"` + strings.Repeat("b", 64) + `"}`
	source := strings.Replace(statusStack, `"intent":{"uid":"stack-uid"}`, `"runRequest":`+binding+`,"intent":{"uid":"stack-uid","runRequest":`+binding+`}`, 1)
	read := statusRead{statusSlot, source, nil}
	out := queryStatus(t, "json", read, read)
	if !strings.Contains(out, `"runRequest":{"name":"event-1","namespace":"team","uid":"request-uid"`) {
		t.Fatal(out)
	}
	mismatch := statusRead{statusSlot, strings.Replace(source, `"uid":"request-uid"`, `"uid":"other-uid"`, 1), nil}
	if strings.Contains(queryStatus(t, "json", mismatch, mismatch), `"runRequest"`) {
		t.Fatal("mismatched attempt binding projected")
	}
	old := statusRead{statusSlot, strings.Replace(source, `"intent":{"uid":"stack-uid"`, `"intent":{"uid":"old-stack"`, 1), nil}
	if strings.Contains(queryStatus(t, "json", old, old), `"runRequest"`) {
		t.Fatal("replacement stack inherited binding")
	}
}
