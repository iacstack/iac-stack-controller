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
	"time"
)

const statusSlot = `{"apiVersion":"iacstack.io/v1alpha1","kind":"IaCStackReconcileRequest","metadata":{"namespace":"team","name":"stack","uid":"slot"},"spec":{"stackUID":"stack-uid","sequence":2}}`
const statusStack = `{"apiVersion":"iacstack.io/v1alpha1","kind":"IaCStack","metadata":{"namespace":"team","name":"stack","uid":"stack-uid","generation":1},"status":{
"conditions":[{"type":"ExecutionWaiting","status":"True","observedGeneration":1,"reason":"Waiting","lastTransitionTime":"2026-01-01T00:01:00Z"}],
"lastReconcileRequest":{"uid":"slot","sequence":1,"workflow":"work","acceptedAt":"2026-01-01T00:00:00Z"},
"execution":{"intent":{"uid":"stack-uid"},"workflow":"work","workflowUID":"wf-a","integration":{"namespace":"argo"},"sequence":8,"phase":"Waiting","approvalState":"Pending","approval":{"pending":true},"authorization":"PRIVATE"},
"result":{"reason":"PolicyReview","message":"PRIVATE","details":{"policyDecision":"RequireApproval","policyReportRef":"report","policyWorkflowUID":"wf-a","other":"PRIVATE"}}}}`

type statusRead struct {
	slot, stack string
	err         error
}

func queryStatus(t *testing.T, format string, reads ...statusRead) string {
	t.Helper()
	opt, err := parseOperatorOptions([]string{"status", "stack", "-n", "team", "-o", format})
	if err != nil {
		t.Fatal(err)
	}
	calls := 0
	kube := func(_ context.Context, in io.Reader, out io.Writer, args ...string) error {
		if calls >= len(reads)*2 || in != nil {
			t.Fatal("unexpected call", args)
		}
		read := reads[calls/2]
		calls++
		want := "-n team get iacstacks.iacstack.io stack -o json"
		data := read.stack
		if calls%2 == 1 {
			want = "-n team get iacstackreconcilerequests.iacstack.io stack --ignore-not-found -o json"
			data = read.slot
		}
		if strings.Join(args, " ") != want {
			t.Fatal(args)
		}
		if calls%2 == 1 && read.err != nil {
			return read.err
		}
		_, err := io.WriteString(out, data)
		return err
	}
	var out bytes.Buffer
	now := time.Date(2025, 12, 31, 21, 2, 0, 0, time.FixedZone("BRT", -3*3600))
	if err := runStackStatus(t.Context(), opt, kube, &out, now); err != nil {
		t.Fatal(err)
	}
	if calls != 2*len(reads) || strings.Contains(out.String(), "PRIVATE") {
		t.Fatal("unexpected reads or unsafe output")
	}
	return out.String()
}

