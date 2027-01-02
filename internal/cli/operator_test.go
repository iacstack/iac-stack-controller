package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"encoding/pem"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
	"time"
)

type operatorFixture struct {
	t                                *testing.T
	stack, workflow, pods, namespace string
	calls                            []string
	fetched, created                 string
	denyWorkflowRead                 bool
}

func makeOperatorFixture(t *testing.T) *operatorFixture {
	t.Helper()
	stack := `{"apiVersion":"iacstack.io/v1beta1","kind":"IaCStack","metadata":{"name":"stack","namespace":"team","uid":"stack-uid","generation":1},"status":{"execution":{"workflow":"work","workflowUID":"wf-uid","intent":{"generation":1},"integration":{"namespace":"workflows"},"approval":{"uid":"stack-uid","generation":1,"execution":"execution-id","workflow":"work","workflowUID":"wf-uid","nodeID":"n-gate","artifactNodeID":"n-1","planID":"ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff","artifact":"review","pending":true,"expiresAt":"EXPIRY"}}}}`
	return &operatorFixture{
		t:         t,
		namespace: "team",
		stack:     strings.ReplaceAll(stack, "EXPIRY", time.Now().Add(time.Hour).UTC().Format(time.RFC3339)),
		workflow:  `{"apiVersion":"argoproj.io/v1alpha1","kind":"Workflow","metadata":{"name":"work","namespace":"workflows","uid":"wf-uid"},"status":{"nodes":{"n-1":{"id":"n-1","name":"work.custom(0)","displayName":"custom","phase":"Succeeded","type":"Pod","outputs":{"artifacts":[{"name":"review","s3":{"key":"PRIVATE-KEY","bucket":"PRIVATE-BUCKET"}},{"name":"deleted","deleted":true}]}}, "n-2":{"id":"n-2","name":"work.custom(1)","displayName":"custom","phase":"Failed","type":"Pod","outputs":{"artifacts":[{"name":"review"}]}}, "n-gate":{"id":"n-gate","name":"work.pause","displayName":"pause","type":"Suspend","phase":"Running"}}}}`,
		pods:      `{"items":[{"metadata":{"name":"actual-v2-pod","namespace":"workflows","annotations":{"workflows.argoproj.io/node-id":"n-1"},"ownerReferences":[{"apiVersion":"argoproj.io/v1alpha1","kind":"Workflow","name":"work","uid":"wf-uid","controller":true}]}},{"metadata":{"name":"wrong-owner-pod","namespace":"workflows","annotations":{"workflows.argoproj.io/node-id":"n-1"},"ownerReferences":[{"apiVersion":"argoproj.io/v1alpha1","kind":"Workflow","name":"work","uid":"old-uid","controller":true}]}}]}`,
	}
}

func (f *operatorFixture) kube(_ context.Context, in io.Reader, out io.Writer, args ...string) error {
	call := strings.Join(args, " ")
	f.calls = append(f.calls, call)
	var reply string
	switch call {
	case "config view --minify -o jsonpath={.contexts[0].context.namespace}":
		reply = f.namespace
	case "-n team get iacstacks.iacstack.io stack -o json", "-n default get iacstacks.iacstack.io stack -o json":
		reply = f.stack
	case "-n workflows get workflows.argoproj.io work -o json":
		if f.denyWorkflowRead {
			return errors.New("forbidden")
		}
		reply = f.workflow
	case "-n workflows get pods -l workflows.argoproj.io/workflow=work -o json":
		reply = f.pods
	case "-n workflows logs pod/actual-v2-pod -c main", "-n workflows logs pod/actual-v2-pod -c wait":
		reply = "exact pod log\n"
	case "create -f -":
		data, _ := io.ReadAll(in)
		f.created = string(data)
		reply = "approval created\n"
	default:
		f.t.Fatalf("unexpected kubectl call %q", call)
	}
	_, err := io.WriteString(out, reply)
	return err
}

func (f *operatorFixture) run(args ...string) (string, error) {
	opt, err := parseOperatorOptions(args)
	if err != nil {
		return "", err
	}
	var out bytes.Buffer
	err = runOperator(context.Background(), opt, f.kube, func(_ context.Context, path string, out io.Writer) error {
		f.fetched = path
		_, e := io.WriteString(out, "artifact\n")
		return e
	}, &out)
	return out.String(), err
}

