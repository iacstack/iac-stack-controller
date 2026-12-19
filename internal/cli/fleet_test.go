package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"reflect"
	"strings"
	"testing"
	"time"
)

const fleetFixture = `{"apiVersion":"iacstack.io/v1alpha1","kind":"IaCStackList","items":[
  {"metadata":{"namespace":"teams","name":"new"}},
  {"metadata":{"namespace":"teams","name":"proxy"},
   "status":{"driftPending":true,"conditions":[
    {"type":"Ready","status":"False","lastTransitionTime":"2026-01-02T03:03:00Z"},
    {"type":"ExecutionWaiting","status":"True","reason":"Waiting","lastTransitionTime":"2026-01-02T03:04:00Z","message":"PRIVATE-DIAGNOSTIC"}],
    "execution":{"workflow":"wf-proxy","integration":{"namespace":"argo"},"approvalState":"Pending","approval":{"pending":true},"authorization":"PRIVATE-AUTH"}},
   "spec":{"inputs":{"secret":"PRIVATE-INPUT"}}},
  {"metadata":{"namespace":"team-a","name":"paused","generation":3},
   "status":{"conditions":[{"type":"ReconcilePending","status":"True","reason":"Suspended","observedGeneration":2,"lastTransitionTime":"2026-01-02T03:05:30Z"}]}},
  {"metadata":{"namespace":"z-team","name":"blocked-dependency","generation":7},
   "status":{"conditions":[{"type":"ReconcilePending","status":"True","reason":"DependencyBlocked","observedGeneration":7,"lastTransitionTime":"2026-01-02T03:03:00Z"}]}}
]}`

func TestFleetListSummaryAndScope(t *testing.T) {
	now := time.Date(2026, 1, 2, 3, 5, 0, 0, time.UTC)
	opt, err := parseFleetOptions([]string{"-A", "-l", "env in (staging,prod)", "-o", "json"})
	if err != nil {
		t.Fatal(err)
	}
	var calls int
	kube := func(_ context.Context, in io.Reader, out io.Writer, args ...string) error {
		calls++
		want := []string{"get", "iacstacks.iacstack.io", "-o", "json", "--all-namespaces", "--selector", "env in (staging,prod)"}
		if in != nil || !reflect.DeepEqual(args, want) {
			t.Fatalf("unexpected kubectl request: %v", args)
		}
		_, err := io.WriteString(out, fleetFixture)
		return err
	}
	var out bytes.Buffer
	if err := runFleetList(context.Background(), opt, kube, &out, now); err != nil {
		t.Fatal(err)
	}
	if calls != 1 || strings.Contains(out.String(), "PRIVATE-") {
		t.Fatalf("calls: %d; output: %s", calls, &out)
	}
	var rows []fleetRow
	if err := json.Unmarshal(out.Bytes(), &rows); err != nil || len(rows) != 4 {
		t.Fatalf("rows: %v; error: %v", rows, err)
	}
	if r := rows[0]; r.State != "suspended" || r.ConditionAgeSeconds == nil || *r.ConditionAgeSeconds != 0 || r.ConditionCurrent == nil || *r.ConditionCurrent {
		t.Fatalf("suspended: %+v", r)
	}
	if r := rows[1]; r.State != "unknown" || r.ConditionAgeSeconds != nil || r.ConditionCurrent != nil || r.Workflow != nil || r.DriftPending != nil {
		t.Fatalf("no status: %+v", r)
	}
	if r := rows[2]; r.State != "approval" || r.Reason != "Waiting" || r.ConditionAgeSeconds == nil ||
		*r.ConditionAgeSeconds != 60 || r.Workflow == nil || *r.Workflow != (fleetWorkflow{"argo", "wf-proxy"}) {
		t.Fatalf("approval age and workflow: %+v", r)
	}

	if r := rows[3]; r.State != "pending" || r.Reason != "DependencyBlocked" ||
		r.ConditionCurrent == nil || !*r.ConditionCurrent || r.ConditionAgeSeconds == nil || *r.ConditionAgeSeconds != 120 {
		t.Fatalf("current blocked dependency: %+v", r)
	}
	for _, state := range []string{"approval", "drift", "pending", "failed"} {
		t.Run(state, func(t *testing.T) {
			opt.state = state
			out.Reset()
			if err := runFleetList(context.Background(), opt, kube, &out, now); err != nil {
				t.Fatal(err)
			}
			if state == "failed" {
				if out.String() != "[]\n" {
					t.Fatalf("empty list must be a JSON array: %s", &out)
				}
			} else {
				var matches []fleetRow
				want := "proxy"
				if state == "pending" {
					want = "blocked-dependency"
				}
				if err := json.Unmarshal(out.Bytes(), &matches); err != nil || len(matches) != 1 || matches[0].Name != want {
					t.Fatalf("filter %q: %s", state, &out)
				}
			}
		})
	}
}

