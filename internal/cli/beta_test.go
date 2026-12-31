package cli

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/execution"
)

func TestStackReferenceContract(t *testing.T) {
	for _, version := range []string{"v1alpha1", "v1beta1"} {
		for _, test := range []struct {
			spec string
			want int
		}{
			{"pipelineRef: {name: demo}", 0}, {"workflowRef: {name: demo}", 0}, {"", 0},
			{"pipelineRef: {name: demo}\n  workflowRef: {name: demo}", 2},
			{"pipelineRef: {name: demo}\n  pipelineRef: {name: other}", 2},
			{"pipelineRef: {name: ''}", 2},
		} {
			f := filepath.Join(t.TempDir(), "stack.yaml")
			if err := os.WriteFile(f, []byte("apiVersion: iacstack.io/"+version+"\nkind: IaCStack\nmetadata: {name: demo}\nspec:\n  sourceRef: {repository: fixture}\n  "+test.spec+"\n"), 0600); err != nil {
				t.Fatal(err)
			}
			if code := Run(t.Context(), []string{"kubectl", "contract", "validate", f}, os.Getenv, io.Discard, io.Discard); code != test.want {
				t.Fatalf("%s: %d", test.spec, code)
			}
		}
	}
}

func TestCanonicalAliasEnvelope(t *testing.T) {
	raw, _ := json.Marshal(request())
	var body map[string]any
	json.Unmarshal(raw, &body)
	intent := body["intent"].(map[string]any)
	intent["workflowRef"] = map[string]any{"name": "demo"}
	body["intentHash"] = execution.AttemptIdentity(intent, 1).IntentHash
	intent["pipelineRef"] = intent["workflowRef"]
	both, _ := json.Marshal(body)
	if _, err := execution.DecodeRequest(both, ""); err == nil {
		t.Fatal("duplicate accepted")
	}
	delete(intent, "workflowRef")
	raw, _ = json.Marshal(body)
	r, err := execution.DecodeRequest(raw, "")
	if err != nil || r.Intent.WorkflowRef.Name != "demo" {
		t.Fatal(err)
	}
	body["intentHash"] = strings.Repeat("a", 64)
	raw, _ = json.Marshal(body)
	if _, err := execution.DecodeRequest(raw, ""); err == nil {
		t.Fatal("unbound alias")
	}
}

func TestRuntimeContextAndPlan(t *testing.T) {
	r := request()
	r.PinnedReference = "fixed"
	r.Binding = "fixture"
	env := stepContext(r)
	if len(env) != 7 || env["IACSTACK_MODULE_PATH"] != "network" || env["IACSTACK_VERSION"] != "" || env["IACSTACK_INTENT_HASH"] != r.IntentHash {
		t.Fatal(env)
	}
	calc := func(ref, tool, plan string) (string, error) {
		return planIdentity(r, execution.Resolution{Reference: ref, Binding: "fixture"}, strings.Repeat(tool, 64), strings.NewReader(plan), strings.NewReader("review"))
	}
	id, e := calc("fixed", "a", "saved")
	if e != nil {
		t.Fatal(e)
	}
	if v, e := calc("fixed", "b", "saved"); e != nil || v == id {
		t.Fatal("toolchain mismatch")
	}
	if v, e := calc("fixed", "a", "different"); e != nil || v == id {
		t.Fatal("plan mismatch")
	}
	if _, e := calc("other", "a", "saved"); e == nil {
		t.Fatal("revision mismatch")
	}
}

func TestTektonReviewReceipt(t *testing.T) {
	r := request()
	review := []byte("review body")
	gate := execution.ApprovalRequest{Identity: r.Identity, Artifact: "plan", PlanID: strings.Repeat("a", 64), ExpiresAt: time.Now().Add(time.Hour), Preview: &execution.Preview{MediaType: "text/plain", WorkflowUID: "run-uid", Digest: fmt.Sprintf("%x", sha256.Sum256(review)), Size: int64(len(review))}}
	calls := 0
	create := func(_ context.Context, in io.Reader, out io.Writer, args ...string) error {
		calls++
		var secret map[string]any
		if err := json.NewDecoder(in).Decode(&secret); err != nil {
			return err
		}
		if secret["immutable"] != true || args[2] != "create" {
			t.Fatal("not immutable")
		}
		secret["metadata"].(map[string]any)["uid"] = "receipt"
		return json.NewEncoder(out).Encode(secret)
	}
	res := execution.Resolution{Reference: "fixed", Binding: "fixture"}
	signal, e := publishReview(t.Context(), r, res, gate, "team", review, create)
	if e != nil || !bytes.Contains(signal, []byte(`"secretUID":"receipt"`)) || bytes.Contains(signal, review) {
		t.Fatal(e)
	}
	if _, e = publishReview(t.Context(), r, res, gate, "team", []byte("stale"), create); e == nil || calls != 1 {
		t.Fatal("changed bytes published")
	}
}

func TestBetaOperatorFormats(t *testing.T) {
	var b bytes.Buffer
	v := stackView{created: "2026-01-01T00:00:00Z", ObservedAt: time.Date(2026, 1, 1, 1, 0, 0, 0, time.UTC)}
	v.Name = "demo"
	v.Namespace = "team"
	v.Reason = "OutcomeUncertain"
	if compactStatus(&b, v) != nil || strings.Join(strings.Fields(b.String()), " ") != "NAME STATUS APPROVAL DRIFT NEXT ACTION AGE demo Unknown Unknown Unknown Unknown 60m" {
		t.Fatal(b.String())
	}
	b.Reset()
	if describeStatus(&b, v) != nil || !strings.Contains(b.String(), "Inspect the target") {
		t.Fatal(b.String())
	}
	for _, args := range [][]string{{"plan", "demo", "-n", "team", "--raw"}, {"describe", "demo", "-n", "team"}, {"status", "demo", "-n", "team", "--legacy"}} {
		if _, err := parseOperatorOptions(args); err != nil {
			t.Fatal(args, err)
		}
	}
}