func TestOperatorWorkflowCommands(t *testing.T) {
	f := makeOperatorFixture(t)
	out, err := f.run("steps", "stack")
	if err != nil || !strings.Contains(out, "custom\twork.custom(0)\tSucceeded\tn-1\tPod") ||
		!strings.Contains(out, "pause\twork.pause\tRunning\tn-gate\tSuspend") {
		t.Fatalf("steps = %q, %v", out, err)
	}
	out, err = f.run("artifacts", "stack", "--namespace=team", "--step", "custom")
	if err != nil || out != "STEP\tNODE_ID\tARTIFACT\ncustom\tn-1\treview\ncustom\tn-2\treview\n" {
		t.Fatalf("list = %q, %v", out, err)
	}
	if _, err = f.run("artifacts", "stack", "team", "--step", "custom", "--artifact", "review"); err == nil || f.fetched != "" {
		t.Fatalf("ambiguous output should not fetch: %v, %s", err, f.fetched)
	}
	out, err = f.run("artifacts", "stack", "team", "--node", "n-1", "--artifact", "review")
	if err != nil || out != "artifact\n" || f.fetched != "/artifact-files/workflows/workflows/work/n-1/outputs/review" {
		t.Fatalf("artifact = %q, %v; %q", out, err, f.fetched)
	}
	if _, err = f.run("logs", "stack", "-n", "team", "--step", "custom"); err == nil {
		t.Fatal("ambiguous log request succeeded")
	}
	out, err = f.run("logs", "stack", "-n", "team", "--step", "work.custom(0)", "--container=wait")
	if err != nil || out != "exact pod log\n" || f.calls[len(f.calls)-1] != "-n workflows logs pod/actual-v2-pod -c wait" {
		t.Fatalf("logs = %q, %v; calls %v", out, err, f.calls)
	}
}

func TestOperatorIdentityAndLegacyApproval(t *testing.T) {
	t.Run("identity mismatch", func(t *testing.T) {
		f := makeOperatorFixture(t)
		f.workflow = strings.ReplaceAll(f.workflow, "wf-uid", "replacement")
		if _, err := f.run("artifacts", "stack", "-n", "team", "--node", "n-1", "--artifact", "review"); err == nil || f.fetched != "" {
			t.Fatal("mismatched Workflow accepted")
		}
	})
	t.Run("current default", func(t *testing.T) {
		f := makeOperatorFixture(t)
		f.namespace = ""
		f.stack = strings.ReplaceAll(f.stack, `"team"`, `"default"`)
		if _, err := f.run("steps", "stack"); err != nil || f.calls[1] != "-n default get iacstacks.iacstack.io stack -o json" {
			t.Fatalf("default context checks: calls %v, err %v", f.calls, err)
		}
	})
	t.Run("explicit review", func(t *testing.T) {
		f := makeOperatorFixture(t)
		if _, err := f.run("plan", "stack", "team"); err != nil || f.fetched != "/artifact-files/workflows/workflows/work/n-1/outputs/review" {
			t.Fatalf("legacy plan = %q, %v", f.fetched, err)
		}
		if _, err := f.run("approve", "stack", "team", "--plan-id", "unreviewed"); err == nil || f.created != "" {
			t.Fatal("wrong plan was approved")
		}
		if _, err := f.run("approve", "stack", "team", "--plan-id", "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"); err != nil {
			t.Fatal(err)
		}
		var approval struct {
			APIVersion string
			Spec       map[string]any
		}
		if err := json.Unmarshal([]byte(f.created), &approval); err != nil || approval.APIVersion != "iacstack.io/v1beta1" || approval.Spec["workflowUID"] != "wf-uid" || approval.Spec["planID"] != "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff" || approval.Spec["decision"] != "Approve" {
			t.Fatalf("bad explicit approval: %q (%v)", f.created, err)
		}
	})
}