func TestFleetListDoesNotEscalateOnForbidden(t *testing.T) {
	for _, tc := range []struct {
		opts []string
		args []string
	}{
		{nil, []string{"get", "iacstacks.iacstack.io", "-o", "json"}},
		{[]string{"-n", "teams"}, []string{"get", "iacstacks.iacstack.io", "-o", "json", "--namespace", "teams"}},
		{[]string{"-A"}, []string{"get", "iacstacks.iacstack.io", "-o", "json", "--all-namespaces"}},
	} {
		opt, err := parseFleetOptions(tc.opts)
		if err != nil {
			t.Fatal(err)
		}
		calls := 0
		kube := func(_ context.Context, _ io.Reader, _ io.Writer, args ...string) error {
			calls++
			if !reflect.DeepEqual(args, tc.args) {
				t.Fatalf("kubectl args = %v; want %v", args, tc.args)
			}
			return errors.New("forbidden")
		}
		var out bytes.Buffer
		err = runFleetList(context.Background(), opt, kube, &out, time.Now())
		if err == nil || calls != 1 || out.Len() > 0 {
			t.Fatalf("calls = %d, output = %s, error = %v", calls, &out, err)
		}
	}
}

func TestFleetListOptionsAndHelp(t *testing.T) {
	for _, invalid := range [][]string{{"-A", "-n", "team"}, {"-n", "Invalid"}, {"-l", "a in ("}, {"--state", "typo"}, {"-o", "yaml"}, {"stack-name"}} {
		if _, err := parseFleetOptions(invalid); err == nil {
			t.Fatalf("accepted invalid options: %v", invalid)
		}
	}
	var out, stderr bytes.Buffer
	code := Run(context.Background(), []string{"kubectl", "list", "--help"}, func(string) string {
		t.Fatal("list help must not read credential environment")
		return ""
	}, &out, &stderr)
	if code != 0 || !strings.Contains(out.String(), "kubectl iacstack list") || stderr.Len() > 0 {
		t.Fatalf("exit code = %d, stdout = %s, stderr = %s", code, &out, &stderr)
	}
}

func TestFleetListDoesNotMistakeOtherWaitingForApproval(t *testing.T) {
	for _, suffix := range []string{
		`"approvalState":"Accepted","approval":{"pending":true}`,
		`"approvalState":"Expired","approval":{"pending":true}`,
		`"approvalState":"Pending","approval":{"pending":false}`,
		`"approvalState":"Pending","approval":{"pending":true},"finishedAt":"2026-01-02T03:04:00Z"`,
		`"approval":{"pending":true}`,
	} {
		var s fleetStack
		raw := `{"status":{"conditions":[{"type":"ExecutionWaiting","status":"True"}],"execution":{` + suffix + `}}}`
		if err := json.Unmarshal([]byte(raw), &s); err != nil {
			t.Fatal(err)
		}
		row := summarizeFleetStack(s, time.Now())
		if row.State != "waiting" {
			t.Fatalf("execution %s: unexpected state %s", suffix, row.State)
		}
	}
}

func TestFleetListConditionAgeDoesNotBecomeReasonAge(t *testing.T) {
	now := time.Date(2026, 1, 2, 3, 5, 0, 0, time.UTC)
	var s fleetStack
	before := `{"status":{"conditions":[{"type":"ReconcilePending","status":"True","reason":"DependencyBlocked","lastTransitionTime":"2026-01-02T03:00:00Z"}]}}`
	if err := json.Unmarshal([]byte(before), &s); err != nil {
		t.Fatal(err)
	}
	old := summarizeFleetStack(s, now)
	s.Status.Conditions[0].Reason = "Suspended"
	newer := summarizeFleetStack(s, now.Add(time.Minute))
	if old.State != "pending" || newer.State != "suspended" || old.ConditionSince == nil || newer.ConditionSince == nil ||
		!old.ConditionSince.Equal(*newer.ConditionSince) || old.ConditionAgeSeconds == nil || *old.ConditionAgeSeconds != 300 ||
		newer.ConditionAgeSeconds == nil || *newer.ConditionAgeSeconds != 360 {
		t.Fatalf("old=%+v, new=%+v", old, newer)
	}
}

func TestFleetListPrefersConditionForCurrentGeneration(t *testing.T) {
	var s fleetStack
	raw := `{"metadata":{"generation":3},"status":{"conditions":[
	 {"type":"Ready","status":"True","observedGeneration":2,"lastTransitionTime":"2026-01-02T03:01:00Z"},
	 {"type":"ReconcilePending","status":"True","reason":"DependencyBlocked","observedGeneration":3,"lastTransitionTime":"2026-01-02T03:04:00Z"},
	 {"type":"Failed","status":"True","observedGeneration":3,"lastTransitionTime":"2026-01-02T03:04:30Z"}]}}`
	if err := json.Unmarshal([]byte(raw), &s); err != nil {
		t.Fatal(err)
	}
	now := time.Date(2026, 1, 2, 3, 5, 0, 0, time.UTC)
	row := summarizeFleetStack(s, now)
	if row.State != "pending" || row.ConditionCurrent == nil || !*row.ConditionCurrent ||
		row.ConditionAgeSeconds == nil || *row.ConditionAgeSeconds != 60 {
		t.Fatalf("current generation condition: %+v", row)
	}
	s.Metadata.Generation = 4
	row = summarizeFleetStack(s, now)
	if row.State != "ready" || row.ConditionCurrent == nil || *row.ConditionCurrent {
		t.Fatalf("fallback keeps controller order and marks staleness: %+v", row)
	}
	s.Metadata.Generation = 0
	row = summarizeFleetStack(s, now)
	if row.State != "ready" || row.ConditionCurrent != nil {
		t.Fatalf("legacy fallback keeps order but does not guess freshness: %+v", row)
	}
}