func TestStatusRequest(t *testing.T) {
	active := statusRead{statusSlot, statusStack, nil}
	modify := func(old, new string) statusRead {
		return statusRead{statusSlot, strings.Replace(statusStack, old, new, 1), nil}
	}
	slot := func(old, new string) statusRead {
		return statusRead{strings.Replace(statusSlot, old, new, 1), statusStack, nil}
	}
	inconsistent := modify(`"workflow":"work","workflowUID"`, `"trigger":"OnDemand","workflow":"other","workflowUID"`)
	unknown := modify(`"workflowUID":"wf-a"`, `"workflowUID":""`)
	foreign := slot("stack-uid", "old-stack")
	replaced := slot(`"uid":"slot"`, `"uid":"new"`)
	accepted := modify(`"sequence":1`, `"sequence":2`)
	prefix, _, _ := strings.Cut(statusStack, `,"status":`)
	old := statusRead{statusSlot, prefix + "}", nil}
	hold := func(reason string) statusRead {
		return statusRead{statusSlot, prefix + `,"status":{"conditions":[{"type":"ReconcilePending","status":"True","observedGeneration":1,"reason":"` + reason + `"}]}}`, nil}
	}
	missing := modify(`"reason":"Waiting"`, `"reason":"ExecutionMissing"`)
	newer := modify(`"sequence":1`, `"sequence":3`)
	local := modify(`"namespace":"argo"`, `"namespace":"team"`)
	for _, tc := range []struct {
		name, state string
		reads       []statusRead
	}{
		{"waiting", "WaitingForExecution", []statusRead{active, active}},
		{"consumed between reads", "Accepted", []statusRead{active, accepted}},
		{"already accepted", "Accepted", []statusRead{accepted}},
		{"replaced slot", "WaitingForExecution", []statusRead{replaced, replaced}},
		{"slot changed", "Indeterminate", []statusRead{active, replaced}},
		{"other stack", "Indeterminate", []statusRead{foreign, foreign}},
		{"mismatched on-demand receipt", "Indeterminate", []statusRead{inconsistent, inconsistent}},
		{"missing identity", "Indeterminate", []statusRead{unknown, unknown}},
		{"workflow replaced", "Indeterminate", []statusRead{active, modify("wf-a", "wf-b")}},
		{"missing workflow", "Indeterminate", []statusRead{missing, missing}},
		{"inconsistent receipt", "Indeterminate", []statusRead{newer, newer}},
		{"suspended", "Suspended", []statusRead{hold("Suspended")}},
		{"dependencies", "WaitingForDependencies", []statusRead{hold("DependencyBlocked")}},
		{"cycle", "WaitingForDependencies", []statusRead{hold("DependencyCycle")}},
		{"finished", "Pending", []statusRead{modify(`"phase":"Waiting"`, `"phase":"Succeeded","finishedAt":"2026-01-01T00:01:00Z"`)}},
		{"old status", "Pending", []statusRead{old}},
		{"zero", "NotRequested", []statusRead{slot("sequence\":2", "sequence\":0")}},
		{"absent", "NotFound", []statusRead{{"", statusStack, nil}}},
		{"forbidden", "Forbidden", []statusRead{{"", statusStack, errRequestForbidden}}},
		{"transport", "Indeterminate", []statusRead{{"", statusStack, errors.New("PRIVATE")}, {"", statusStack, errors.New("PRIVATE")}}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			var got stackView
			if err := json.Unmarshal([]byte(queryStatus(t, "json", tc.reads...)), &got); err != nil {
				t.Fatal(err)
			}
			if got.Request.State != tc.state || (got.Request.WaitingFor != nil) != (tc.state == "WaitingForExecution") {
				t.Fatalf("%+v", got.Request)
			}
			if got.Request.WaitingFor != nil && (*got.Request.WaitingFor != (attemptRef{8, "argo", "work", "wf-a"}) || got.State != "approval" || got.Last.Sequence != 1 || *got.Request.Sequence != 2) {
				t.Fatalf("%+v", got)
			}
			if tc.name == "old status" && (got.State != "unknown" || got.DriftPending != nil || got.Execution.Policy != nil) {
				t.Fatal(got)
			}
		})
	}
	for ns, read := range map[string]statusRead{"team": local, "argo": active} {
		table := queryStatus(t, "table", read, read)
		fields := map[string]string{}
		for line := range strings.SplitSeq(table, "\n") {
			if parts := strings.Fields(line); len(parts) > 1 {
				fields[parts[0]] = strings.Join(parts[1:], " ")
			}
		}
		for key, want := range map[string]string{
			"STATE": "approval", "DERIVED_REQUEST": "WaitingForExecution", "REQUEST_SEQUENCE": "2",
			"WAITING_FOR": ns + "/work (execution 8, UID wf-a)", "EXECUTION_PHASE": "Waiting", "APPROVAL": "Pending",
		} {
			if fields[key] != want {
				t.Errorf("%s = %q, want %q", key, fields[key], want)
			}
		}
	}
}

