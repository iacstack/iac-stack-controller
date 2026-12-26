package cli

import (
	"bytes"
	"context"
	"crypto/sha256"
	"fmt"
	"io"
	"strings"
	"testing"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
)

func TestReviewIntegrity(t *testing.T) {
	original := "sanitized\n"
	p := &ex.Preview{WorkflowUID: "native", MediaType: "text/plain", Size: int64(len(original)), Digest: fmt.Sprintf("%x", sha256.Sum256([]byte(original)))}
	gate := ex.ApprovalGate{WorkflowUID: "native", NodeID: "gate", ApprovalRequest: ex.ApprovalRequest{PlanID: strings.Repeat("a", 64), Preview: p}}
	for _, v := range []string{original, "sanitized", "tampered!\n", ""} {
		var out bytes.Buffer
		err := fetchReview(context.Background(), func(_ context.Context, _ string, w io.Writer) error { _, err := io.WriteString(w, v); return err }, "", gate, &out)
		if (err == nil) != (v == original) || err != nil && out.Len() != 0 {
			t.Fatal("invalid review disclosed or accepted")
		}
	}
	d := ex.ApprovalDecision{NodeID: "gate", WorkflowUID: "native", PlanID: gate.PlanID, Decision: "Approve"}
	if d.ValidFor(gate, ex.Request{}) {
		t.Fatal("missing digest")
	}
	d.ReviewDigest = p.Digest
	if !d.ValidFor(gate, ex.Request{}) {
		t.Fatal("bound digest rejected")
	}
	p.WorkflowUID = "replacement"
	if d.ValidFor(gate, ex.Request{}) {
		t.Fatal("replaced UID")
	}
}

func TestApprovePinnedArgoBytes(t *testing.T) {
	for _, mode := range []string{"missing", "tampered", "verified"} {
		f := makeOperatorFixture(t)
		f.stack = strings.Replace(f.stack, `"namespace":"workflows"`, `"namespace":"workflows","reviewDigest":true`, 1)
		digest := fmt.Sprintf("%x", sha256.Sum256([]byte("artifact\n")))
		if mode != "missing" {
			if mode == "tampered" {
				digest = strings.Repeat("a", 64)
			}
			f.stack = strings.Replace(f.stack, `"pending":true`, fmt.Sprintf(`"pending":true,"preview":{"sha256":"%s","mediaType":"text/plain","size":9,"workflowUID":"wf-uid"}`, digest), 1)
		}
		_, err := f.run("approve", "stack", "-n", "team", "--plan-id", strings.Repeat("f", 64))
		if mode == "verified" {
			if err != nil || !strings.Contains(f.created, digest) || len(f.calls) != 3 {
				t.Fatalf("decision %v %v %s", err, f.calls, f.created)
			}
		} else if err == nil || f.created != "" {
			t.Fatal(mode)
		}
	}
}

func TestInlineArgoReviewUsesKubernetesAndVerifiesBytes(t *testing.T) {
	for _, text := range []string{"reviewed", "modified"} {
		f := makeOperatorFixture(t)
		digest := fmt.Sprintf("%x", sha256.Sum256([]byte("reviewed")))
		f.stack = strings.Replace(f.stack, `"pending":true`, fmt.Sprintf(`"pending":true,"preview":{"sha256":"%s","mediaType":"text/plain","size":8,"workflowUID":"wf-uid"}`, digest), 1)
		f.workflow = strings.Replace(f.workflow, `"s3":{"key":"PRIVATE-KEY","bucket":"PRIVATE-BUCKET"}`, `"raw":{"data":"`+text+`"}`, 1)
		for _, args := range [][]string{{"plan", "stack", "team"}, {"artifacts", "stack", "team", "--node", "n-1", "--artifact", "review"}, {"approve", "stack", "team", "--plan-id", strings.Repeat("f", 64)}} {
			out, err := f.run(args...)
			if f.fetched != "" || (err == nil) != (text == "reviewed") || err != nil && (out != "" || f.created != "") {
				t.Fatal(args, err, out)
			}
		}
	}
}

func TestApprovalRejectsRevisionAnnotationChange(t *testing.T) {
	f := makeOperatorFixture(t)
	f.stack = strings.Replace(f.stack, `"generation":1`, `"generation":1,"annotations":{"iacstack.io/revision":"changed"}`, 1)
	if _, err := f.run("approve", "stack", "team", "--plan-id", strings.Repeat("f", 64)); err == nil || f.created != "" {
		t.Fatal("stale revision approved")
	}
}