func TestOperatorDecisionOnlyRole(t *testing.T) {
	for _, tc := range []struct{ action, verdict string }{{"approve", "Approve"}, {"reject", "Reject"}} {
		t.Run(tc.action, func(t *testing.T) {
			f := makeOperatorFixture(t)
			f.denyWorkflowRead = true
			id := strings.Repeat("f", 64)
			if _, err := f.run(tc.action, "stack", "-n", "team", "--plan-id", id); err != nil {
				t.Fatalf("decision-only role should work: %v", err)
			}
			want := []string{"-n team get iacstacks.iacstack.io stack -o json", "create -f -"}
			if !reflect.DeepEqual(f.calls, want) || f.fetched != "" {
				t.Fatalf("decision-only calls = %v, artifact = %q", f.calls, f.fetched)
			}
			var decision struct {
				Spec map[string]any
			}
			if err := json.Unmarshal([]byte(f.created), &decision); err != nil || decision.Spec["decision"] != tc.verdict ||
				decision.Spec["workflowUID"] != "wf-uid" || decision.Spec["planID"] != id {
				t.Fatalf("decision = %q, %v", f.created, err)
			}
			if _, err := f.run("steps", "stack", "-n", "team"); err == nil {
				t.Fatal("decision-only role could read the Workflow")
			}
		})
	}
}

func TestOperatorRejectsInvalidSelectors(t *testing.T) {
	for _, args := range [][]string{
		{"logs", "stack"}, {"steps", "-x"}, {"artifacts", "stack", "--artifact", "../nested"},
		{"steps", "stack", "team", "-n", "other"}, {"logs", "stack", "--step", "foo", "--node", "n-1"},
		{"approve", "stack"}, {"reject", "stack", "--decision", "Approve", "--plan-id", "x"},
	} {
		if _, err := parseOperatorOptions(args); err == nil {
			t.Fatalf("accepted %v", args)
		}
	}
}

type artifactTransport func(*http.Request) (*http.Response, error)

func (f artifactTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func TestOperatorArtifactTransport(t *testing.T) {
	var calls []string
	transport := artifactTransport(func(r *http.Request) (*http.Response, error) {
		calls = append(calls, r.URL.String())
		if got := r.Header.Get("Authorization"); got != "Bearer test.token" {
			t.Fatalf("wrong authorization: %q", got)
		}
		return &http.Response{StatusCode: 302, Header: http.Header{"Location": []string{"https://external.example/secret"}}, Body: io.NopCloser(strings.NewReader("PRIVATE-ERROR"))}, nil
	})
	path := operatorArtifactPath("workflows", "work", "node", "needs escaping")
	var out bytes.Buffer
	if err := fetchOperatorArtifact(context.Background(), "https://argo.example/prefix/", "test.token", path, &out, transport); err == nil ||
		!strings.Contains(err.Error(), "302") || strings.Contains(err.Error(), "PRIVATE") || out.Len() != 0 {
		t.Fatalf("redirect response: %q, %v", out.String(), err)
	}
	if !reflect.DeepEqual(calls, []string{"https://argo.example/prefix/artifact-files/workflows/workflows/work/node/outputs/needs%20escaping"}) {
		t.Fatal(calls)
	}
	for _, endpoint := range []string{"http://argo.example", "https://user:secret@argo.example", "https://argo.example/?x=y", "https://argo.example/#frag"} {
		if err := fetchOperatorArtifact(context.Background(), endpoint, "test.token", path, &out, transport); err == nil {
			t.Fatalf("accepted endpoint %q", endpoint)
		}
	}
	if err := fetchOperatorArtifact(context.Background(), "https://argo.example", "evil\r\nInjected: x", path, &out, transport); err == nil || len(calls) != 1 {
		t.Fatalf("injection result %v, calls %v", err, calls)
	}
}

func TestOperatorPinnedPrivateCA(t *testing.T) {
	server := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/artifact-files/ns/workflows/work/node/outputs/review" {
			t.Errorf("unexpected path: %v", r.URL.Path)
		}
		w.Write([]byte("private reviewed artifact"))
	}))
	defer server.Close()
	caPath := filepath.Join(t.TempDir(), "ca.pem")
	if err := os.WriteFile(caPath, pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: server.Certificate().Raw}), 0600); err != nil {
		t.Fatal(err)
	}
	transport, err := operatorArtifactTransport(caPath)
	if err != nil {
		t.Fatal(err)
	}
	var out bytes.Buffer
	err = fetchOperatorArtifact(context.Background(), server.URL, "test.token", operatorArtifactPath("ns", "work", "node", "review"), &out, transport)
	if err != nil || out.String() != "private reviewed artifact" {
		t.Fatalf("response %q, err %v", out.String(), err)
	}
}