func TestStatusReadEvidence(t *testing.T) {
	active := statusRead{statusSlot, statusStack, nil}
	wrongTarget := statusRead{strings.Replace(statusSlot, "stack-uid", "old-uid", 1), statusStack, nil}
	malformed := statusRead{"{", statusStack, nil}
	forbidden := statusRead{"", statusStack, errRequestForbidden}
	for _, tc := range []struct {
		first, last statusRead
		read, state string
	}{
		{wrongTarget, wrongTarget, "Found", "Indeterminate"},
		{malformed, malformed, "Error", "Indeterminate"},
		{active, forbidden, "Forbidden", "Forbidden"},
		{active, malformed, "Error", "Indeterminate"},
	} {
		var got stackView
		if err := json.Unmarshal([]byte(queryStatus(t, "json", tc.first, tc.last)), &got); err != nil {
			t.Fatal(err)
		}
		if got.RequestReadStatus != tc.read || got.Request.State != tc.state || got.Request.WaitingFor != nil {
			t.Errorf("expected %s/%s without a blocker, got %s/%+v", tc.read, tc.state, got.RequestReadStatus, got.Request)
		}
	}
}

func TestStatusPolicyBinding(t *testing.T) {
	for _, tc := range []struct {
		uid, ref     string
		show, report bool
	}{
		{"wf-a", "report", true, true},
		{"wf-b", "report", false, false},
		{"", "report", false, false},
		{"wf-a", "https://example.invalid/?token=PRIVATE", true, false},
	} {
		stack := strings.Replace(statusStack, `"policyWorkflowUID":"wf-a"`, `"policyWorkflowUID":"`+tc.uid+`"`, 1)
		stack = strings.Replace(stack, `"report"`, `"`+tc.ref+`"`, 1)
		var v stackView
		if err := json.Unmarshal([]byte(queryStatus(t, "json", statusRead{"", stack, nil})), &v); err != nil {
			t.Fatal(err)
		}
		p := v.Execution.Policy
		if (p != nil) != tc.show || (p != nil && (p.Decision != "RequireApproval" || p.Reason != "PolicyReview" || (p.ReportRef != "") != tc.report)) {
			t.Fatal(p)
		}
	}
}

func TestStatusOptions(t *testing.T) {
	for _, args := range []string{"status", "status stack -A", "status stack --node a", "status stack --plan-id x", "status stack -o yaml", "status stack -o json --output table", "steps stack -o json"} {
		if _, err := parseOperatorOptions(strings.Fields(args)); err == nil {
			t.Errorf("unexpectedly accepted %s", args)
		}
	}
}

func TestStatusGolden(t *testing.T) {
	check := func(name string, reads ...statusRead) {
		t.Helper()
		data, err := os.ReadFile(filepath.Join("testdata", "status", name+".json"))
		if err != nil {
			t.Fatal(err)
		}
		output := queryStatus(t, "json", reads...)
		// Compare the complete public document, including unknown or absent keys.
		var got, want any
		if err := json.Unmarshal(data, &want); err != nil {
			t.Fatal(err)
		}
		if err := json.Unmarshal([]byte(output), &got); err != nil {
			t.Fatal(err)
		}
		if !reflect.DeepEqual(got, want) {
			t.Errorf("%s: got %s\nwant %s", name, output, data)
		}
	}
	active := statusRead{statusSlot, statusStack, nil}
	check("waiting-for-execution", active, active)
	check("request-forbidden", statusRead{"", statusStack, errRequestForbidden})
	prefix, _, _ := strings.Cut(statusStack, `"status":`)
	legacy := prefix + `"status":{"execution":{"workflow":"legacy","phase":"Running"}}}`
	check("legacy-partial", statusRead{"", legacy, nil})

	// The next execution must not inherit a denial, even if stale details remain.
	result := `"result":{"reason":"PolicyDenied","details":{"policyDecision":"Deny","policyReportRef":"policy-report","policyWorkflowUID":"wf-a"}}}}`
	denied := prefix + `"status":{
 "conditions":[{"type":"ReconcileBlocked","status":"True","reason":"ExecutionBlocked","observedGeneration":1}],
 "execution":{"intent":{"uid":"stack-uid"},"workflow":"work","workflowUID":"wf-a","integration":{"namespace":"argo"},"sequence":8,"phase":"Blocked","finishedAt":"2026-01-01T00:01:30Z"},` + result
	check("policy-denied", statusRead{statusSlot, denied, nil})
	next := prefix + `"status":{
 "conditions":[{"type":"Reconciling","status":"True","reason":"Running","observedGeneration":1}],
 "execution":{"intent":{"uid":"stack-uid"},"workflow":"retry","workflowUID":"wf-b","integration":{"namespace":"argo"},"sequence":9,"phase":"Running","trigger":"ManualRetry"},`
	for _, suffix := range []string{result, `"result":{}}}`} {
		read := statusRead{statusSlot, next + suffix, nil}
		check("next-attempt", read, read)
	}
}

