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