type statusWriteFailure struct{}

func (statusWriteFailure) Write([]byte) (int, error) { return 0, io.ErrClosedPipe }

func TestStatusExitCodes(t *testing.T) {
	dir := t.TempDir()
	// Exercise the command boundary, including kubectl's API error classification.
	const stub = `#!/bin/sh
case "$4" in
  iacstackreconcilerequests.iacstack.io)
    case "$READ" in
      Forbidden) echo 'Error from server (Forbidden): PRIVATE' >&2; exit 1 ;;
      Error) echo 'PRIVATE' >&2; exit 1 ;;
      NotFound) exit 0 ;;
      Found) printf '%s' "$SLOT" ;;
    esac ;;
  iacstacks.iacstack.io)
    [ "$READ" != StackError ] || exit 1
    printf '%s' "$STACK" ;;
  *) exit 1 ;;
esac
`
	if err := os.WriteFile(filepath.Join(dir, "kubectl"), []byte(stub), 0700); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PATH", dir)
	t.Setenv("STACK", statusStack)
	t.Setenv("SLOT", statusSlot)
	args := []string{"kubectl", "status", "stack", "-n", "team", "-o", "json"}
	for _, tc := range []struct{ read, state string }{
		{"Forbidden", "Forbidden"}, {"Error", "Indeterminate"}, {"NotFound", "NotFound"}, {"Found", "WaitingForExecution"},
	} {
		t.Setenv("READ", tc.read)
		var out, diagnostic bytes.Buffer
		code := Run(t.Context(), args, os.Getenv, &out, &diagnostic)
		var got stackView
		if code != 0 || diagnostic.Len() != 0 || json.Unmarshal(out.Bytes(), &got) != nil || got.RequestReadStatus != tc.read || got.Request.State != tc.state || strings.Contains(out.String(), "PRIVATE") {
			t.Errorf("%s: exit %d, read %q, request %q", tc.read, code, got.RequestReadStatus, got.Request.State)
		}
	}
	var out bytes.Buffer
	t.Setenv("READ", "StackError")
	if code := Run(t.Context(), args, os.Getenv, &out, io.Discard); code != exitOperational || out.Len() != 0 {
		t.Errorf("stack read failure: exit %d", code)
	}
	if code := Run(t.Context(), args[:2], os.Getenv, io.Discard, io.Discard); code != exitInvalid {
		t.Errorf("invalid arguments: exit %d", code)
	}
	t.Setenv("READ", "NotFound")
	for _, format := range []string{"json", "table"} {
		args[len(args)-1] = format
		if code := Run(t.Context(), args, os.Getenv, statusWriteFailure{}, io.Discard); code != exitOperational {
			t.Errorf("%s write failure: exit %d", format, code)
		}
	}
}
